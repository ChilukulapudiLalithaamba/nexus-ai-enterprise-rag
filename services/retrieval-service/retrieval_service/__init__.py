"""Retrieval service: dense, sparse, hybrid (RRF), reranking, tenant filters."""

from retrieval_service.application.hybrid import HybridRetriever
from retrieval_service.application.interfaces import (
    Reranker,
    Retriever,
    SearchHit,
    SearchQuery,
    reciprocal_rank_fusion,
)
from retrieval_service.application.reranking import LexicalReranker, NoOpReranker
from retrieval_service.application.service import RetrievalService

__all__ = [
    "HybridRetriever",
    "LexicalReranker",
    "NoOpReranker",
    "Reranker",
    "RetrievalService",
    "Retriever",
    "SearchHit",
    "SearchQuery",
    "reciprocal_rank_fusion",
]
