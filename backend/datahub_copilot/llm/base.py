from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


@dataclass
class GenerationParams:
    max_new_tokens: int = 1024
    temperature: float = 0.2
    top_p: float = 0.9
    repetition_penalty: float = 1.05
    use_adapter: bool = True


class LLMBackend(Protocol):
    name: str
    has_adapter: bool

    def stream(
        self,
        messages: list[dict[str, str]],
        params: GenerationParams,
        stop: threading.Event | None = None,
    ) -> Iterator[str]:
        """Yield text chunks; must stop early when ``stop`` is set."""
        ...
