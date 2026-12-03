<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="DataHub Copilot logo" />

# DataHub Copilot

**An AI copilot that writes, explains and debugs business rules for the NeoXam DataHub platform.**

Retrieval-augmented generation over the platform's data model and APIs, a LoRA fine-tuned
Qwen2.5-Coder-7B, and a Claude-style web interface.

[![CI](https://github.com/ramydriwech/DataHub-Copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/ramydriwech/DataHub-Copilot/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-SSE-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Model](https://img.shields.io/badge/Qwen2.5--Coder--7B-QLoRA-6E56CF)
![License](https://img.shields.io/badge/license-MIT-green)

<img src="docs/images/demo.gif" width="860" alt="DataHub Copilot writing a business rule, then showing the retrieved sources" />

<sub>Real model (Qwen2.5-Coder-7B + adapter v2, greedy decoding) on the fictional sample knowledge base; the wait for the model is sped up ×5.</sub>

</div>

---

## Why

NeoXam **DataHub** is a financial data-management platform. Its behaviour is customised with
*business rules* written in a proprietary scripting language: hundreds of functions, object
methods and server services, on top of a data model of 233 classes and 12,000+ fields.
General-purpose LLMs have never seen this language. Asked to "trace a message in the log",
they invent a plausible `logMessage(...)`, while the real function is `msgtrace(...)`.

DataHub Copilot was built during a summer internship at NeoXam to close that gap:

- **Fine-tuning** teaches a code model the syntax and idioms of the language.
- **Retrieval** grounds every answer in the real catalog (fields, functions, services, existing
  rules), so the model uses identifiers that actually exist.

## Features

- 💬 **Chat UI**: streaming answers, conversation history, DSL syntax highlighting, light and dark themes.
- 🔎 **Transparent retrieval**: every answer lists the documents given to the model, tagged
  *exact*, *usage*, *semantic* or *expansion*.
- 🎯 **Hybrid retrieval**:
  - deterministic entity linking for identifiers written verbatim (`getObjects(`, `obj.TRADE_DATE`, `callservice("…")`);
  - E5 embeddings + ChromaDB for everything else;
  - the functions called by the example rules are documented too (*usage* expansion);
  - automatic expansion with the mandatory fields of the tables involved.
- 🧩 **Few-shot from real rules**: the most similar existing rules are injected as examples.
- 🧠 **Fine-tuned model**: Qwen2.5-Coder-7B-Instruct in 4-bit NF4 with a LoRA adapter (r = 16),
  trained for 2 epochs on ~3.2k instruction/code pairs (8.7 h on one Kaggle T4). The adapter can be
  toggled per request to compare.
- ⚡ **Runs anywhere**:
  - CPU *demo mode* for development, with real retrieval and a placeholder answer;
  - GPU mode on a free Kaggle T4, exposed through a Cloudflare tunnel.
- ✅ **Tested**: unit and API tests run on a fictional sample knowledge base, so the CI needs neither GPU nor confidential data.

## Architecture

```mermaid
flowchart LR
    U([User]) --> UI[React UI]
    UI -- "POST /api/chat (SSE)" --> API[FastAPI]
    API --> EL[Entity linker]
    API --> VS[(ChromaDB · E5 embeddings)]
    EL --> R[Retriever<br/>rank · expand · pack]
    VS --> R
    R -- context --> LLM[Qwen2.5-Coder-7B 4-bit<br/>+ DataHub Copilot LoRA]
    LLM -- tokens --> UI
    R -- sources --> UI
```

Details: [docs/architecture.md](docs/architecture.md).

## Results

The benchmark holds out 100 real business rules. Each rule's metadata becomes an instruction and
its script is the reference answer. The test rules are also removed from the retrieval index,
so the model is never shown the answer. Metrics are computed automatically
([evaluation/metrics.py](evaluation/metrics.py)); raw numbers are in
[evaluation/results/](evaluation/results/). Greedy decoding, 512 new tokens, one Kaggle T4.

| Configuration | Hallucinated calls ↓ | Answers with a hallucination ↓ | Function recall ↑ | Unknown fields ↓ | Token similarity ↑ | Balanced syntax ↑ | Latency |
|---|---|---|---|---|---|---|---|
| Qwen2.5-Coder-7B (base) | 85.6 % | 81 % | 0.03 | 37 % | 0.14 | 100 % | 42 s |
| base + RAG | 12.2 % | 30 % | **0.49** | **17 %** | 0.34 | **97 %** | 68 s |
| fine-tuned v2 | 2.7 % | 11 % | 0.27 | 57 % | 0.22 | 87 % | 24 s |
| **fine-tuned v2 + RAG (DataHub Copilot, default)** | **1.8 %** | **8 %** | 0.45 | 33 % | **0.42** | 93 % | 47 s |

- _Hallucinated calls_: share of function calls that exist neither in the catalog nor in the language.
- _Function recall_: share of the catalog functions used by the reference script that the generated
  script also uses.
- _Unknown fields_: share of `object.FIELD` accesses whose field does not exist in the data model.
- _Token similarity_: `difflib` ratio between the generated and the reference scripts (DSL tokens).

What the numbers say:

- **Retrieval does most of the grounding**: it divides invented calls by 7 and brings function recall
  from 0.03 to 0.49. It puts the documentation of 46 % of the needed functions in the prompt, and
  60 % of them are visible somewhere in the context (documentation or example rules), in 35 ms.
- **Fine-tuning teaches the style of the language**: with RAG, adapter v2 cuts invented calls from
  12.2 % to 1.8 % and writes scripts closer to the real ones (similarity higher on 63 tasks out of
  100, lower on 34). Its answers are as short as the reference scripts (≈ 690 vs 580 characters,
  against ≈ 1,800 for the base model with RAG), hence the lower latency.
- **Its trade-offs**: it uses slightly fewer of the expected functions (recall 0.45 vs 0.49) and invents
  more field names (33 % vs 17 %): it relies on memorised field patterns where the base model copies
  them from the context. 13 % of its answers fall into a repetition loop and hit the 512-token limit.
- 10 benchmark rules have a near-duplicate in the catalog (difflib ratio ≥ 0.95: templated rules such
  as one data load per provider), which RAG legitimately reuses. Without them: base + RAG 13.5 %
  hallucinated calls, recall 0.44, similarity 0.30; fine-tuned v2 + RAG 2.0 %, 0.40 and 0.37.
- **Adapter v2** (QLoRA r = 16, 2 epochs, 3,155 examples, 35 % of them with retrieved context,
  validation loss 1.16 → 0.97) replaces the internship adapter (v1), which was worse than the base
  model with RAG on a 20-task smoke run (recall 0.29 vs 0.55, 40 % of truncated or unbalanced
  scripts). See [training/](training/).

## Repository structure

```
datahub-copilot/
├── backend/                 Python package `datahub_copilot` (FastAPI + RAG pipeline)
│   ├── datahub_copilot/
│   │   ├── catalog.py       typed knowledge base + lookup tables
│   │   ├── entities.py      deterministic entity linking
│   │   ├── documents.py     documents for embedding / Markdown rendering
│   │   ├── index.py         embedders + ChromaDB index
│   │   ├── retriever.py     hybrid retrieval, schema expansion, context packing
│   │   ├── prompting.py     training system prompt + chat messages
│   │   ├── llm/             mock (CPU) and Hugging Face (GPU, LoRA) backends
│   │   ├── pipeline.py      retrieve → prompt → stream
│   │   ├── api.py           REST + Server-Sent Events, serves the web UI
│   │   └── cli.py           `datahub-copilot index | serve | ask | retrieve`
│   └── tests/               pytest suite (runs on the public sample)
├── frontend/                React + TypeScript + Tailwind chat UI (Vite)
├── deploy/kaggle/           notebooks: serve and evaluate DataHub Copilot on a Kaggle GPU
├── evaluation/              benchmark builder, metrics, results
├── training/                clean fine-tuning dataset builder (adapter v2)
├── experiments/             cleaned internship notebooks (fine-tuning, RAG, embeddings)
├── data/sample/             fictional knowledge base (same format as the real one)
├── scripts/                 data recovery, sample generation, notebook cleaning
└── docs/                    architecture, images
```

## Quick start (CPU demo, 5 minutes)

Requirements: Python ≥ 3.10 and Node ≥ 18.

```bash
# 1. Backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -e "backend[dev]"
datahub-copilot index            # embeds the knowledge base (sample data unless private/data exists)
datahub-copilot serve            # http://127.0.0.1:8000

# 2. Frontend (another terminal)
cd frontend && npm install && npm run dev                 # http://localhost:5173
```

Without a GPU the backend runs in **demo mode** (`DHC_LLM_BACKEND=mock`). Retrieval is real,
and the answer summarises what would be sent to the model. Other useful commands:

```bash
datahub-copilot retrieve 'foreach t in objects do { t.cancel("x"); }' --context   # inspect retrieval
pytest backend/tests                                                    # run the test-suite
```

## Run the real model on Kaggle (free GPU)

1. Upload `private/data/` and the LoRA adapter as two **private** Kaggle datasets.
2. Import [`deploy/kaggle/datahub_copilot_server.ipynb`](deploy/kaggle/datahub_copilot_server.ipynb), choose *GPU T4*,
   turn *Internet* on, attach both datasets and run all cells.
3. Open the printed `https://….trycloudflare.com` URL. You can also point a locally served UI to it:
   `http://localhost:5173/?api=https://….trycloudflare.com`.

Step-by-step guide: [deploy/kaggle/README.md](deploy/kaggle/README.md).

## Evaluation

[`deploy/kaggle/datahub_copilot_eval.ipynb`](deploy/kaggle/datahub_copilot_eval.ipynb) runs the whole benchmark on a
Kaggle GPU as a background commit (about 5 hours for 100 tasks). The same steps can be run by hand:

```bash
python evaluation/build_benchmark.py --n 100                                  # held-out split (private data)
python evaluation/run_eval.py --retrieval-only --min-similarity 0.60,0.70,0.80   # retrieval recall + threshold sweep
python evaluation/run_eval.py --configs base,base+rag,ft,ft+rag --resume         # generation (GPU)
```

## Research path

The [`experiments/`](experiments/) folder keeps the internship notebooks: dataset generation with
Zephyr-7B, CodeLlama-7B and Qwen2.5-Coder 1.5B/7B fine-tunings, an Optuna search, an embedder
fine-tuning that failed and why, and the first pipeline prototype. Its README lists what each
experiment taught us and the prototype bugs fixed in the final package.

## Confidentiality

NeoXam data is not part of this repository: the DataHub catalog, the rules, the training set and
the adapter weights all stay private. Everything here runs on `data/sample/`, a fictional
knowledge base with the same format. The real data stays in the git-ignored `private/` folder.

## Authors

- **Rami Driouech**: retrieval pipeline, fine-tuning, application
- **Rima Chouchane**: dataset generation, knowledge-base parsing, fine-tuning

Supervised by **Abderrafaa Ben Amor** (NeoXam). Internship carried out at
[NeoXam](https://www.neoxam.com) as students of [SUP'COM](https://www.supcom.tn).

## License

MIT for the code in this repository. NeoXam DataHub and its documentation are the property of NeoXam.
