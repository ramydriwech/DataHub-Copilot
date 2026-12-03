"""Runtime configuration, read from environment variables prefixed with ``DHC_``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
PRIVATE_DATA_DIR = REPO_ROOT / "private" / "data"
SAMPLE_DATA_DIR = REPO_ROOT / "data" / "sample"


def _default_data_dir() -> Path:
    """Use the confidential knowledge base when present, otherwise the public sample."""
    return PRIVATE_DATA_DIR if (PRIVATE_DATA_DIR / "functions.json").exists() else SAMPLE_DATA_DIR


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DHC_", env_file=".env", extra="ignore")

    # --- Knowledge base -------------------------------------------------
    data_dir: Path = _default_data_dir()
    index_dir: Path | None = None  # defaults to <repo>/.cache/index/<data-dir-name>
    embedding_model: str = "intfloat/multilingual-e5-large-instruct"
    embedding_device: str | None = None  # "cuda", "cpu" or None (auto)
    embedding_cache_dir: Path = REPO_ROOT / ".cache" / "embeddings"

    # --- Retrieval --------------------------------------------------------
    context_char_budget: int = 9000
    top_k_schema: int = 8
    top_k_functions: int = 6
    top_k_methods: int = 4
    top_k_services: int = 3
    top_k_language: int = 3
    top_k_rules: int = 3
    min_similarity: float = 0.72

    # --- Generation -------------------------------------------------------
    llm_backend: Literal["mock", "hf"] = "mock"
    base_model: str = "Qwen/Qwen2.5-Coder-7B-Instruct"  # quantized to 4-bit NF4 on load
    adapter_path: str | None = None
    max_new_tokens: int = 1024
    temperature: float = 0.2
    top_p: float = 0.9
    repetition_penalty: float = 1.05
    history_turns: int = 6

    # --- API ----------------------------------------------------------------
    cors_origins: list[str] = ["*"]
    frontend_dir: Path = REPO_ROOT / "frontend" / "dist"

    @property
    def resolved_index_dir(self) -> Path:
        if self.index_dir is not None:
            return self.index_dir
        return REPO_ROOT / ".cache" / "index" / self.data_dir.name

    @property
    def data_source(self) -> str:
        return "private" if self.data_dir.resolve() == PRIVATE_DATA_DIR.resolve() else "sample"


@lru_cache
def get_settings() -> Settings:
    return Settings()
