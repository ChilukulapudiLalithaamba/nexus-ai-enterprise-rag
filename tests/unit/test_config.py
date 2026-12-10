"""Configuration validation tests."""

from __future__ import annotations

import pytest
from app.core.config import DEV_SECRET, Settings
from pydantic import ValidationError


def test_defaults_are_local_and_free() -> None:
    settings = Settings()
    assert settings.llm_provider == "extractive"
    assert settings.embedding_provider == "hashing"
    assert settings.database_url.startswith("sqlite")
    assert settings.embedding_dimensions == 384


def test_production_rejects_the_development_secret() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(environment="production", secret_key=DEV_SECRET)
    assert "SECRET_KEY" in str(error.value)


def test_secret_must_be_long_enough() -> None:
    with pytest.raises(ValidationError):
        Settings(secret_key="short")


def test_embedding_dimension_must_match_the_vector_column() -> None:
    with pytest.raises(ValidationError) as error:
        Settings(embedding_dimensions=768)
    assert "384" in str(error.value)


def test_chunk_overlap_must_be_smaller_than_chunk_size() -> None:
    with pytest.raises(ValidationError):
        Settings(chunk_size=500, chunk_overlap=500)


def test_invalid_log_level_and_cors_origin_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(log_level="LOUD")
    with pytest.raises(ValidationError):
        Settings(cors_origins="localhost:3000")


def test_openai_compatible_requires_base_url() -> None:
    with pytest.raises(ValidationError):
        Settings(llm_provider="openai_compatible", llm_base_url=None)


def test_safe_dict_never_contains_secrets() -> None:
    settings = Settings(secret_key="a" * 40, llm_api_key="super-secret-value")
    snapshot = settings.safe_dict()
    assert "a" * 40 not in str(snapshot)
    assert "super-secret-value" not in str(snapshot)


def test_cors_and_extension_helpers() -> None:
    settings = Settings(cors_origins="http://a.test, http://b.test", allowed_extensions=".pdf,.txt")
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]
    assert settings.allowed_extension_list == (".pdf", ".txt")
