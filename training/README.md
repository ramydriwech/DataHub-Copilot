# Fine-tuning v2

The internship adapter (see [experiments/07](../experiments/07_finetune_qwen2.5_coder_7b_optuna.ipynb))
had three problems that the first evaluation made visible:

| Problem (v1) | Consequence | Fix (v2) |
|---|---|---|
| Scripts stored as JSON-escaped strings in the dataset | the model answers on one line with literal `\n` / `\"` | real multi-line code in ```` ```dsl ```` blocks |
| `max_steps=200` overrode the epoch count | ~12 % of one epoch seen | full epochs (2 by default) with a time guard |
| Model selected on the *training* loss, no validation set | over-fitting is invisible | validation split by group, best checkpoint on `eval_loss` |
| Prompts without retrieved context | the model never learned to *use* the documentation | 35 % of the prompts carry the RAG context, built exactly as at inference |

## Dataset

[`build_dataset.py`](build_dataset.py) turns a catalog into prompt/completion pairs:

| Task | Source | Example prompt |
|---|---|---|
| `generate` | existing rules | *Write the script of an autonomous rule named "…" …* |
| `explain` | existing rules | *Explain what this business rule does: ```dsl …```* |
| `function` / `method` | API reference + a real usage line mined from the rules | *How do I use strsub in a business rule?* |
| `service` | services catalog | *What does the service … do and how do I call it?* |
| `schema` | classes and tables (400 most informative tables) | *Which fields does the table … contain?* |
| `language` | language reference | *Explain this part of the business-rule language: Loops.* |

It must be built from the **evaluation catalog** written by `evaluation/build_benchmark.py`,
which already excludes the 100 held-out benchmark rules. The target rule is also removed from its
own retrieved context. On the real knowledge base, this gives ≈ 3,300 examples (≈ 2.6 M tokens
without context).

```bash
python training/build_dataset.py --data private/eval/data --out private/train                 # no context
python training/build_dataset.py --data … --index-dir … --context-ratio 0.35 --out …          # with context (GPU)
```

## Training

[`deploy/kaggle/datahub_copilot_train.ipynb`](../deploy/kaggle/datahub_copilot_train.ipynb) runs
everything on a Kaggle T4: benchmark split → dataset with context → QLoRA training (r = 16, all
projections, completion-only loss, cosine schedule, best checkpoint on validation loss) → adapter
saved in `/kaggle/working/datahub-copilot-adapter-v2`. It takes about 4–6 hours for 2 epochs.
