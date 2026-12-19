import numpy as np
import pandas as pd
import pytest

import mule_detector.w2_t5 as w2_t5
from mule_detector.ablation import SEEDS


def _splits() -> tuple[pd.DataFrame, pd.DataFrame]:
    train = pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=8, freq="h"),
            "amount_paid": np.arange(8, dtype="float64") + 10.0,
            "payment_format": ["ach", "wire"] * 4,
            "is_laundering": [0, 0, 1, 0, 1, 0, 0, 0],
        }
    )
    test = pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-02", periods=4, freq="h"),
            "amount_paid": np.arange(4, dtype="float64") + 100.0,
            "payment_format": ["ach", "new_format", "wire", "ach"],
            "is_laundering": [0, 0, 1, 1],
        }
    )
    return train, test


def test_test_evaluation_uses_frozen_two_column_model(tmp_path) -> None:
    train, test = _splits()

    result = w2_t5.run_test_evaluation(
        train,
        test,
        report_path=tmp_path / "w2_t5_test_report.md",
        attempt_path=tmp_path / "attempted",
        tuning_log_path=w2_t5.TUNING_LOG_PATH,
    )

    assert result["selected_configuration_index"] == 2
    assert result["seeds"] == list(SEEDS)
    assert result["input_columns"] == ["amount_paid", "payment_format"]
    assert set(result["metrics_by_seed"]) == {str(seed) for seed in SEEDS}
    assert result["model_settings"] == {
        "max_iter": 200,
        "learning_rate": 0.05,
        "max_leaf_nodes": 63,
        "min_samples_leaf": 100,
        "l2_regularization": 5.0,
        "categorical_features": "from_dtype",
        "class_weight": "balanced",
        "early_stopping": False,
    }


def test_test_evaluation_keeps_test_rows_out_of_model_fitting(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    train, test = _splits()
    fit_inputs = []
    prediction_inputs = []
    model_seeds = []

    class RecordingModel:
        def fit(self, inputs, labels):
            fit_inputs.append((inputs.copy(), np.asarray(labels).copy()))
            return self

        def predict_proba(self, inputs):
            prediction_inputs.append(inputs.copy())
            positive_scores = np.linspace(0.1, 0.9, num=len(inputs))
            return np.column_stack((1.0 - positive_scores, positive_scores))

    def make_model(seed: int) -> RecordingModel:
        model_seeds.append(seed)
        return RecordingModel()

    monkeypatch.setattr(w2_t5, "_make_model", make_model)
    w2_t5.run_test_evaluation(
        train,
        test,
        report_path=tmp_path / "w2_t5_test_report.md",
        attempt_path=tmp_path / "attempted",
        tuning_log_path=w2_t5.TUNING_LOG_PATH,
    )

    assert model_seeds == list(SEEDS)
    assert len(fit_inputs) == len(prediction_inputs) == len(SEEDS)
    for model_inputs, model_labels in fit_inputs:
        assert model_inputs.columns.tolist() == ["amount_paid", "payment_format"]
        assert model_inputs["amount_paid"].tolist() == train["amount_paid"].tolist()
        assert model_labels.tolist() == train["is_laundering"].tolist()
    for model_inputs in prediction_inputs:
        assert model_inputs.columns.tolist() == ["amount_paid", "payment_format"]
        assert model_inputs["amount_paid"].tolist() == test["amount_paid"].tolist()


def test_test_report_shows_each_seed_and_all_required_metrics(tmp_path) -> None:
    train, test = _splits()
    report_path = tmp_path / "w2_t5_test_report.md"

    result = w2_t5.run_test_evaluation(
        train,
        test,
        report_path=report_path,
        attempt_path=tmp_path / "attempted",
        tuning_log_path=w2_t5.TUNING_LOG_PATH,
    )

    report = report_path.read_text(encoding="utf-8")
    for seed in SEEDS:
        assert f"| {seed} |" in report
        assert str(seed) in result["metrics_by_seed"]
    expected_metrics = {
        "prevalence",
        "pr_auc",
        "pr_auc_lift",
        "recall_at_0_1_percent_alert_rate",
        "recall_at_0_1_percent_alert_rate_lift",
        "recall_at_0_5_percent_alert_rate",
        "recall_at_0_5_percent_alert_rate_lift",
    }
    for seed_metrics in result["metrics_by_seed"].values():
        assert set(seed_metrics) == expected_metrics
    for heading in (
        "Prevalence",
        "PR-AUC",
        "PR-AUC lift",
        "Recall @ 0.1%",
        "Recall @ 0.5%",
    ):
        assert heading in report
    assert "Tag created by this run: no." in report
    assert "GitHub Actions tag automation: none." in report


def test_test_report_compares_raw_metrics_with_locked_targets(tmp_path) -> None:
    train, test = _splits()
    report_path = tmp_path / "w2_t5_test_report.md"

    result = w2_t5.run_test_evaluation(
        train,
        test,
        report_path=report_path,
        attempt_path=tmp_path / "attempted",
        tuning_log_path=w2_t5.TUNING_LOG_PATH,
    )

    report = report_path.read_text(encoding="utf-8")
    for metric, target in w2_t5.LOCKED_TARGETS.items():
        assert f"{target:.3f}" in report
        assert metric in result["target_results_by_seed"]["42"]
        for seed in SEEDS:
            metrics = result["metrics_by_seed"][str(seed)]
            assert result["target_results_by_seed"][str(seed)][metric] == (
                metrics[metric] >= target
            )
    assert "Missed" in report or "Met" in report


def test_test_evaluation_rejects_labels_that_make_metrics_invalid(tmp_path) -> None:
    train, test = _splits()
    test["is_laundering"] = 0

    with pytest.raises(ValueError, match="both classes"):
        w2_t5.run_test_evaluation(
            train,
            test,
            report_path=tmp_path / "w2_t5_test_report.md",
            attempt_path=tmp_path / "attempted",
            tuning_log_path=w2_t5.TUNING_LOG_PATH,
        )

    assert not (tmp_path / "attempted").exists()


def test_test_evaluation_rejects_nonchronological_splits(tmp_path) -> None:
    train, test = _splits()
    test.loc[0, "timestamp"] = train["timestamp"].max()

    with pytest.raises(ValueError, match="strictly later"):
        w2_t5.run_test_evaluation(
            train,
            test,
            report_path=tmp_path / "w2_t5_test_report.md",
            attempt_path=tmp_path / "attempted",
            tuning_log_path=w2_t5.TUNING_LOG_PATH,
        )


def test_v020_tag_preflight_does_not_tag_before_evaluation_is_ready(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    train, test = _splits()
    attempt_path = tmp_path / "attempted"
    attempt_path.write_text("test evaluation already started\n", encoding="utf-8")
    report_path = tmp_path / "w2_t5_test_report.md"

    def fail_if_model_is_created(seed: int):
        raise AssertionError(f"model for seed {seed} should not be created")

    monkeypatch.setattr(w2_t5, "_make_model", fail_if_model_is_created)
    with pytest.raises(RuntimeError, match="already been attempted"):
        w2_t5.run_test_evaluation(
            train,
            test,
            report_path=report_path,
            attempt_path=attempt_path,
            tuning_log_path=w2_t5.TUNING_LOG_PATH,
        )

    assert not report_path.exists()
