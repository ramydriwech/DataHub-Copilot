"""Shared fixtures: the public sample catalog + a dependency-free embedder (no downloads)."""

from __future__ import annotations

import pytest

from datahub_copilot.catalog import Catalog
from datahub_copilot.config import SAMPLE_DATA_DIR, Settings
from datahub_copilot.index import HashingEmbedder, VectorIndex
from datahub_copilot.llm.mock import MockBackend
from datahub_copilot.pipeline import DataHubCopilot


@pytest.fixture(scope="session")
def settings(tmp_path_factory) -> Settings:
    return Settings(
        data_dir=SAMPLE_DATA_DIR,
        index_dir=tmp_path_factory.mktemp("index"),
        embedding_model="hashing",
        llm_backend="mock",
        min_similarity=0.0,
    )


@pytest.fixture(scope="session")
def catalog(settings) -> Catalog:
    return Catalog.load(settings.data_dir)


@pytest.fixture(scope="session")
def index(settings, catalog) -> VectorIndex:
    idx = VectorIndex(settings.resolved_index_dir, HashingEmbedder(), catalog)
    idx.build()
    return idx


@pytest.fixture(scope="session")
def engine(settings, catalog, index) -> DataHubCopilot:
    return DataHubCopilot(settings, catalog, index, MockBackend(delay=0))
