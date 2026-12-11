import math
from collections.abc import Mapping
from dataclasses import dataclass
from numbers import Real
from typing import Any, Protocol

import pandas as pd


@dataclass(frozen=True)
class ScorerMetadata:
    name: str
    version: str


@dataclass(frozen=True)
class ScoredTransaction:
    row_index: int
    score: float
    context: Mapping[str, Any] | None = None


class Scorer(Protocol):
    metadata: ScorerMetadata

    def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]: ...


class ConstantZeroScorer:
    metadata = ScorerMetadata(name="constant_zero", version="1.0.0")

    def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
        """Return a zero score for each transaction row."""
        return [
            ScoredTransaction(row_index=row_index, score=0.0)
            for row_index in range(len(transactions))
        ]


def run_scorer(scorer: Scorer, transactions: pd.DataFrame) -> list[ScoredTransaction]:
    """Run a scorer and validate its metadata and returned scores."""
    if not isinstance(transactions, pd.DataFrame):
        raise TypeError("transactions must be a pandas DataFrame")

    metadata = getattr(scorer, "metadata", None)
    if not isinstance(metadata, ScorerMetadata):
        raise TypeError("scorer.metadata must be ScorerMetadata")
    for field_name in ("name", "version"):
        field_value = getattr(metadata, field_name)
        if not isinstance(field_value, str):
            raise TypeError(f"scorer.metadata.{field_name} must be a string")
        if not field_value.strip():
            raise ValueError(f"scorer.metadata.{field_name} must not be blank")

    score_method = getattr(scorer, "score", None)
    if not callable(score_method):
        raise TypeError("scorer.score must be callable")

    results = score_method(transactions)
    if not isinstance(results, list):
        raise TypeError("scorer.score must return a list of ScoredTransaction")
    if len(results) != len(transactions):
        raise ValueError("scorer.score result row count must match input")

    for row_index, result in enumerate(results):
        if not isinstance(result, ScoredTransaction):
            raise TypeError("scorer.score items must be ScoredTransaction")
        if not isinstance(result.row_index, int) or isinstance(result.row_index, bool):
            raise TypeError("ScoredTransaction.row_index must be an integer")
        if result.row_index != row_index:
            raise ValueError("ScoredTransaction.row_index must match its input row position")
        if result.context is not None and not isinstance(result.context, Mapping):
            raise TypeError("ScoredTransaction.context must be a mapping or None")
        if isinstance(result.score, bool) or not isinstance(result.score, Real):
            raise TypeError("ScoredTransaction.score must be a real number")
        if not math.isfinite(result.score):
            raise ValueError("ScoredTransaction.score must be finite")
        if not 0.0 <= result.score <= 1.0:
            raise ValueError("ScoredTransaction.score must be between 0.0 and 1.0")

    return results
