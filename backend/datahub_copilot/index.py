"""Embeddings and the persistent Chroma vector index."""

from __future__ import annotations

import contextlib
import hashlib
import logging
import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .catalog import Catalog
from .documents import COLLECTIONS, Document, build_documents

log = logging.getLogger(__name__)

QUERY_TASK = (
    "Given a question or a script about the NeoXam DataHub business-rule language, "
    "retrieve the documentation (schema, functions, methods, services, syntax or example rules) needed to answer it"
)


class Embedder(Protocol):
    name: str

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    """Wraps a sentence-transformers model and applies the prompt format it was trained with."""

    def __init__(self, model_name: str, device: str | None = None, batch_size: int = 32):
        from sentence_transformers import SentenceTransformer

        self.name = model_name
        self.batch_size = batch_size
        self.model = SentenceTransformer(model_name, device=device)
        lowered = model_name.lower()
        if "instruct" in lowered:  # e5-*-instruct, gte-*-instruct...
            self._query_fmt, self._doc_fmt = f"Instruct: {QUERY_TASK}\nQuery: {{}}", "{}"
        elif "e5" in lowered:
            self._query_fmt, self._doc_fmt = "query: {}", "passage: {}"
        else:
            self._query_fmt, self._doc_fmt = "{}", "{}"

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self.model.encode(
            [self._doc_fmt.format(t) for t in texts],
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=len(texts) > 200,
        )
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.model.encode(self._query_fmt.format(text), normalize_embeddings=True).tolist()


class HashingEmbedder:
    """Tiny dependency-free embedder (bag of hashed word/char n-grams).

    Used by the test-suite and as an offline fallback - not meant for production quality.
    """

    def __init__(self, dim: int = 512):
        self.name = f"hashing-{dim}"
        self.dim = dim

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[A-Za-z0-9_]+", text.lower())
        grams = tokens + [t[i : i + 4] for t in tokens for i in range(max(1, len(t) - 3))]
        for g in grams:
            h = int(hashlib.md5(g.encode()).hexdigest(), 16)
            vec[h % self.dim] += 1.0 if (h >> 64) & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def make_embedder(model_name: str, device: str | None = None) -> Embedder:
    if model_name.startswith("hashing"):
        return HashingEmbedder()
    return SentenceTransformerEmbedder(model_name, device=device)


@dataclass(frozen=True)
class Hit:
    id: str
    score: float  # cosine similarity in [-1, 1]


class CachedEmbedder:
    """Disk cache of document embeddings (keyed by model + text) to make rebuilds cheap."""

    def __init__(self, embedder: Embedder, cache_dir: Path):
        self.inner = embedder
        self.name = embedder.name
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", embedder.name)
        self.path = cache_dir / f"{slug}.npz"
        self._store: dict[str, np.ndarray] = {}
        if self.path.exists():
            data = np.load(self.path)
            self._store = dict(zip(data["keys"].tolist(), data["vectors"], strict=True))

    @staticmethod
    def _key(text: str) -> str:
        return hashlib.sha1(text.encode("utf-8")).hexdigest()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        keys = [self._key(t) for t in texts]
        missing = [i for i, k in enumerate(keys) if k not in self._store]
        if missing:
            vectors = self.inner.embed_documents([texts[i] for i in missing])
            for i, v in zip(missing, vectors, strict=True):
                self._store[keys[i]] = np.asarray(v, dtype=np.float32)
        return [self._store[k].tolist() for k in keys]

    def embed_query(self, text: str) -> list[float]:
        return self.inner.embed_query(text)

    def save(self) -> None:
        if not self._store:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        keys = np.array(list(self._store))
        np.savez(self.path, keys=keys, vectors=np.stack(list(self._store.values())))


