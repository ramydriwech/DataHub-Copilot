"""Publish the internship notebooks as clean, shareable experiments.

For every original Colab notebook (kept in the git-ignored ``private/original/notebooks``):

* all outputs and execution counts are removed - they contain proprietary data;
* secrets (Hugging Face / W&B tokens) are redacted;
* Colab-specific metadata is dropped;
* a header cell explains what the experiment was and where it led.

Usage:  python scripts/clean_notebooks.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "private" / "original" / "notebooks"
DST = ROOT / "experiments"

# original file -> (published name, title, one-line summary)
NOTEBOOKS = {
    "BR_Dataset_Generation.ipynb": (
        "01_dataset_generation_zephyr.ipynb",
        "Instruction dataset generation",
        "Few-shot prompting of Zephyr-7B to turn exported business rules into instruction/code pairs.",
    ),
    "schema_loader.ipynb": (
        "02_knowledge_base_parsing.ipynb",
        "Knowledge-base parsing and first vector store",
        "Parsers for the DataHub exports (classes, tables, fields, functions, methods, services, language docs) and first ChromaDB experiments.",
    ),
    "RAG_GenBR.ipynb": (
        "03_rag_vector_index.ipynb",
        "RAG vector index",
        "Builds the four ChromaDB collections (schema, services, functions, methods) with multilingual-e5-large-instruct.",
    ),
    "DSL_Llama_7B_train.ipynb": (
        "04_finetune_codellama_7b.ipynb",
        "Fine-tuning CodeLlama-7B-Instruct (QLoRA)",
        "First fine-tuning baseline with Unsloth on 897 instruction/code pairs.",
    ),
    "GENBR_Fine_Tune_Example.ipynb": (
        "05_finetune_qwen2.5_coder_1.5b_v1.ipynb",
        "Fine-tuning Qwen2.5-Coder-1.5B (v1)",
        "LoRA on all projection layers, 2,300 training pairs, custom chat formatting.",
    ),
    "FineTuning.ipynb": (
        "06_finetune_qwen2.5_coder_1.5b_v2.ipynb",
        "Fine-tuning Qwen2.5-Coder-1.5B (v2)",
        "SFTTrainer with the native Qwen chat template, 1,475 cleaned pairs, 1,500 steps.",
    ),
    "GENBR_Fine_Tune_Example_Unsloth_with_optuna.ipynb": (
        "07_finetune_qwen2.5_coder_7b_optuna.ipynb",
        "Fine-tuning Qwen2.5-Coder-7B with Optuna",
        "Hyper-parameter search (LoRA rank/alpha/dropout, learning rate...) and training of the adapter used by DataHub Copilot.",
    ),
    "FT_embedder.ipynb": (
        "08_embedder_finetuning.ipynb",
        "Embedding-model fine-tuning (negative result)",
        (
            "E5 fine-tuned on 99k synthetic query/field pairs with CosineSimilarityLoss and positives only: "
            "the model collapsed (all similarities = 1.0). A contrastive loss with in-batch negatives "
            "(MultipleNegativesRankingLoss) is the right tool."
        ),
    ),
    "Pipeline_Model_GenBR.ipynb": (
        "09_pipeline_prototype.ipynb",
        "End-to-end pipeline prototype",
        "First RAG + fine-tuned model pipeline (Phi-3 keyword extraction). Superseded by the `backend/datahub_copilot` package.",
    ),
    "generate_inst_code.ipynb": (
        "10_adapter_inference_test.ipynb",
        "Adapter inference test",
        "Loads the 7B adapter with the training system prompt and checks generation quality.",
    ),
}

SECRET_PATTERNS = [
    (re.compile(r"hf_[A-Za-z0-9]{20,}"), "<HF_TOKEN>"),
    (re.compile(r"(wandb\.login\(\s*key\s*=\s*)[\"'][^\"']+[\"']"), r'\1"<WANDB_KEY>"'),
]


# Real DataHub rules used as few-shot examples / test input are replaced by fictional ones
# (same rules as in data/sample) so that no proprietary script is published.
FICTIONAL_FEW_SHOT = r'''few_shot_examples = """
### Example 1:
Input:
- Name: Alert defaults
- Type: Autonomous
- Trigger: Object to be saved
- Scope: Scope Class Name : DhAlert,Context : ALERT
- Description: This rule initialises the creation fields of a new alert.
- Script: obj1.CREATED_DATE ?= date();\r\nobj1.CREATED_BY ?= actualuserid();\r\nobj1.ALERT_STATUS ?= \"OPEN\";

