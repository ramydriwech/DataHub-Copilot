"""Run the DataHub Copilot benchmark.

Two modes:

* ``--retrieval-only`` (CPU, minutes): measures whether the retriever surfaces the catalog
  functions that the reference script actually uses (recall@context).
* full (GPU, e.g. Kaggle): generates an answer for every task under several configurations
  and scores them with ``metrics.py``:

    base       Qwen2.5-Coder-7B-Instruct, no retrieval
    base+rag   Qwen2.5-Coder-7B-Instruct + DataHub Copilot retrieval
    ft         + DataHub Copilot LoRA adapter, no retrieval
    ft+rag     + DataHub Copilot LoRA adapter + retrieval   (the DataHub Copilot configuration)

Per-task outputs contain proprietary code and go to ``private/eval/results``; only the
aggregated table is written to ``evaluation/results`` (safe to publish).

Usage:
    python evaluation/run_eval.py --retrieval-only [--min-similarity 0.70,0.75,0.80]
    python evaluation/run_eval.py --configs base,base+rag,ft,ft+rag --limit 100
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))

from datahub_copilot.config import Settings
from datahub_copilot.pipeline import ChatOptions, DataHubCopilot
from datahub_copilot.prompting import ChatMessage
from metrics import Scorer, Scores, aggregate

CONFIGS = {
    "base": ChatOptions(use_rag=False, use_adapter=False, temperature=0.0),
    "base+rag": ChatOptions(use_rag=True, use_adapter=False, temperature=0.0),
    "ft": ChatOptions(use_rag=False, use_adapter=True, temperature=0.0),
    "ft+rag": ChatOptions(use_rag=True, use_adapter=True, temperature=0.0),
}


def load_tasks(path: Path, limit: int | None) -> list[dict]:
    tasks = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return tasks[:limit] if limit else tasks


def retrieval_eval(engine: DataHubCopilot, tasks: list[dict], scorer: Scorer) -> dict:
    """How many catalog functions of the reference script reach the model?

    * ``function_recall@docs``    - the function's documentation entry is in the context;
    * ``function_recall@context`` - the function is visible anywhere in the context
      (documentation *or* inside an example rule script).
    """
    recall_docs, recall_ctx, sizes, latencies = [], [], [], []
    per_kind: dict[str, int] = {}
    for t in tasks:
        needed = scorer.catalog_functions(t["reference"])
        start = time.perf_counter()
        result = engine.retrieve(t["instruction"])
        latencies.append(time.perf_counter() - start)
        for item in result.items:
            per_kind[item.kind] = per_kind.get(item.kind, 0) + 1
        if needed:
            documented = {i.title.lower() for i in result.items if i.kind == "function"}
            visible = scorer.catalog_functions(result.context) | documented
            recall_docs.append(len(needed & documented) / len(needed))
            recall_ctx.append(len(needed & visible) / len(needed))
        sizes.append(len(result.context))

    def mean(values: list[float]) -> float | None:
        return round(sum(values) / len(values), 4) if values else None

    return {
        "tasks": len(tasks),
        "function_recall@docs": mean(recall_docs),
        "function_recall@context": mean(recall_ctx),
        "avg_items_per_kind": {k: round(v / len(tasks), 1) for k, v in sorted(per_kind.items())},
        "avg_context_chars": round(sum(sizes) / len(sizes)),
        "avg_retrieval_ms": round(1000 * sum(latencies) / len(latencies), 1),
    }


def run_config(engine: DataHubCopilot, scorer: Scorer, name: str, tasks: list[dict], out: Path, args) -> dict:
    """Generate + score every task for one configuration; resumable thanks to the JSONL log."""
    options = CONFIGS[name]
    options.max_new_tokens = args.max_new_tokens
    done: dict[str, dict] = {}
    if args.resume and out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["id"]] = row
    scores, latencies = [], []
    with out.open("a" if args.resume else "w", encoding="utf-8") as fh:
        for i, t in enumerate(tasks, 1):
            if t["id"] in done:
                scores.append(Scores(**done[t["id"]]["scores"]))
                latencies.append(done[t["id"]].get("latency_s", 0.0))
                continue
            start = time.perf_counter()
            answer, _ = engine.complete([ChatMessage("user", t["instruction"])], options)
            latency = time.perf_counter() - start
            s = scorer.score(answer, t["reference"])
            scores.append(s)
            latencies.append(latency)
            row = {
                "id": t["id"],
                "answer": answer,
                "scores": s.to_dict(),
                "latency_s": round(latency, 2),
            }
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            print(
                f"[{name}] {i}/{len(tasks)}  {latency:5.1f}s  sim={s.token_similarity:.2f}  "
                f"halluc={s.hallucinated}",
                flush=True,
            )
    return aggregate(scores) | {"avg_latency_s": round(sum(latencies) / len(latencies), 2)}


def write_table(table: dict, public_dir: Path) -> str:
    cols = [
        "hallucinated_call_rate",
        "answers_with_hallucination",
        "function_recall",
        "function_precision",
        "unknown_field_rate",
        "token_similarity",
        "balanced_syntax",
        "avg_latency_s",
    ]
    lines = ["| config | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for name, row in table.items():
        lines.append(f"| {name} | " + " | ".join(str(row[c]) for c in cols) + " |")
    text = "\n".join(lines) + "\n"
    (public_dir / "generation.json").write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8")
    (public_dir / "generation.md").write_text(text, encoding="utf-8")
    return text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-dir", type=Path, default=ROOT / "private/eval")
    parser.add_argument("--results-dir", type=Path, default=ROOT / "evaluation/results")
    parser.add_argument("--configs", default="base,base+rag,ft,ft+rag")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--resume", action="store_true", help="skip tasks already present in the logs")
    parser.add_argument("--retrieval-only", action="store_true")
    parser.add_argument(
        "--min-similarity",
        default=None,
        help="retrieval-only: comma-separated thresholds to sweep, e.g. 0.70,0.75,0.80",
    )
    args = parser.parse_args()

    tasks = load_tasks(args.eval_dir / "benchmark.jsonl", args.limit)
    overrides = {
        "data_dir": args.eval_dir / "data",
        "index_dir": args.eval_dir / "index",
    }
    if not args.retrieval_only:
        overrides["llm_backend"] = "hf"
    settings = Settings(**overrides)
    engine = DataHubCopilot.from_settings(settings)
    scorer = Scorer(engine.catalog)
    public_dir = args.results_dir
    public_dir.mkdir(parents=True, exist_ok=True)

    if args.retrieval_only:
        thresholds = (
            [float(x) for x in args.min_similarity.split(",")]
            if args.min_similarity
            else [settings.min_similarity]
        )
        sweep = {}
        for threshold in thresholds:
            engine.settings.min_similarity = threshold
            sweep[str(threshold)] = retrieval_eval(engine, tasks, scorer)
            print(f"min_similarity={threshold}: {sweep[str(threshold)]}", flush=True)
        (public_dir / "retrieval.json").write_text(json.dumps(sweep, indent=1) + "\n", encoding="utf-8")
        return

    private_dir = args.eval_dir / "results"
    private_dir.mkdir(parents=True, exist_ok=True)
    table = {}
    for name in args.configs.split(","):
        if CONFIGS[name].use_adapter and not engine.llm.has_adapter:
            print(
                f"[{name}] skipped: no LoRA adapter loaded (set DHC_ADAPTER_PATH)",
                flush=True,
            )
            continue
        table[name] = run_config(engine, scorer, name, tasks, private_dir / f"{name}.jsonl", args)
        print(write_table(table, public_dir), flush=True)  # partial table after each config


if __name__ == "__main__":
    main()
