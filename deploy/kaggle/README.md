# Running DataHub Copilot on Kaggle

Kaggle gives ~30 h/week of free GPU time (Tesla T4, 16 GB), which is enough to run
Qwen2.5-Coder-7B in 4-bit with the DataHub Copilot LoRA adapter (~6 GB) and the E5 embedder.

| Notebook | Purpose | Runtime |
|---|---|---|
| [`datahub_copilot_server.ipynb`](datahub_copilot_server.ipynb) | serves the API + web UI through a public Cloudflare tunnel | interactive session |
| [`datahub_copilot_train.ipynb`](datahub_copilot_train.ipynb) | retrains the LoRA adapter (v2) on the clean dataset, see [training/](../../training/README.md) | ≈ 9 h on a T4, run as a background commit |
| [`datahub_copilot_eval.ipynb`](datahub_copilot_eval.ipynb) | benchmark on 100 held-out rules (retrieval + 4 generation configs) | ≈ 5 h for 100 tasks (≈ 1 h for 20), run as a background commit |

## 1. Create the two private datasets (once)

*Datasets → New dataset*, visibility **Private**:

| Dataset | Upload |
|---|---|
| `datahub-copilot-kb` | the 6 JSON files of `private/data/` (`schema.json`, `functions.json`, `methods.json`, `services.json`, `language.json`, `rules.json`) |
| `datahub-copilot-adapter-v2` | the output of `datahub_copilot_train.ipynb` (see 3c), or any LoRA folder / `.zip` containing `adapter_config.json` and `adapter_model.safetensors` |

The notebooks search `/kaggle/input`: the knowledge base is the `rules.json` / `functions.json` of the
dataset whose name contains `KB_MATCH` (default `datahub-copilot-kb`), the adapter is the first
`adapter_config.json` whose path contains `ADAPTER_MATCH`. Copies of the catalog and the Trainer
checkpoints found in a training-output dataset are ignored, so nesting does not matter.

## 2. Import a notebook

*Code → New notebook → File → Import notebook*, pick the `.ipynb` from this folder, then:

- *Settings → Accelerator*: **GPU T4 x1** (or x2) - *Settings → Internet*: **On**;
- *Add Input*: attach the two datasets;
- `REPO_URL` already points to this repository (change it if you use a fork).

## 3a. Chat with DataHub Copilot

Run `datahub_copilot_server.ipynb` cell by cell (*Run all*). After ≈ 5 minutes the tunnel cell prints a
`https://<random>.trycloudflare.com` URL: open it in any browser. Keep the last cell running;
the URL changes at every session.

## 3b. Evaluate

Open `datahub_copilot_eval.ipynb`, then *Save Version → Save & Run All (Commit)*. When the version finishes,
download `results/retrieval.json`, `results/generation.json` and `results/generation.md` from the
*Output* tab and copy them to `evaluation/results/`. They contain aggregated numbers only.
The per-task answers under `eval/results/` contain proprietary code and must stay private.

## 3c. Retrain the adapter

Run `datahub_copilot_train.ipynb` with *Save & Run All (Commit)* (only `datahub-copilot-kb` is
needed). When it finishes, open the version → *Output* → **New Dataset** from
`datahub-copilot-adapter-v2` (Private). Kaggle copies the whole output (checkpoints, code, eval
catalog, ≈ 850 MB): that is fine, the notebooks only pick the final adapter. Attach it to the
evaluation or server notebook; set `ADAPTER_MATCH = "v2"` if another adapter is attached too.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `CUDA out of memory` | use *GPU T4 x2* or set `DHC_EMBEDDING_DEVICE=cpu` |
| tunnel URL not printed | re-run the tunnel cell; check `/kaggle/working/tunnel.log` |
| server exits during start | see `/kaggle/working/datahub-copilot-server.log` (last cell) |
| session stopped mid-evaluation | re-run: `--resume` skips the tasks already done |
