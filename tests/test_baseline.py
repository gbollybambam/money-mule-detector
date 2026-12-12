import json

import pandas as pd
import pytest

from mule_detector.baseline import evaluate_baselines, write_baseline_results


def _transactions(rows: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame(rows)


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


def test_evaluate_baselines_reports_metrics_for_train_and_validation(
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation

    results = evaluate_baselines(train, validation)

    assert set(results) == {"rules_baseline", "two_column_model"}
    for model_results in results.values():
        assert set(model_results) == {"train", "validation"}
        for metrics in model_results.values():
            assert set(metrics) == {
                "pr_auc",
                "recall_at_0_1_percent_alert_rate",
                "recall_at_0_5_percent_alert_rate",
            }
            assert 0.0 <= metrics["pr_auc"] <= 1.0
            assert 0.0 <= metrics["recall_at_0_1_percent_alert_rate"] <= 1.0
            assert 0.0 <= metrics["recall_at_0_5_percent_alert_rate"] <= 1.0


def test_evaluate_baselines_uses_train_history_for_validation_rules(
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation

    results = evaluate_baselines(train, validation)

    assert results["rules_baseline"]["validation"]["pr_auc"] == 1.0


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


def test_evaluate_baselines_rejects_non_chronological_splits(
    train_and_validation: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    train, validation = train_and_validation
    validation.loc[0, "timestamp"] = "2024-01-01 02:30"

    with pytest.raises(ValueError, match="strictly later"):
        evaluate_baselines(train, validation)


def test_write_baseline_results_creates_json_without_test_metrics(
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
    assert all(set(splits) == {"train", "validation"} for splits in artifact["models"].values())