class VectorIndex:
    """One Chroma collection per document family (schema, functions, methods...) + exact search."""

    def __init__(self, path: Path | None, embedder: Embedder, catalog: Catalog):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self.embedder = embedder
        self.catalog = catalog
        self.documents: dict[str, Document] = build_documents(catalog)
        self._cache: dict[str, tuple[list[str], np.ndarray, np.ndarray]] = {}
        chroma_settings = ChromaSettings(anonymized_telemetry=False)
        if path is None:
            self.client = chromadb.EphemeralClient(settings=chroma_settings)
        else:
            path.mkdir(parents=True, exist_ok=True)
            self.client = chromadb.PersistentClient(path=str(path), settings=chroma_settings)

    # ---------------------------------------------------------------- build
    @property
    def signature(self) -> str:
        return f"{self.embedder.name}|{self.catalog.fingerprint}"

    def is_built(self) -> bool:
        try:
            for name in COLLECTIONS:
                col = self.client.get_collection(name)
                if (col.metadata or {}).get("signature") != self.signature:
                    return False
            return True
        except Exception:  # collection missing
            return False

    def build(self, batch_size: int = 256) -> dict[str, int]:
        by_collection: dict[str, list[Document]] = {name: [] for name in COLLECTIONS}
        for doc in self.documents.values():
            by_collection[doc.collection].append(doc)

        self._cache.clear()
        counts = {}
        for name, docs in by_collection.items():
            with contextlib.suppress(Exception):
                self.client.delete_collection(name)
            col = self.client.create_collection(
                name, metadata={"hnsw:space": "cosine", "signature": self.signature}
            )
            for start in range(0, len(docs), batch_size):
                batch = docs[start : start + batch_size]
                col.add(
                    ids=[d.id for d in batch],
                    embeddings=self.embedder.embed_documents([d.embed_text for d in batch]),
                    metadatas=[{"kind": d.kind} for d in batch],
                )
            counts[name] = len(docs)
            log.info("indexed %-9s %6d documents", name, len(docs))
        if isinstance(self.embedder, CachedEmbedder):
            self.embedder.save()
        return counts

    def ensure_built(self) -> None:
        if not self.is_built():
            log.warning("Vector index missing or outdated - building it (this can take a while)...")
            self.build()

    # ---------------------------------------------------------------- query
    def _matrix(self, collection: str) -> tuple[list[str], np.ndarray, np.ndarray]:
        """Load (and cache) the normalised embeddings of a collection.

        The knowledge base is small (< 20k vectors), so an exact in-memory cosine search is
        both faster and more reliable than Chroma's approximate HNSW reader; Chroma remains
        the persistent store.
        """
        cached = self._cache.get(collection)
        if cached is None:
            res = self.client.get_collection(collection).get(include=["embeddings", "metadatas"])
            ids = list(res["ids"])
            matrix = np.asarray(res["embeddings"], dtype=np.float32).reshape(len(ids), -1)
            norms = np.linalg.norm(matrix, axis=1, keepdims=True)
            matrix = matrix / np.where(norms == 0, 1.0, norms)
            kinds = np.asarray([(m or {}).get("kind", "") for m in res["metadatas"]])
            cached = self._cache[collection] = (ids, matrix, kinds)
        return cached

    def search(
        self, collection: str, query_embedding: list[float], k: int, kinds: Iterable[str] | None = None
    ) -> list[Hit]:
        if k <= 0:
            return []
        ids, matrix, doc_kinds = self._matrix(collection)
        if not ids:
            return []
        query = np.asarray(query_embedding, dtype=np.float32)
        query /= np.linalg.norm(query) or 1.0
        scores = matrix @ query
        if kinds:
            scores = np.where(np.isin(doc_kinds, list(kinds)), scores, -np.inf)
        k = min(k, len(ids))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        return [Hit(ids[i], float(scores[i])) for i in top if np.isfinite(scores[i])]

    def counts(self) -> dict[str, int]:
        out = {}
        for name in COLLECTIONS:
            try:
                out[name] = self.client.get_collection(name).count()
            except Exception:
                out[name] = 0
        return out
