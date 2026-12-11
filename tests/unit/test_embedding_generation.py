"""Embedding provider, normalization, batching and index configuration tests."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

import httpx
import pytest
from embedding_service.application.indexer import (
    DEFAULT_INDEX_PARAMETERS,
    EmbeddingIndexer,
)
from nexus_ai_core.config import (
    KNOWN_EMBEDDING_MODELS,
    EmbeddingConfig,
    model_dimensions,
    model_spec,
)
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.embeddings.batching import BatchConfig, EmbeddingBatcher
from nexus_ai_core.embeddings.hashing import HashingEmbeddingProvider, cosine_similarity
from nexus_ai_core.embeddings.normalization import content_checksum, normalize_text
from nexus_ai_core.embeddings.ollama import OllamaEmbeddingProvider
from nexus_ai_core.embeddings.validation import validate_text, validate_vector
from nexus_ai_core.exceptions import (
    EmbeddingDimensionError,
    InvalidEmbeddingError,
    ModelNotFoundError,
    ProviderUnavailableError,
)
from nexus_ai_core.registry import build_embedding_provider


class RecordingProvider(EmbeddingProvider):
    """Deterministic fake that records batches and can fail on purpose."""

    name = "recording"
    version = "test-1"
    dimensions = 4

    def __init__(
        self,
        *,
        fail_times: int = 0,
        vector: list[float] | None = None,
        dimensions: int = 4,
    ) -> None:
        super().__init__(model="recording", dimensions=dimensions)
        self.fail_times = fail_times
        self.vector = vector or [0.1, 0.2, 0.3, 0.4]
        self.calls: list[list[str]] = []

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ProviderUnavailableError("provider is down")
        return [list(self.vector) for _ in texts]

    async def embed_query(self, text: str) -> list[float]:
        return list(self.vector)


# --------------------------------------------------------------- normalization
def test_normalization_collapses_whitespace_and_unicode() -> None:
    assert normalize_text("  Hello\n\n\tworld  ") == "Hello world"
    assert normalize_text("ＡＢＣ") == "ABC"
    assert normalize_text("a\x00b") == "a b"


def test_checksum_is_stable_across_equivalent_text() -> None:
    assert content_checksum("Hello   world") == content_checksum("Hello\nworld")
    assert content_checksum("Hello world") != content_checksum("Hello there")


def test_blank_text_is_rejected() -> None:
    with pytest.raises(InvalidEmbeddingError) as error:
        validate_text("   \n\t ")
    assert error.value.code == "ai_invalid_embedding"


# ----------------------------------------------------------------- validation
def test_vector_length_is_checked() -> None:
    with pytest.raises(EmbeddingDimensionError) as error:
        validate_vector([0.1, 0.2], dimensions=4)
    assert error.value.details["actual"] == 2


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_vector_rejects_non_finite_values(bad: float) -> None:
    with pytest.raises(InvalidEmbeddingError):
        validate_vector([0.1, bad, 0.3, 0.4], dimensions=4)


def test_vector_rejects_non_numeric_and_empty() -> None:
    with pytest.raises(InvalidEmbeddingError):
        validate_vector(cast(Any, ["a", 0.2, 0.3, 0.4]), dimensions=4)
    with pytest.raises(InvalidEmbeddingError):
        validate_vector([], dimensions=0)


# -------------------------------------------------------------------- batching
async def test_batcher_splits_into_configured_batches() -> None:
    provider = RecordingProvider()
    batcher = EmbeddingBatcher(provider, config=BatchConfig(batch_size=2, max_attempts=1))
    assert batcher.provider.name == "recording"

    embedded = await batcher.embed(["one", "two", "three", "four", "five"])
    assert [len(call) for call in provider.calls] == [2, 2, 1]
    assert len(embedded.vectors) == 5
    assert embedded.batch_count == 3
    assert embedded.dimension == 4


async def test_batcher_retries_transient_failures() -> None:
    provider = RecordingProvider(fail_times=2)
    delays: list[float] = []

    async def no_sleep(seconds: float) -> None:
        delays.append(seconds)

    batcher = EmbeddingBatcher(
        provider, config=BatchConfig(batch_size=4, max_attempts=3), sleep=no_sleep
    )

    result = await batcher.embed(["retry me"])
    assert len(result.vectors) == 1
    assert result.retries == 2
    assert delays == [0.25, 0.5]


async def test_batcher_stops_after_max_attempts() -> None:
    provider = RecordingProvider(fail_times=5)
    batcher = EmbeddingBatcher(
        provider,
        config=BatchConfig(batch_size=4, max_attempts=2, backoff_seconds=0),
    )

    with pytest.raises(ProviderUnavailableError):
        await batcher.embed(["still down"])
    assert len(provider.calls) == 2


async def test_batcher_rejects_a_wrong_dimension_from_the_provider() -> None:
    provider = RecordingProvider(vector=[0.1, 0.2, 0.3])
    batcher = EmbeddingBatcher(provider, config=BatchConfig(batch_size=4, max_attempts=1))

    with pytest.raises(EmbeddingDimensionError):
        await batcher.embed(["short vector"])


async def test_batcher_rejects_blank_input() -> None:
    batcher = EmbeddingBatcher(RecordingProvider())

    with pytest.raises(InvalidEmbeddingError):
        await batcher.embed(["   "])


def test_batch_config_validates_its_values() -> None:
    with pytest.raises(ValueError):
        BatchConfig(batch_size=0)
    with pytest.raises(ValueError):
        BatchConfig(max_attempts=0)
    with pytest.raises(ValueError):
        BatchConfig(backoff_seconds=-1)


# -------------------------------------------------------------------- providers
def test_hashing_provider_is_deterministic_and_normalised() -> None:
    provider = HashingEmbeddingProvider(dimensions=64)
    first = provider.embed("Retention policy is 365 days")
    second = provider.embed("Retention policy is 365 days")
    assert first == second
    assert len(first) == 64
    assert cosine_similarity(first, second) == pytest.approx(1.0)
    assert cosine_similarity(first, provider.embed("Backups run every six hours")) < 0.9


async def test_registry_builds_the_configured_provider() -> None:
    provider = build_embedding_provider(EmbeddingConfig())
    assert provider.name == "hashing"
    assert provider.dimensions == 384
    assert provider.describe()["model_version"] == provider.version
    assert await provider.list_models() == [provider.model]


def test_known_model_dimensions_are_validated() -> None:
    assert model_dimensions("sentence-transformers/all-MiniLM-L6-v2", 0) == 384
    assert model_dimensions("unknown-model", 512) == 512
    assert model_spec("nomic-embed-text").dimensions == 768
    assert KNOWN_EMBEDDING_MODELS["BAAI/bge-small-en-v1.5"].provider == "sentence_transformers"
    with pytest.raises(ValueError):
        EmbeddingConfig(
            provider="sentence_transformers",
            model="sentence-transformers/all-MiniLM-L6-v2",
            dimensions=768,
        )


class _FakeResponse:
    status_code = 200

    def json(self) -> dict[str, Any]:
        return {"models": [{"name": "nomic-embed-text:latest"}]}


class _FakeClient:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False

    async def get(self, url: str) -> _FakeResponse:
        return _FakeResponse()


async def test_ollama_model_availability(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "nexus_ai_core.embeddings.ollama.httpx.AsyncClient", _FakeClient
    )
    provider = OllamaEmbeddingProvider(model="nomic-embed-text", dimensions=768)
    assert await provider.list_models() == ["nomic-embed-text:latest"]
    await provider.ensure_model()

    missing = OllamaEmbeddingProvider(model="missing-embed", dimensions=768)
    with pytest.raises(ModelNotFoundError):
        await missing.ensure_model()


async def test_ollama_health_reports_false_when_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Down(_FakeClient):
        async def get(self, url: str) -> _FakeResponse:
            raise httpx.HTTPError("down")

    monkeypatch.setattr("nexus_ai_core.embeddings.ollama.httpx.AsyncClient", _Down)
    provider = OllamaEmbeddingProvider(dimensions=768)
    assert await provider.health() is False


# ------------------------------------------------------------ index settings
def test_index_type_defaults_and_parameter_documentation() -> None:
    assert DEFAULT_INDEX_PARAMETERS["hnsw"]["distance"] == "cosine"
    assert DEFAULT_INDEX_PARAMETERS["hnsw"]["m"] == 16
    assert DEFAULT_INDEX_PARAMETERS["ivfflat"]["lists"] == 100
    assert set(DEFAULT_INDEX_PARAMETERS) == {"hnsw", "ivfflat", "flat"}


def test_indexer_rejects_unknown_index_type() -> None:
    fake_database = cast(Any, object())
    provider = RecordingProvider(dimensions=384, vector=[0.1] * 384)
    with pytest.raises(ValueError):
        EmbeddingIndexer(fake_database, provider, index_type="bogus")


def test_indexer_rejects_a_dimension_mismatch() -> None:
    fake_database = cast(Any, object())
    provider = RecordingProvider(dimensions=768)
    with pytest.raises(EmbeddingDimensionError):
        EmbeddingIndexer(fake_database, provider)


def test_indexer_records_the_configured_parameters() -> None:
    fake_database = cast(Any, object())
    indexer = EmbeddingIndexer(
        fake_database,
        HashingEmbeddingProvider(dimensions=384),
        index_type="ivfflat",
        index_parameters={"lists": 64},
    )
    assert indexer.index_parameters == {"lists": 64, "distance": "cosine"}
