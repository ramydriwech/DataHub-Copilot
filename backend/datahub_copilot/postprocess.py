"""Clean-up of generated text.

The fine-tuning set stored scripts as JSON-escaped strings, so the LoRA adapter learned to
answer with *literal* ``\\n`` / ``\\"`` sequences on a single line instead of real newlines
and quotes. :class:`EscapeFixer` detects that at the start of a streamed answer and removes
one level of escaping on the fly (``\\\\n`` stays a literal ``\\n``, as in DSL string literals).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

_ESCAPE = re.compile(r"\\([\\ntr\"'])")
_REPLACEMENT = {"\\": "\\", "n": "\n", "t": "\t", "r": "", '"': '"', "'": "'"}
_PROBE_CHARS = 200


def looks_escaped(text: str) -> bool:
    """True when the text has literal ``\\n`` sequences but no real line break."""
    return "\n" not in text and "\\n" in text


def unescape(text: str) -> str:
    """Remove one level of backslash escaping."""
    return _ESCAPE.sub(lambda m: _REPLACEMENT[m.group(1)], text)


class EscapeFixer:
    """Streaming version of :func:`unescape`, enabled only for escaped-looking answers."""

    def __init__(self, probe_chars: int = _PROBE_CHARS):
        self.probe_chars = probe_chars
        self.mode: str | None = None  # None (deciding), "raw" or "escaped"
        self._buffer = ""
        self._pending = ""  # trailing backslash waiting for the next chunk

    def feed(self, chunk: str) -> str:
        if self.mode is None:
            self._buffer += chunk
            if "\n" in self._buffer:
                self.mode = "raw"
            elif "\\n" in self._buffer:
                self.mode = "escaped"
            elif len(self._buffer) >= self.probe_chars:
                self.mode = "raw"
            else:
                return ""
            chunk, self._buffer = self._buffer, ""
        return self._convert(chunk)

    def flush(self) -> str:
        if self.mode is None:
            text, self._buffer = self._buffer, ""
            return unescape(text) if looks_escaped(text) else text
        text, self._pending = self._pending, ""
        return text

    def _convert(self, text: str) -> str:
        if self.mode == "raw":
            return text
        text = self._pending + text
        self._pending = ""
        trailing = len(text) - len(text.rstrip("\\"))
        if trailing % 2 == 1:  # an escape sequence is split across chunks
            text, self._pending = text[:-1], "\\"
        return unescape(text)


def fix_stream(chunks: Iterable[str]) -> Iterator[str]:
    fixer = EscapeFixer()
    for chunk in chunks:
        out = fixer.feed(chunk)
        if out:
            yield out
    tail = fixer.flush()
    if tail:
        yield tail
