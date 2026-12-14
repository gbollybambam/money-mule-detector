import json
import math

import pandas as pd
import pytest

from mule_detector.baseline import evaluate_baselines, write_baseline_results
from mule_detector.metrics import pr_auc, recall_at_alert_rate
from mule_detector.rules import RulesScorer, fit_thresholds


def _transactions(rows: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def _rules_transactions(transactions: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": transactions["timestamp"],
            "sender_account": list(
                zip(transactions["from_bank"], transactions["from_account"], strict=True)
            ),
            "receiver_account": list(
                zip(transactions["to_bank"], transactions["to_account"], strict=True)
            ),
        }
    )


@pytest.fixture
def train_and_validation() -> tuple[pd.DataFrame, pd.DataFrame]:
    train = _transactions(
        [
            {
                "timestamp": "2024-01-01 00:00",
                "from_bank": "1",
                "from_account": "A",
                "to_bank": "2",
                "to_account": "X",
                "amount_paid": 10.0,
                "payment_format": "wire",
                "is_laundering": False,
            },
            {
                "timestamp": "2024-01-01 01:00",
                "from_bank": "1",
                "from_account": "A",
                "to_bank": "2",
                "to_account": "X",
                "amount_paid": 20.0,
                "payment_format": "wire",
                "is_laundering": True,
            },
            {
                "timestamp": "2024-01-01 02:00",
                "from_bank": "3",
                "from_account": "B",
                "to_bank": "4",
                "to_account": "Y",
                "amount_paid": 30.0,
                "payment_format": "card",
                "is_laundering": False,
            },
            {
                "timestamp": "2024-01-01 03:00",
                "from_bank": "3",
                "from_account": "C",
                "to_bank": "4",
                "to_account": "Z",
                "amount_paid": 40.0,
                "payment_format": "card",
                "is_laundering": True,
            },
        ]
    )
    validation = _transactions(
        [
            {
                "timestamp": "2024-01-01 04:00",
                "from_bank": "1",
                "from_account": "A",
                "to_bank": "2",
                "to_account": "X",
                "amount_paid": 15.0,
                "payment_format": "wire",
                "is_laundering": True,
            },
            {
                "timestamp": "2024-01-01 05:00",
                "from_bank": "5",
                "from_account": "D",
                "to_bank": "6",
                "to_account": "W",
                "amount_paid": 50.0,
                "payment_format": "card",
                "is_laundering": False,
            },
        ]
    )
    return train, validation


def test_evaluate_baselines_reports_prevalence_and_lifts_for_each_model_split(
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation

    results = evaluate_baselines(train, validation)

    assert set(results) == {"rules_baseline", "two_column_model"}
    for model_results in results.values():
        assert set(model_results) == {"train", "validation"}
        for split_name, metrics in model_results.items():
            assert set(metrics) == {
                "prevalence",
                "pr_auc",
                "pr_auc_lift",
                "recall_at_0_1_percent_alert_rate",
                "recall_at_0_1_percent_alert_rate_lift",
                "recall_at_0_5_percent_alert_rate",
                "recall_at_0_5_percent_alert_rate_lift",
            }
            split = train if split_name == "train" else validation
            expected_prevalence = float(split["is_laundering"].mean())
            assert metrics["prevalence"] == expected_prevalence
            assert metrics["pr_auc_lift"] == pytest.approx(metrics["pr_auc"] / expected_prevalence)
            assert metrics["recall_at_0_1_percent_alert_rate_lift"] == pytest.approx(
                metrics["recall_at_0_1_percent_alert_rate"] / 0.001
            )
            assert metrics["recall_at_0_5_percent_alert_rate_lift"] == pytest.approx(
                metrics["recall_at_0_5_percent_alert_rate"] / 0.005
            )
            assert 0.0 <= metrics["pr_auc"] <= 1.0


def test_evaluate_baselines_scores_continuous_rules_on_validation(
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation

    results = evaluate_baselines(train, validation)

    train_rules = _rules_transactions(train)
    validation_rules = _rules_transactions(validation)
    thresholds = fit_thresholds(train_rules)
    scorer = RulesScorer(*thresholds)
    combined_scores = [
        result.score
        for result in scorer.score(pd.concat([train_rules, validation_rules], ignore_index=True))
    ]
    validation_scores = combined_scores[len(train_rules) :]
    labels = validation["is_laundering"].astype(int).tolist()
    expected_pr_auc = pr_auc(labels, validation_scores)
    expected_recall_0_1 = recall_at_alert_rate(labels, validation_scores, 0.001)
    expected_recall_0_5 = recall_at_alert_rate(labels, validation_scores, 0.005)
    validation_metrics = results["rules_baseline"]["validation"]

    assert validation_metrics["pr_auc"] == expected_pr_auc
    assert validation_metrics["recall_at_0_1_percent_alert_rate"] == expected_recall_0_1
    assert validation_metrics["recall_at_0_5_percent_alert_rate"] == expected_recall_0_5


def test_evaluate_baselines_fits_only_on_train(
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation
    changed_validation = validation.copy()
    changed_validation["amount_paid"] = [900.0, 1000.0]
    changed_validation["is_laundering"] = [False, True]

    original = evaluate_baselines(train, validation)
    changed = evaluate_baselines(train, changed_validation)

    assert original["rules_baseline"]["train"] == changed["rules_baseline"]["train"]
    assert original["two_column_model"]["train"] == changed["two_column_model"]["train"]


def test_evaluate_baselines_handles_zero_positive_splits(
    tmp_path,
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation
    validation["is_laundering"] = False

    results = evaluate_baselines(train, validation)
    artifact_path = write_baseline_results(results, tmp_path / "baseline.json")
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))

    for model_splits in results.values():
        assert model_splits["validation"]["prevalence"] == 0.0
        assert math.isnan(model_splits["validation"]["pr_auc"])
        assert math.isnan(model_splits["validation"]["pr_auc_lift"])
    for metrics in artifact["models"].values():
        assert metrics["validation"]["prevalence"] == 0.0
        assert metrics["validation"]["pr_auc"] is None
        assert metrics["validation"]["pr_auc_lift"] is None
        assert metrics["validation"]["recall_at_0_1_percent_alert_rate"] is None
        assert metrics["validation"]["recall_at_0_1_percent_alert_rate_lift"] is None
        assert metrics["validation"]["recall_at_0_5_percent_alert_rate"] is None
        assert metrics["validation"]["recall_at_0_5_percent_alert_rate_lift"] is None


def test_evaluate_baselines_rejects_non_chronological_splits(
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation
    validation.loc[0, "timestamp"] = "2024-01-01 02:30"

    with pytest.raises(ValueError, match="strictly later"):
        evaluate_baselines(train, validation)


def test_write_baseline_results_persists_split_metrics(
    tmp_path,
    monkeypatch,
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    monkeypatch.chdir(tmp_path)
    results = evaluate_baselines(*train_and_validation)

    artifact_path = write_baseline_results(results)

    assert artifact_path == tmp_path / "results" / "baseline_t5.json"
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    assert artifact["models"] == results
    assert set(artifact["models"]) == {"rules_baseline", "two_column_model"}
    for splits in artifact["models"].values():
        assert set(splits) == {"train", "validation"}
        for metrics in splits.values():
            assert "prevalence" in metrics
            assert "pr_auc_lift" in metrics
            assert "recall_at_0_1_percent_alert_rate_lift" in metrics
            assert "recall_at_0_5_percent_alert_rate_lift" in metrics
