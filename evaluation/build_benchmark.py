"""Build the evaluation benchmark from the real business rules (held-out split).

* ``N`` rules are sampled (seeded) among the scripts of reasonable size;
* each becomes a generation task: the rule's metadata is turned into an instruction and
  its script is the reference answer;
* the sampled rules are **removed** from a copy of the catalog used for evaluation, so the
  retriever can never hand the reference script to the model ("similar rules" leakage).

Outputs (confidential, git-ignored):
    private/eval/data/*.json         catalog without the test rules
    private/eval/benchmark.jsonl     the tasks

Usage:  python evaluation/build_benchmark.py [--n 100] [--seed 42]
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def instruction_for(rule: dict) -> str:
    desc = " ".join(rule["description"].split()) or rule["name"]
    kind = (rule["type"] or "business").lower()
    article = "an" if kind[0] in "aeiou" else "a"
    parts = [f'Write the script of {article} {kind} rule named "{rule["name"]}"']
    if rule["trigger"]:
        parts.append(f'triggered by "{rule["trigger"]}"')
    if rule["scope"]:
        parts.append(f'with scope "{rule["scope"]}"')
    return ", ".join(parts) + f". Purpose: {desc}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT / "private/data")
    parser.add_argument("--out", type=Path, default=ROOT / "private/eval")
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-chars", type=int, default=60)
    parser.add_argument("--max-chars", type=int, default=1500)
    args = parser.parse_args()

    rules = json.loads((args.data / "rules.json").read_text(encoding="utf-8"))
    candidates = [
        r
        for r in rules
        if args.min_chars <= len(r["script"]) <= args.max_chars and len(r["description"].split()) >= 4
    ]
    random.Random(args.seed).shuffle(candidates)
    test = candidates[: args.n]
    test_codes = {r["code"] for r in test}

    data_out = args.out / "data"
    if data_out.exists():
        shutil.rmtree(data_out)
    data_out.mkdir(parents=True)
    for f in args.data.glob("*.json"):
        if f.name != "rules.json":
            shutil.copy(f, data_out / f.name)
    remaining = [r for r in rules if r["code"] not in test_codes]
    (data_out / "rules.json").write_text(
        json.dumps(remaining, indent=1, ensure_ascii=False), encoding="utf-8"
    )

    with (args.out / "benchmark.jsonl").open("w", encoding="utf-8") as fh:
        for r in test:
            task = {
                "id": r["code"],
                "instruction": instruction_for(r),
                "reference": r["script"],
                "type": r["type"],
                "trigger": r["trigger"],
            }
            fh.write(json.dumps(task, ensure_ascii=False) + "\n")

    print(
        f"{len(candidates)} eligible rules, {len(test)} held out, {len(remaining)} kept in the eval catalog"
    )
    print(f"-> {args.out / 'benchmark.jsonl'}  /  {data_out}")


if __name__ == "__main__":
    main()
