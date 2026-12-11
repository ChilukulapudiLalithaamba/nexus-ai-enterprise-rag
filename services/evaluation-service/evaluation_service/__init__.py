"""Evaluation service: datasets, runs, retrieval and answer-quality metrics.

``EvaluationService`` is imported lazily so that reading the model layer (for
example from the retrieval quality service) never imports the service and its
retrieval dependency. This keeps the package import graph acyclic.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only
    from evaluation_service.application.service import EvaluationService

__all__ = ["EvaluationService"]


def __getattr__(name: str):
    if name == "EvaluationService":
        from evaluation_service.application.service import EvaluationService

        return EvaluationService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
