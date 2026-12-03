"""Build the supervised fine-tuning set (v2) from a DataHub Copilot catalog.

Fixes the issues of the internship dataset (see experiments/README.md):

* scripts are kept as real multi-line code inside ```dsl blocks (the v1 set stored them as
  JSON-escaped strings, so the adapter learned to answer with literal ``\\n``);
* prompts are built with :func:`datahub_copilot.prompting.build_messages`, i.e. *exactly* the
  inference format, and a share of the examples carry the retrieved context (RAG-aware tuning)
  - the target rule is always removed from its own context;
* the catalog passed with ``--data`` should be the *evaluation* catalog written by
  ``evaluation/build_benchmark.py``, which already excludes the held-out benchmark rules;
* train / validation are split by group (a rule and all its variants stay on the same side).

Example tasks: write a rule, explain a script, document a function / method / service (with a
real usage line), describe a table, explain a language feature.

Usage:
    python training/build_dataset.py --data private/eval/data --out private/train            # no context
    python training/build_dataset.py --data ... --index-dir ... --context-ratio 0.5           # GPU recommended
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from datahub_copilot.catalog import Catalog, DataClass, Function, LanguageSection, Method, Rule, Service
from datahub_copilot.prompting import ChatMessage, build_messages

MAX_SCRIPT_CHARS = 2500
MAX_FIELDS_PER_TABLE = 30
MAX_SCHEMA_EXAMPLES = 400  # tables are numerous and repetitive: keep the most informative
CALL = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\s*\(")
METHOD_CALL = re.compile(r"\.\s*([A-Za-z_]\w*)\s*\(")

GENERATE_TEMPLATES = [
    'Write the script of {article} {kind} rule named "{name}"{trigger}{scope}. Purpose: {desc}',
    "I need a business rule that does the following: {desc}{trigger_sentence}{scope_sentence}",
    "Can you write a DataHub business rule for this requirement? {desc}",
    'Generate the DSL script for the rule "{name}": {desc}',
]
EXPLAIN_TEMPLATES = [
    "Explain what this business rule does:\n```dsl\n{script}\n```",
    "What is the purpose of this script?\n```dsl\n{script}\n```",
]


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def _code_block(script: str) -> str:
    return f"```dsl\n{script.strip()}\n```"


def _usage_lines(rules: list[Rule]) -> tuple[dict[str, str], dict[str, str]]:
    """Shortest real line calling each function / method, used as a usage example."""
    functions: dict[str, str] = {}
    methods: dict[str, str] = {}
    for rule in rules:
        for line in rule.script.splitlines():
            line = line.strip()
            # complete, self-contained statements only
            if not 12 <= len(line) <= 160 or line.startswith("//") or not line.endswith(";"):
                continue
            if line.count("(") != line.count(")") or line.count('"') % 2:
                continue
            for name in CALL.findall(line):
                key = name.lower()
                if key not in functions or len(line) < len(functions[key]):
                    functions[key] = line
            for name in METHOD_CALL.findall(line):
                key = name.lower()
                if key not in methods or len(line) < len(methods[key]):
                    methods[key] = line
    return functions, methods


# ----------------------------------------------------------------------------- tasks
def generation_examples(rules: list[Rule], rng: random.Random) -> list[dict]:
    out = []
    for r in rules:
        desc = _clean(r.description)
        if len(r.script) > MAX_SCRIPT_CHARS or len(desc.split()) < 4:
            continue
        kind = (r.type or "business").lower()
        template = rng.choice(GENERATE_TEMPLATES)
        user = template.format(
            article="an" if kind[0] in "aeiou" else "a",
            kind=kind,
            name=r.name,
            desc=desc,
            trigger=f', triggered by "{r.trigger}"' if r.trigger else "",
            scope=f', with scope "{r.scope}"' if r.scope else "",
            trigger_sentence=f" It is triggered by: {r.trigger}." if r.trigger else "",
            scope_sentence=f" Scope: {r.scope}." if r.scope else "",
        )
        out.append(
            {
                "id": f"generate:{r.code}",
                "group": f"rule:{r.code}",
                "task": "generate",
                "user": user,
                "assistant": _code_block(r.script),
                "exclude": [f"rule:{r.code}"],
            }
        )
    return out


def explanation_examples(rules: list[Rule], rng: random.Random) -> list[dict]:
    out = []
    for r in rules:
        desc = (r.description or "").strip()
        if len(r.script) > MAX_SCRIPT_CHARS or len(desc.split()) < 6:
            continue
        meta = ", ".join(
            x for x in (r.type and f"type: {r.type}", r.trigger and f"trigger: {r.trigger}") if x
        )
        answer = desc + (f"\n\nRule configuration — {meta}." if meta else "")
        out.append(
            {
                "id": f"explain:{r.code}",
                "group": f"rule:{r.code}",
                "task": "explain",
                "user": rng.choice(EXPLAIN_TEMPLATES).format(script=r.script.strip()),
                "assistant": answer,
                "exclude": [f"rule:{r.code}"],
            }
        )
    return out


def function_examples(functions: list[Function], usage: dict[str, str], rng: random.Random) -> list[dict]:
    out = []
    for fn in functions:
        if not fn.description:
            continue
        answer = f"`{fn.name}({fn.parameters})` — {fn.description.strip()}"
        if fn.mandatory_params is not None and fn.mandatory_params >= 0:
            answer += f"\n\nMandatory arguments: {fn.mandatory_params}."
        if fn.name.lower() in usage:
            answer += f"\n\nExample:\n{_code_block(usage[fn.name.lower()])}"
        question = rng.choice(
            [
                f"What does the function {fn.name} do?",
                f"How do I use {fn.name} in a business rule?",
                f"What are the parameters of {fn.name}?",
            ]
        )
        out.append(
            {
                "id": f"function:{fn.name}",
                "group": f"function:{fn.name}",
                "task": "function",
                "user": question,
                "assistant": answer,
                "exclude": [],
            }
        )
    return out


def method_examples(methods: list[Method], usage: dict[str, str], rng: random.Random) -> list[dict]:
    out = []
    for m in methods:
        if not m.description:
            continue
        answer = f"`{m.class_name}.{m.name}({m.parameters})` — {m.description.strip()}"
        if m.name.lower() in usage:
            answer += f"\n\nExample:\n{_code_block(usage[m.name.lower()])}"
        question = rng.choice(
            [
                f"What does the method {m.name} of {m.class_name} do?",
                f"How do I call {m.name} on a {m.class_name} object?",
            ]
        )
        out.append(
            {
                "id": f"method:{m.class_name}.{m.name}",
                "group": f"method:{m.class_name}.{m.name}",
                "task": "method",
                "user": question,
                "assistant": answer,
                "exclude": [],
            }
        )
    return out


def service_examples(services: list[Service]) -> list[dict]:
    out = []
    for s in services:
        if not s.description:
            continue
        answer = f"**{s.code}** ({s.name}, category {s.category}) — {s.description.strip()}"
        if s.arguments:
            answer += f"\n\nArguments:\n{s.arguments.strip()}"
        answer += f"\n\nCall it from a rule with:\n{_code_block(f'status := callservice({json.dumps(s.code)}, ...);')}"
        out.append(
            {
                "id": f"service:{s.code}",
                "group": f"service:{s.code}",
                "task": "service",
                "user": f"What does the service {s.code} do and how do I call it?",
                "assistant": answer,
                "exclude": [],
            }
        )
    return out


def schema_examples(classes: list[DataClass]) -> list[dict]:
    """One example per table; primary tables and tables with mandatory fields come first."""
    out = []
    for c in classes:
        for t in c.tables:
            fields = [f for f in c.fields if f.table == t.name]
            if not fields:
                continue
            lines = []
            for f in fields[:MAX_FIELDS_PER_TABLE]:
                flags = [x for x, on in (("mandatory", f.mandatory), ("unique", f.unique)) if on]
                if f.reference_table:
                    flags.append(f"→ {f.reference_table}")
                suffix = f" [{', '.join(flags)}]" if flags else ""
                lines.append(f"- `{f.name}` ({f.type or '?'}) — {f.label or f.short_label}{suffix}")
            more = len(fields) - MAX_FIELDS_PER_TABLE
            header = f"Table `{t.name}` of class `{c.name}`" + (
                " (primary table" if t.is_primary else " (child table"
            )
            header += f", key `{t.primary_key}`)" if t.primary_key else ")"
            answer = header + ":\n" + "\n".join(lines) + (f"\n- … and {more} more fields" if more > 0 else "")
            out.append(
                {
                    "id": f"schema:{c.name}.{t.name}",
                    "group": f"schema:{c.name}",
                    "task": "schema",
                    "user": f"Which fields does the table {t.name} of class {c.name} contain?",
                    "assistant": answer,
                    "exclude": [],
                    "priority": (int(t.is_primary), sum(f.mandatory for f in fields)),
                }
            )
    return sorted(out, key=lambda e: (-e["priority"][0], -e["priority"][1], e["id"]))


def language_examples(sections: list[LanguageSection]) -> list[dict]:
    return [
        {
            "id": f"language:{i}",
            "group": f"language:{i}",
            "task": "language",
            "user": f"Explain this part of the business-rule language: {s.section}.",
            "assistant": s.content.strip(),
            "exclude": [],
        }
        for i, s in enumerate(sections)
    ]


def build_examples(catalog: Catalog, seed: int) -> list[dict]:
    rng = random.Random(seed)
    fn_usage, method_usage = _usage_lines(catalog.rules)
    return (
        generation_examples(catalog.rules, rng)
        + explanation_examples(catalog.rules, rng)
        + function_examples(catalog.functions, fn_usage, rng)
        + method_examples(catalog.methods, method_usage, rng)
        + service_examples(catalog.services)
        + schema_examples(catalog.classes)[:MAX_SCHEMA_EXAMPLES]
        + language_examples(catalog.language)
    )


# ------------------------------------------------------------------------ formatting
def to_chat(examples: list[dict], engine=None, context_ratio: float = 0.0, seed: int = 0) -> list[dict]:
    """Convert to TRL prompt/completion records, adding retrieved context to a share of them."""
    rng = random.Random(seed)
    records = []
    for ex in examples:
        context = None
        if engine is not None and rng.random() < context_ratio:
            result = engine.retrieve(ex["user"])
            items = [i for i in result.items if i.id not in set(ex["exclude"])]
            context = engine.retriever.render(items) or None
        messages = build_messages([ChatMessage("user", ex["user"])], context)
        records.append(
            {
                "id": ex["id"],
                "group": ex["group"],
                "task": ex["task"],
                "with_context": context is not None,
                "prompt": messages,
                "completion": [{"role": "assistant", "content": ex["assistant"]}],
            }
        )
    return records


def split_by_group(records: list[dict], val_ratio: float, seed: int) -> tuple[list[dict], list[dict]]:
    groups = sorted({r["group"] for r in records})
    random.Random(seed).shuffle(groups)
    val_groups = set(groups[: max(1, int(len(groups) * val_ratio))])
    train = [r for r in records if r["group"] not in val_groups]
    val = [r for r in records if r["group"] in val_groups]
    return train, val


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", type=Path, required=True, help="catalog dir (use the eval catalog)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--index-dir", type=Path, help="vector index dir (needed with --context-ratio > 0)")
    parser.add_argument("--context-ratio", type=float, default=0.0)
    parser.add_argument("--val-ratio", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    catalog = Catalog.load(args.data)
    examples = build_examples(catalog, args.seed)

    engine = None
    if args.context_ratio > 0:
        from datahub_copilot.config import Settings
        from datahub_copilot.pipeline import DataHubCopilot

        settings = Settings(data_dir=args.data, index_dir=args.index_dir, llm_backend="mock")
        engine = DataHubCopilot.from_settings(settings)

    records = to_chat(examples, engine, args.context_ratio, args.seed)
    train, val = split_by_group(records, args.val_ratio, args.seed)

    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train.jsonl", train), ("val.jsonl", val)):
        with (args.out / name).open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    chars = [sum(len(m["content"]) for m in r["prompt"] + r["completion"]) for r in records]
    stats = {
        "examples": len(records),
        "train": len(train),
        "val": len(val),
        "per_task": dict(Counter(r["task"] for r in records)),
        "with_context": sum(r["with_context"] for r in records),
        "avg_chars": round(sum(chars) / max(1, len(chars))),
        "approx_tokens_total": round(sum(chars) / 3.5),
    }
    (args.out / "stats.json").write_text(json.dumps(stats, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=1))
    groups = defaultdict(int)
    for r in val:
        groups[r["task"]] += 1
    print("validation per task:", dict(groups))


if __name__ == "__main__":
    main()
