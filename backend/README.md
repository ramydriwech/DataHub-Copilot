# datahub_copilot (backend)

Python package behind DataHub Copilot: hybrid retrieval over the DataHub knowledge base, prompt
construction and streaming generation with Qwen2.5-Coder-7B + LoRA, exposed by a FastAPI app.

```bash
pip install -e ".[dev]"        # CPU / demo mode
pip install -e ".[gpu]"        # + transformers, peft, bitsandbytes for the real model
datahub-copilot --help
```

| Module | Role |
|---|---|
| `config.py` | settings (`DHC_*` environment variables) |
| `catalog.py` | typed knowledge base and lookup tables |
| `entities.py` | deterministic entity linking (functions, methods, services, classes, fields) |
| `documents.py` | documents for embedding, Markdown rendering for the prompt |
| `index.py` | embedders (E5 / hashing) and the ChromaDB index |
| `retriever.py` | exact + semantic retrieval, mandatory-field expansion, context packing |
| `prompting.py` | training system prompt and chat messages |
| `llm/` | `mock` (CPU) and `hf` (GPU, 4-bit + LoRA) backends |
| `pipeline.py` | retrieve → prompt → stream |
| `api.py` | `/api/health`, `/api/retrieve`, `/api/chat` (SSE); serves `frontend/dist` |
| `cli.py` | `datahub-copilot index / serve / ask / retrieve` |

See the [repository README](../README.md) and [docs/architecture.md](../docs/architecture.md).
