"""Text-generation backends."""

from __future__ import annotations

from .base import GenerationParams, LLMBackend


def make_llm(settings) -> LLMBackend:
    if settings.llm_backend == "hf":
        from .hf import HFBackend

        return HFBackend(settings.base_model, settings.adapter_path)
    from .mock import MockBackend

    return MockBackend()


__all__ = ["GenerationParams", "LLMBackend", "make_llm"]
