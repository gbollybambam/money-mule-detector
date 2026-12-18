import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mule_detector.features import FEATURE_COLUMNS
from mule_detector.scorer import (
    ConstantZeroScorer,
    HistGradientBoostingScorer,
    ScoredTransaction,
    ScorerMetadata,
    run_scorer,
    train_hist_gradient_boosting_scorer,
)


@pytest.fixture
def transactions() -> pd.DataFrame:
    return pd.DataFrame({"amount": [30.0, 70.0]}, index=[12, 2])


def _model_transactions(
    payment_formats: list[str] | None = None,
    payment_currencies: list[str] | None = None,
) -> pd.DataFrame:
    if payment_formats is None:
        payment_formats = ["ach", "wire"] * 4
    row_count = len(payment_formats)
    if payment_currencies is None:
        payment_currencies = (["usd", "eur"] * ((row_count + 1) // 2))[:row_count]

    model_inputs = pd.DataFrame(
        {
            "amount_paid": np.arange(row_count, dtype="float64") + 10.0,
            "payment_format": payment_formats,
            "payment_currency": payment_currencies,
        }
    )
    for column_index, column in enumerate(FEATURE_COLUMNS):
        model_inputs[column] = np.arange(row_count, dtype="float64") + column_index
    return model_inputs


def _fit_model_scorer(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> HistGradientBoostingScorer:
    monkeypatch.setattr(
        "mule_detector.scorer.TUNING_LOG_PATH",
        tmp_path / "w2_t3_hgb_tuning.json",
    )
    train = _model_transactions()
    validation = _model_transactions(
        ["ach", "new_format", "wire", "ach"],
        ["usd", "new_currency", "eur", "usd"],
    )
    return train_hist_gradient_boosting_scorer(
        train,
        pd.Series([0, 0, 1, 0, 1, 0, 0, 0]),
        validation,
        pd.Series([0, 1, 0, 1]),
        random_state=42,
    )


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


def test_gradient_boosting_scorer_satisfies_scorer_contract(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    scorer = _fit_model_scorer(monkeypatch, tmp_path)
    scoring_inputs = _model_transactions(
        ["new_format", "ach"],
        ["new_currency", "usd"],
    )

    results = run_scorer(scorer, scoring_inputs)

    assert [result.row_index for result in results] == [0, 1]
    assert all(0.0 <= result.score <= 1.0 for result in results)


def test_gradient_boosting_scorer_is_deterministic_for_fixed_seed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    first_scorer = _fit_model_scorer(monkeypatch, tmp_path)
    first_scores = first_scorer.score(_model_transactions())
    second_scorer = _fit_model_scorer(monkeypatch, tmp_path)

    assert first_scores == second_scorer.score(_model_transactions())


def test_gradient_boosting_scorer_uses_train_for_fitting_and_validation_for_selection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from sklearn.ensemble import HistGradientBoostingClassifier

    fit_inputs = []
    selection_inputs = []
    original_fit = HistGradientBoostingClassifier.fit
    original_predict_proba = HistGradientBoostingClassifier.predict_proba

    def fit_spy(model, model_inputs, labels, *args, **kwargs):
        fit_inputs.append(model_inputs.copy())
        return original_fit(model, model_inputs, labels, *args, **kwargs)

    def predict_proba_spy(model, model_inputs, *args, **kwargs):
        selection_inputs.append(model_inputs.copy())
        return original_predict_proba(model, model_inputs, *args, **kwargs)

    monkeypatch.setattr(HistGradientBoostingClassifier, "fit", fit_spy)
    monkeypatch.setattr(
        HistGradientBoostingClassifier,
        "predict_proba",
        predict_proba_spy,
    )
    monkeypatch.setattr(
        "mule_detector.scorer.TUNING_LOG_PATH",
        tmp_path / "w2_t3_hgb_tuning.json",
    )
    train = _model_transactions()
    train_labels = pd.Series([0, 0, 1, 0, 1, 0, 0, 0])
    validation = _model_transactions(["ach", "wire", "ach", "wire"])
    validation_labels = pd.Series([0, 1, 0, 1])
    changed_validation = validation.copy()
    changed_validation["amount_paid"] += 1000.0
    test_rows = _model_transactions(["test_format"] * 4, ["test_currency"] * 4)
    test_rows["amount_paid"] += 1_000_000.0

    train_hist_gradient_boosting_scorer(
        train,
        train_labels,
        validation,
        validation_labels,
        random_state=42,
    )
    first_run_fit_inputs = fit_inputs.copy()
    first_run_selection_inputs = selection_inputs.copy()
    fit_inputs.clear()
    selection_inputs.clear()
    train_hist_gradient_boosting_scorer(
        train,
        train_labels,
        changed_validation,
        validation_labels,
        random_state=42,
    )

    assert len(first_run_fit_inputs) == len(fit_inputs) == 3
    for first_fit, second_fit in zip(first_run_fit_inputs, fit_inputs, strict=True):
        pd.testing.assert_frame_equal(first_fit, second_fit)
        assert len(first_fit) == len(train)
    for selection_input in first_run_selection_inputs:
        np.testing.assert_array_equal(
            selection_input["amount_paid"],
            validation["amount_paid"],
        )
    for selection_input in selection_inputs:
        np.testing.assert_array_equal(
            selection_input["amount_paid"],
            changed_validation["amount_paid"],
        )
        assert not selection_input["amount_paid"].equals(test_rows["amount_paid"])


def test_gradient_boosting_scorer_treats_unseen_categories_as_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    scorer = _fit_model_scorer(monkeypatch, tmp_path)
    scoring_inputs = _model_transactions(
        ["unseen_format", "ach"],
        ["unseen_currency", "usd"],
    )

    results = scorer.score(scoring_inputs)

    assert len(results) == len(scoring_inputs)
    assert all(np.isfinite(result.score) for result in results)


def test_gradient_boosting_scorer_scores_nan_features_with_finite_values(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    scorer = _fit_model_scorer(monkeypatch, tmp_path)
    scoring_inputs = _model_transactions()
    scoring_inputs.loc[0, "receiver_pass_through_ratio_2h"] = np.nan
    scoring_inputs.loc[1, "sender_seconds_since_previous"] = np.nan

    results = scorer.score(scoring_inputs)

    assert len(results) == len(scoring_inputs)
    assert all(np.isfinite(result.score) for result in results)


def test_gradient_boosting_tuning_respects_budget_and_logs_each_configuration(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    log_path = tmp_path / "w2_t3_hgb_tuning.json"
    monkeypatch.setattr("mule_detector.scorer.TUNING_LOG_PATH", log_path)

    _fit_model_scorer(monkeypatch, tmp_path)

    tuning_log = json.loads(log_path.read_text(encoding="utf-8"))
    assert len(tuning_log["configurations"]) == 3
    assert tuning_log["selection_metric"] == "average_precision"
    assert tuning_log["class_weight"] == "balanced"
    assert tuning_log["early_stopping"] is False
    assert tuning_log["random_state"] == 42
    assert all(
        np.isfinite(configuration["validation_average_precision"])
        for configuration in tuning_log["configurations"]
    )
