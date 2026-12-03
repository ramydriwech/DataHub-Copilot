"""End-to-end DataHub Copilot pipeline: retrieve -> build prompt -> stream the answer."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from .catalog import Catalog
from .config import Settings
from .index import CachedEmbedder, VectorIndex, make_embedder
from .llm import GenerationParams, LLMBackend, make_llm
from .postprocess import fix_stream
from .prompting import ChatMessage, build_messages
from .retriever import RetrievalResult, Retriever

log = logging.getLogger(__name__)


@dataclass
class ChatOptions:
    use_rag: bool = True
    use_adapter: bool = True  # adapter v2 + RAG scored best; ignored when no adapter is loaded
    temperature: float | None = None
    max_new_tokens: int | None = None


class DataHubCopilot:
    def __init__(self, settings: Settings, catalog: Catalog, index: VectorIndex, llm: LLMBackend):
        self.settings = settings
        self.catalog = catalog
        self.index = index
        self.retriever = Retriever(catalog, index, settings)
        self.llm = llm

    @classmethod
    def from_settings(cls, settings: Settings, llm: LLMBackend | None = None) -> DataHubCopilot:
        log.info("Loading catalog from %s", settings.data_dir)
        catalog = Catalog.load(settings.data_dir)
        embedder = CachedEmbedder(
            make_embedder(settings.embedding_model, settings.embedding_device), settings.embedding_cache_dir
        )
        index = VectorIndex(settings.resolved_index_dir, embedder, catalog)
        index.ensure_built()
        return cls(settings, catalog, index, llm or make_llm(settings))

    def retrieve(self, query: str) -> RetrievalResult:
        return self.retriever.retrieve(query)

    def prepare(
        self, history: list[ChatMessage], options: ChatOptions | None = None
    ) -> tuple[RetrievalResult | None, list[dict[str, str]], GenerationParams]:
        """Retrieve context and build the chat messages + generation parameters."""
        options = options or ChatOptions()
        retrieval = self.retrieve(history[-1].content) if options.use_rag else None
        messages = build_messages(
            history, retrieval.context if retrieval else None, self.settings.history_turns
        )
        params = GenerationParams(
            max_new_tokens=options.max_new_tokens or self.settings.max_new_tokens,
            temperature=self.settings.temperature if options.temperature is None else options.temperature,
            top_p=self.settings.top_p,
            repetition_penalty=self.settings.repetition_penalty,
            use_adapter=options.use_adapter,
        )
        return retrieval, messages, params

    def chat(
        self,
        history: list[ChatMessage],
        options: ChatOptions | None = None,
        stop: threading.Event | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield events: ``sources`` (when RAG is on), then ``token`` chunks, then ``done``."""
        started = time.perf_counter()
        retrieval, messages, params = self.prepare(history, options)
        retrieval_ms = (time.perf_counter() - started) * 1000
        if retrieval is not None:
            yield {
                "type": "sources",
                "entities": retrieval.entities.summary(),
                "items": retrieval.sources(),
            }

        n_chunks = 0
        first_token_ms = None
        for chunk in fix_stream(self.llm.stream(messages, params, stop)):
            if first_token_ms is None:
                first_token_ms = (time.perf_counter() - started) * 1000
            n_chunks += 1
            yield {"type": "token", "text": chunk}

        yield {
            "type": "done",
            "stats": {
                "retrieval_ms": round(retrieval_ms),
                "first_token_ms": round(first_token_ms or 0),
                "total_ms": round((time.perf_counter() - started) * 1000),
                "chunks": n_chunks,
                "stopped": bool(stop and stop.is_set()),
            },
        }

    def complete(
        self, history: list[ChatMessage], options: ChatOptions | None = None
    ) -> tuple[str, RetrievalResult | None]:
        """Non-streaming helper used by the evaluation scripts."""
        retrieval, messages, params = self.prepare(history, options)
        return "".join(fix_stream(self.llm.stream(messages, params))), retrieval