Output:
{"instruction": "Write the script of an Autonomous business rule named Alert defaults, triggered by 'Object to be saved' and scoped to 'Scope Class Name : DhAlert,Context : ALERT', that initialises the creation fields of a new alert.", "code": "obj1.CREATED_DATE ?= date();\\nobj1.CREATED_BY ?= actualuserid();\\nobj1.ALERT_STATUS ?= \\\"OPEN\\\";"}

### Example 2:
Input:
- Name: Round trade fees
- Type: Autonomous
- Trigger: Trigger Type : Record created,Trigger Table Name: TRADE_FEE
- Scope: Scope Class Name : DhTrade,Context : TRADE
- Description: Rounds every fee amount of the trade to 2 decimals when a fee is added.
- Script: foreach obj1.TRADE_FEE do {\r\n  obj1.FEE_AMOUNT := round(obj1.FEE_AMOUNT, 2);\r\n}

Output:
{"instruction": "Write the script of an Autonomous business rule named Round trade fees, triggered by Trigger Type : Record created,Trigger Table Name: TRADE_FEE and scoped to Scope Class Name : DhTrade,Context : TRADE, that rounds every fee amount of the trade to 2 decimals.", "code": "foreach obj1.TRADE_FEE do {\\n  obj1.FEE_AMOUNT := round(obj1.FEE_AMOUNT, 2);\\n}"}
""".strip()'''

FICTIONAL_TEST_RULE = """input_rule = {
    "code": "DEMO_DIVIDE_100",
    "name": "divide by 100",
    "description": "Internal function returning its first argument divided by 100.",
    "type": "Multi Object",
    "trigger": "Trigger Type : Internal process,Call Name: DEMO_DIVIDE_100",
    "script": "return arg1 / 100;",
    "scopeClass": "None",
}
"""

CONTENT_REPLACEMENTS = [
    (
        re.compile(r'few_shot_examples = """.*?"""\.strip\(\)', re.DOTALL),
        FICTIONAL_FEW_SHOT,
    ),
    (re.compile(r"input_rule = \{.*?\n\s*\}\s*$", re.DOTALL), FICTIONAL_TEST_RULE),
]


def redact(text: str) -> str:
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    for pattern, replacement in CONTENT_REPLACEMENTS:
        text = pattern.sub(lambda _m, r=replacement: r, text)
    return text


def clean(nb: dict, title: str, summary: str) -> dict:
    cells = []
    for cell in nb["cells"]:
        source = redact("".join(cell.get("source", [])))
        if cell["cell_type"] == "code" and not source.strip():
            continue  # drop empty cells
        new = {
            "cell_type": cell["cell_type"],
            "metadata": {},
            "source": source.splitlines(keepends=True),
        }
        if cell["cell_type"] == "code":
            new["execution_count"] = None
            new["outputs"] = []
        cells.append(new)

    header = {
        "cell_type": "markdown",
        "metadata": {},
        "source": [
            f"# {title}\n",
            "\n",
            f"{summary}\n",
            "\n",
            "> Archived internship experiment (NeoXam, summer 2025), run on Google Colab (T4).  \n",
            "> Outputs were removed and secrets redacted: the original data is confidential and is not part of this repository.  \n",
            "> See [`experiments/README.md`](README.md) for the context and lessons learned.",
        ],
    }
    kernel = {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {"name": "python"},
    }
    return {
        "cells": [header, *cells],
        "metadata": kernel,
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def main() -> None:
    DST.mkdir(exist_ok=True)
    for original, (published, title, summary) in NOTEBOOKS.items():
        nb = json.loads((SRC / original).read_text(encoding="utf-8"))
        cleaned = clean(nb, title, summary)
        text = json.dumps(cleaned, indent=1, ensure_ascii=False) + "\n"
        assert "hf_uZ" not in text, f"secret left in {published}"
        (DST / published).write_text(text, encoding="utf-8")
        print(f"{original:<52} -> experiments/{published}  ({len(text) // 1024} KB)")


if __name__ == "__main__":
    main()
