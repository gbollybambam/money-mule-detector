import json

import numpy as np
import pandas as pd
import pytest

import mule_detector.ablation as ablation
from mule_detector.ablation import (
    ALERT_RATES,
    SEEDS,
    _classify_help,
    _recall_at_alert_rate,
    run_validation_ablation,
)
from mule_detector.features import FEATURE_COLUMNS


def _transactions(row_count: int) -> pd.DataFrame:
    transactions = pd.DataFrame(
        {
            "amount_paid": np.arange(row_count, dtype="float64") + 10.0,
            "payment_format": (["ach", "wire"] * ((row_count + 1) // 2))[:row_count],
        }
    )
    feature_values = {
        "sender_count_1h": [0.0] * row_count,
        "sender_count_24h": [float(index) for index in range(row_count)],
        "receiver_count_1h": [float(index) for index in range(row_count)],
        "receiver_count_24h": [float(row_count - index) for index in range(row_count)],
        "receiver_pass_through_ratio_2h": [float(index % 2) for index in range(row_count)],
        "sender_seconds_since_previous": [float(index * 10) for index in range(row_count)],
    }
    for column in FEATURE_COLUMNS:
        transactions[column] = feature_values[column]
    return transactions


def _run_ablation(tmp_path, checkpoint_path=None) -> dict:
    train = _transactions(8)
    validation = _transactions(4)
    validation.index = [21, 12, 45, 6]
    if checkpoint_path is None:
        checkpoint_path = tmp_path / "w2_t4_checkpoint.json"
    return run_validation_ablation(
        train,
        pd.Series([0, 0, 1, 0, 1, 0, 0, 0], index=train.index),
        validation,
        pd.Series([0, 1, 0, 1], index=validation.index),
        report_path=tmp_path / "w2_t4_ablation_report.md",
        checkpoint_path=checkpoint_path,
    )


def test_ablation_runs_three_seeds_per_model_with_required_metrics(tmp_path) -> None:
    result = _run_ablation(tmp_path)

    assert result["seeds"] == list(SEEDS)
    assert set(result["models"]) == {"two_column", "two_column_plus_features"}
    for model_result in result["models"].values():
        assert [row["seed"] for row in model_result["per_seed"]] == list(SEEDS)
        assert all(
            {
                "prevalence",
                "pr_auc",
                "pr_auc_lift",
                "recall_at_0_1_percent_alert_rate",
                "recall_at_0_1_percent_alert_rate_lift",
                "recall_at_0_5_percent_alert_rate",
                "recall_at_0_5_percent_alert_rate_lift",
            }.issubset(row)
            for row in model_result["per_seed"]
        )


def test_ablation_uses_same_validation_labels_for_each_model(tmp_path) -> None:
    result = _run_ablation(tmp_path)

    prevalences = [
        row["prevalence"]
        for model_result in result["models"].values()
        for row in model_result["per_seed"]
    ]

    assert prevalences == [0.5] * 6
    assert len(result["paired_pr_auc_gains"]) == 3


def test_ablation_reports_validation_permutation_importance_for_added_features(
    tmp_path,
) -> None:
    result = _run_ablation(tmp_path)

    assert set(result["feature_importance"]) == set(FEATURE_COLUMNS)
    assert all(
        {"mean", "minimum", "maximum", "standard_deviation", "per_seed"}.issubset(importance)
        for importance in result["feature_importance"].values()
    )
    assert all(
        len(importance["per_seed"]) == len(SEEDS)
        for importance in result["feature_importance"].values()
    )
    assert result["permutation_repeats"] == 5


def test_ablation_handles_constant_and_correlated_features(tmp_path) -> None:
    result = _run_ablation(tmp_path)

    constant_importance = result["feature_importance"]["sender_count_1h"]
    correlated_importance = result["feature_importance"]["sender_count_24h"]

    assert constant_importance["mean"] == 0.0
    assert np.isfinite(correlated_importance["mean"])
    assert correlated_importance["minimum"] <= correlated_importance["maximum"]


def test_ablation_classifies_help_and_writes_five_line_conclusion(tmp_path) -> None:
    report_path = tmp_path / "w2_t4_ablation_report.md"
    result = run_validation_ablation(
        _transactions(8),
        pd.Series([0, 0, 1, 0, 1, 0, 0, 0]),
        _transactions(4),
        pd.Series([0, 1, 0, 1]),
        report_path=report_path,
        checkpoint_path=tmp_path / "checkpoint.json",
    )

    report = report_path.read_text(encoding="utf-8")
    conclusion = report.split("## Conclusion\n", 1)[1].split("\nTest-split evaluation:", 1)[0]
    conclusion_lines = [line for line in conclusion.splitlines() if line.strip()]

    assert result["clear_help"] is False
    assert len(conclusion_lines) == 5
    assert "Test-split evaluation: NOT RUN" in report


def test_ablation_classifies_positive_pr_auc_gains_as_clear_help() -> None:
    baseline = [
        {
            "pr_auc": 0.2,
            "recall_at_0_1_percent_alert_rate": 0.1,
            "recall_at_0_5_percent_alert_rate": 0.2,
        }
        for _ in SEEDS
    ]
    augmented = [
        {
            "pr_auc": 0.3,
            "recall_at_0_1_percent_alert_rate": 0.1,
            "recall_at_0_5_percent_alert_rate": 0.2,
        }
        for _ in SEEDS
    ]
    paired_gains = [{"seed": seed, "pr_auc_gain": 0.1} for seed in SEEDS]

    _, _, clear_help = _classify_help(
        {
            "two_column": baseline,
            "two_column_plus_features": augmented,
        },
        paired_gains,
    )

    assert clear_help is True


def test_ablation_rejects_clear_help_when_mean_recall_declines() -> None:
    baseline = [
        {
            "pr_auc": 0.2,
            "recall_at_0_1_percent_alert_rate": 0.1,
            "recall_at_0_5_percent_alert_rate": 0.2,
        }
        for _ in SEEDS
    ]
    augmented = [
        {
            "pr_auc": 0.3,
            "recall_at_0_1_percent_alert_rate": 0.09,
            "recall_at_0_5_percent_alert_rate": 0.2,
        }
        for _ in SEEDS
    ]
    paired_gains = [{"seed": seed, "pr_auc_gain": 0.1} for seed in SEEDS]

    _, _, clear_help = _classify_help(
        {
            "two_column": baseline,
            "two_column_plus_features": augmented,
        },
        paired_gains,
    )

    assert clear_help is False


def test_recall_at_alert_rate_breaks_cutoff_ties_by_stable_row_order() -> None:
    recall = _recall_at_alert_rate(
        np.array([1, 0, 1, 0]),
        np.array([0.9, 0.8, 0.8, 0.1]),
        alert_rate=ALERT_RATES[1],
    )

    assert recall == 0.5


def test_recall_at_alert_rate_uses_ceiling_for_fractional_alert_budget() -> None:
    recall = _recall_at_alert_rate(
        np.array([0, 1, 1, 0]),
        np.array([0.9, 0.8, 0.7, 0.1]),
        alert_rate=0.3,
    )

    assert recall == 0.5


@pytest.mark.parametrize(
    "validation_labels",
    [
        [0, 0, 0, 0],
        [1, 1, 1, 1],
    ],
)
def test_ablation_rejects_single_class_validation_labels(
    tmp_path,
    validation_labels: list[int],
) -> None:
    validation = _transactions(4)

    with pytest.raises(ValueError, match="both classes"):
        run_validation_ablation(
            _transactions(8),
            pd.Series([0, 0, 1, 0, 1, 0, 0, 0]),
            validation,
            pd.Series(validation_labels),
            report_path=tmp_path / "w2_t4_ablation_report.md",
        )


def test_ablation_resumes_completed_models_without_refitting(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkpoint_path = tmp_path / "checkpoint.json"
    first_result = _run_ablation(tmp_path, checkpoint_path)
    report_path = tmp_path / "w2_t4_ablation_report.md"
    first_report = report_path.read_text(encoding="utf-8")

    def fail_if_model_is_created(random_state: int):
        raise AssertionError(f"completed model for seed {random_state} was refit")

    monkeypatch.setattr(ablation, "_make_model", fail_if_model_is_created)
    resumed_result = _run_ablation(tmp_path, checkpoint_path)
    resumed_report = report_path.read_text(encoding="utf-8")

    assert {key: value for key, value in resumed_result.items() if key != "execution"} == {
        key: value for key, value in first_result.items() if key != "execution"
    }
    assert _without_execution_section(resumed_report) == _without_execution_section(first_report)


def test_ablation_resumes_only_missing_feature_importance(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkpoint_path = tmp_path / "checkpoint.json"
    expected_result = _run_ablation(tmp_path, checkpoint_path)
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    checkpoint["feature_importance"]["sender_count_1h"].pop("42")
    checkpoint["complete"] = False
    checkpoint_path.write_text(json.dumps(checkpoint), encoding="utf-8")
    model_seeds = []
    original_make_model = ablation._make_model

    def record_model_creation(random_state: int):
        model_seeds.append(random_state)
        return original_make_model(random_state)

    monkeypatch.setattr(ablation, "_make_model", record_model_creation)
    resumed_result = _run_ablation(tmp_path, checkpoint_path)

    assert model_seeds == [42]
    assert {key: value for key, value in resumed_result.items() if key != "execution"} == {
        key: value for key, value in expected_result.items() if key != "execution"
    }


def test_ablation_rejects_checkpoint_for_different_inputs(tmp_path) -> None:
    checkpoint_path = tmp_path / "checkpoint.json"
    _run_ablation(tmp_path, checkpoint_path)
    train = _transactions(8)
    validation = _transactions(4)
    validation.loc[0, "amount_paid"] += 1.0

    with pytest.raises(ValueError, match="different inputs"):
        run_validation_ablation(
            train,
            pd.Series([0, 0, 1, 0, 1, 0, 0, 0]),
            validation,
            pd.Series([0, 1, 0, 1]),
            report_path=tmp_path / "report.md",
            checkpoint_path=checkpoint_path,
        )


def test_ablation_persists_checkpoint_after_each_completed_model_fit(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkpoint_path = tmp_path / "checkpoint.json"
    original_make_model = ablation._make_model
    model_creation_count = 0

    def fail_before_second_model(random_state: int):
        nonlocal model_creation_count
        model_creation_count += 1
        if model_creation_count == 2:
            raise RuntimeError("interrupted after first model checkpoint")
        return original_make_model(random_state)

    monkeypatch.setattr(ablation, "_make_model", fail_before_second_model)
    with pytest.raises(RuntimeError, match="interrupted"):
        _run_ablation(tmp_path, checkpoint_path)

    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    assert checkpoint["model_metrics"]["two_column"]["42"]["pr_auc"] >= 0.0
    assert checkpoint["complete"] is False


def test_ablation_keeps_checkpoint_valid_when_permutation_is_interrupted(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checkpoint_path = tmp_path / "checkpoint.json"
    original_importance = ablation._permutation_importance_for_feature
    importance_calls = 0

    def interrupt_after_one_feature(*args, **kwargs):
        nonlocal importance_calls
        importance_calls += 1
        if importance_calls == 2:
            raise RuntimeError("interrupted during permutation importance")
        return original_importance(*args, **kwargs)

    monkeypatch.setattr(
        ablation,
        "_permutation_importance_for_feature",
        interrupt_after_one_feature,
    )
    with pytest.raises(RuntimeError, match="interrupted"):
        _run_ablation(tmp_path, checkpoint_path)

    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    assert checkpoint["feature_importance"]["sender_count_1h"]["42"] == 0.0
    assert checkpoint["complete"] is False


def _without_execution_section(report: str) -> str:
    if "## Execution\n\n" not in report:
        return report
    before_execution, execution_and_rest = report.split("## Execution\n\n", 1)
    _, after_execution = execution_and_rest.split("\n## ", 1)
    return f"{before_execution}## {after_execution}"
