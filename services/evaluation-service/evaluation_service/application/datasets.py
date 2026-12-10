"""Evaluation dataset loading from ``benchmarks/datasets``.

Datasets are JSON files matching ``nexus_contracts.evaluation.EvalDataset``.
Names are validated so a request can never read outside the datasets folder.
"""

from __future__ import annotations

from pathlib import Path

from nexus_common.exceptions import NotFoundError, ValidationError
from nexus_contracts.evaluation import EvalDataset
from nexus_observability.logging import get_logger

logger = get_logger(__name__)

DEFAULT_DATASETS_DIR = Path(__file__).resolve().parents[4] / "benchmarks" / "datasets"
ALLOWED_NAME = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")


class DatasetLoader:
    def __init__(self, directory: str | Path | None = None) -> None:
        self.directory = Path(directory) if directory else DEFAULT_DATASETS_DIR

    def list_datasets(self) -> list[str]:
        if not self.directory.is_dir():
            return []
        return sorted(path.stem for path in self.directory.glob("*.json"))

    def _path(self, name: str) -> Path:
        if not name or set(name) - ALLOWED_NAME:
            raise ValidationError(
                "Invalid dataset name.", details={"allowed": "letters, digits, - and _"}
            )
        path = (self.directory / f"{name}.json").resolve()
        if not path.is_relative_to(self.directory.resolve()):
            raise ValidationError("Invalid dataset name.")
        if not path.is_file():
            raise NotFoundError(
                "Evaluation dataset not found.",
                details={"dataset": name, "available": self.list_datasets()},
            )
        return path

    def load(self, name: str) -> EvalDataset:
        import json

        path = self._path(name)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValidationError(
                "The dataset is not valid JSON.", details={"line": exc.lineno, "column": exc.colno}
            ) from exc
        dataset = EvalDataset.model_validate(payload)
        logger.info(
            "evaluation dataset loaded",
            extra={"dataset": dataset.name, "cases": len(dataset.cases)},
        )
        return dataset


__all__ = ["DEFAULT_DATASETS_DIR", "DatasetLoader"]
