import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training"))

from build_dataset import build_examples, split_by_group, to_chat
from datahub_copilot.prompting import TRAINING_SYSTEM_PROMPT


def test_examples_cover_every_task(catalog):
    examples = build_examples(catalog, seed=0)
    tasks = {e["task"] for e in examples}
    assert tasks == {"generate", "explain", "function", "method", "service", "schema", "language"}
    generate = [e for e in examples if e["task"] == "generate"]
    # Real multi-line code in a fenced block, never JSON-escaped.
    assert all(e["assistant"].startswith("```dsl\n") and "\\n" not in e["assistant"] for e in generate)


def test_usage_examples_are_complete_statements(catalog):
    for e in build_examples(catalog, seed=0):
        if "Example:" in e["assistant"]:
            line = e["assistant"].split("```dsl\n", 1)[1].split("\n```")[0]
            assert line.endswith(";") and line.count("(") == line.count(")")


def test_prompts_match_inference_and_never_leak_the_target(catalog, engine):
    examples = [e for e in build_examples(catalog, seed=0) if e["task"] == "generate"]
    records = to_chat(examples, engine, context_ratio=1.0)
    for ex, rec in zip(examples, records, strict=True):
        system = rec["prompt"][0]["content"]
        assert system.startswith(TRAINING_SYSTEM_PROMPT)
        assert rec["with_context"]
        target_script = ex["assistant"].removeprefix("```dsl\n").removesuffix("\n```")
        assert target_script not in system


def test_split_keeps_groups_together(catalog):
    records = to_chat(build_examples(catalog, seed=0))
    train, val = split_by_group(records, val_ratio=0.2, seed=0)
    assert val and train
    assert not {r["group"] for r in train} & {r["group"] for r in val}
