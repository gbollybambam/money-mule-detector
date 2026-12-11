from dataclasses import FrozenInstanceError

import pandas as pd
import pytest

from mule_detector.scorer import (
    ConstantZeroScorer,
    ScoredTransaction,
    ScorerMetadata,
    run_scorer,
)


@pytest.fixture
def transactions() -> pd.DataFrame:
    return pd.DataFrame({"amount": [30.0, 70.0]}, index=[12, 2])


def test_constant_zero_scorer_returns_one_score_per_row_for_batch(
    transactions: pd.DataFrame,
) -> None:
    results = run_scorer(ConstantZeroScorer(), transactions)

    assert len(results) == len(transactions)
    assert [result.row_index for result in results] == [0, 1]


def test_constant_zero_scorer_returns_scores_in_unit_interval(
    transactions: pd.DataFrame,
) -> None:
    results = run_scorer(ConstantZeroScorer(), transactions)

    assert [result.score for result in results] == [0.0, 0.0]
    assert all(0.0 <= result.score <= 1.0 for result in results)


def test_constant_zero_scorer_is_deterministic_for_same_input(
    transactions: pd.DataFrame,
) -> None:
    scorer = ConstantZeroScorer()

    assert run_scorer(scorer, transactions) == run_scorer(scorer, transactions)


def test_constant_zero_scorer_returns_no_scores_for_empty_input() -> None:
    results = run_scorer(ConstantZeroScorer(), pd.DataFrame())

    assert results == []


def test_constant_zero_scorer_returns_one_item_for_single_row() -> None:
    transactions = pd.DataFrame({"amount": [30.0]})

    results = run_scorer(ConstantZeroScorer(), transactions)

    assert len(results) == 1
    assert results[0].row_index == 0


def test_run_scorer_preserves_input_order_using_positional_indices(
    transactions: pd.DataFrame,
) -> None:
    class AmountScorer:
        metadata = ScorerMetadata(name="amount", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return [
                ScoredTransaction(row_index, amount / 100.0)
                for row_index, amount in enumerate(transactions["amount"])
            ]

    results = run_scorer(AmountScorer(), transactions)

    assert [(result.row_index, result.score) for result in results] == [
        (0, 0.3),
        (1, 0.7),
    ]


def test_constant_zero_scorer_exposes_frozen_metadata_with_name_and_version() -> None:
    metadata = ConstantZeroScorer().metadata

    assert metadata == ScorerMetadata(name="constant_zero", version="1.0.0")
    with pytest.raises(FrozenInstanceError):
        metadata.name = "changed"


def test_scored_transaction_has_required_fields_and_optional_context() -> None:
    result = ScoredTransaction(row_index=0, score=0.5)

    assert result.row_index == 0
    assert result.score == 0.5
    assert result.context is None
    with pytest.raises(FrozenInstanceError):
        result.score = 0.75


def test_run_scorer_rejects_missing_metadata(transactions: pd.DataFrame) -> None:
    class MissingMetadataScorer:
        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return []

    with pytest.raises(TypeError, match="metadata"):
        run_scorer(MissingMetadataScorer(), transactions)


@pytest.mark.parametrize(
    ("name", "version", "exception"),
    [
        (" ", "1.0.0", ValueError),
        ("valid", "\t", ValueError),
        (1, "1.0.0", TypeError),
        ("valid", None, TypeError),
    ],
)
def test_run_scorer_rejects_invalid_metadata_fields(
    transactions: pd.DataFrame,
    name: object,
    version: object,
    exception: type[Exception],
) -> None:
    class InvalidMetadataScorer:
        metadata = ScorerMetadata(name=name, version=version)

        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return [ScoredTransaction(index, 0.0) for index in range(len(transactions))]

    with pytest.raises(exception, match="metadata"):
        run_scorer(InvalidMetadataScorer(), transactions)


def test_run_scorer_rejects_non_callable_score(transactions: pd.DataFrame) -> None:
    class NonCallableScorer:
        metadata = ScorerMetadata(name="invalid", version="1.0.0")
        score = None

    with pytest.raises(TypeError, match="callable"):
        run_scorer(NonCallableScorer(), transactions)


def test_run_scorer_rejects_non_dataframe_input() -> None:
    with pytest.raises(TypeError, match="DataFrame"):
        run_scorer(ConstantZeroScorer(), [])


def test_run_scorer_rejects_non_list_output(transactions: pd.DataFrame) -> None:
    class TupleOutputScorer:
        metadata = ScorerMetadata(name="tuple", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> tuple[ScoredTransaction, ...]:
            return tuple(ScoredTransaction(index, 0.0) for index in range(len(transactions)))

    with pytest.raises(TypeError, match="list"):
        run_scorer(TupleOutputScorer(), transactions)


def test_run_scorer_rejects_wrong_output_length(transactions: pd.DataFrame) -> None:
    class ShortOutputScorer:
        metadata = ScorerMetadata(name="short", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return [ScoredTransaction(0, 0.0)]

    with pytest.raises(ValueError, match="row count"):
        run_scorer(ShortOutputScorer(), transactions)


def test_run_scorer_rejects_non_scored_transaction_output(
    transactions: pd.DataFrame,
) -> None:
    class InvalidItemScorer:
        metadata = ScorerMetadata(name="invalid_item", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> list[object]:
            return [object() for _ in range(len(transactions))]

    with pytest.raises(TypeError, match="ScoredTransaction"):
        run_scorer(InvalidItemScorer(), transactions)


def test_run_scorer_rejects_invalid_context_type(transactions: pd.DataFrame) -> None:
    class InvalidContextScorer:
        metadata = ScorerMetadata(name="invalid_context", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return [
                ScoredTransaction(index, 0.0, context="not a mapping")
                for index in range(len(transactions))
            ]

    with pytest.raises(TypeError, match="context"):
        run_scorer(InvalidContextScorer(), transactions)


def test_run_scorer_rejects_misaligned_row_indices(
    transactions: pd.DataFrame,
) -> None:
    class MisalignedScorer:
        metadata = ScorerMetadata(name="misaligned", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return [ScoredTransaction(1, 0.0), ScoredTransaction(0, 0.0)]

    with pytest.raises(ValueError, match="row_index"):
        run_scorer(MisalignedScorer(), transactions)


@pytest.mark.parametrize("score", [-0.1, 1.1])
def test_run_scorer_rejects_scores_outside_unit_interval(
    transactions: pd.DataFrame, score: float
) -> None:
    class OutOfRangeScorer:
        metadata = ScorerMetadata(name="out_of_range", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return [ScoredTransaction(index, score) for index in range(len(transactions))]

    with pytest.raises(ValueError, match="score"):
        run_scorer(OutOfRangeScorer(), transactions)


@pytest.mark.parametrize("score", [float("nan"), float("inf"), float("-inf")])
def test_run_scorer_rejects_non_finite_scores(transactions: pd.DataFrame, score: float) -> None:
    class NonFiniteScorer:
        metadata = ScorerMetadata(name="non_finite", version="1.0.0")

        def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
            return [ScoredTransaction(index, score) for index in range(len(transactions))]

    with pytest.raises(ValueError, match="finite"):
        run_scorer(NonFiniteScorer(), transactions)
