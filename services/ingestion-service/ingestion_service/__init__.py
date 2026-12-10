"""Ingestion service: extraction, cleaning, chunking, embedding and indexing."""

from ingestion_service.application.chunking import ChunkingConfig, TextChunk, chunk_text
from ingestion_service.application.pipeline import IngestionPipeline
from ingestion_service.application.service import IngestionService
from ingestion_service.infrastructure.extractors import (
    ExtractedDocument,
    ExtractedSection,
    NullOcrEngine,
    TesseractOcrEngine,
    extract_text,
)

__all__ = [
    "ChunkingConfig",
    "ExtractedDocument",
    "ExtractedSection",
    "IngestionPipeline",
    "IngestionService",
    "NullOcrEngine",
    "TesseractOcrEngine",
    "TextChunk",
    "chunk_text",
    "extract_text",
]
