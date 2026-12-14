import json
import math
from pathlib import Path
from typing import Any

import pandas as pd
from pandas.api.types import CategoricalDtype
from sklearn.ensemble import HistGradientBoostingClassifier

from mule_detector.metrics import pr_auc, recall_at_alert_rate
from mule_detector.rules import RulesScorer, fit_thresholds

ALERT_RATE_0_1_PERCENT = 0.001
ALERT_RATE_0_5_PERCENT = 0.005
BASELINE_RESULTS_PATH = Path("results/baseline_t5.json")
REQUIRED_COLUMNS = (
    "timestamp",
    "from_bank",
    "from_account",
    "to_bank",
    "to_account",
    "amount_paid",
    "payment_format",
    "is_laundering",
)

MetricSummary = dict[str, float]
BaselineResults = dict[str, dict[str, MetricSummary]]


def _validate_splits(
    train: pd.DataFrame, validation: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not isinstance(train, pd.DataFrame) or not isinstance(validation, pd.DataFrame):
        raise TypeError("train and validation must be pandas DataFrames")
    prepared_splits = []
    for split_name, split in (("train", train), ("validation", validation)):
        missing_columns = [column for column in REQUIRED_COLUMNS if column not in split.columns]
        if missing_columns:
            raise ValueError(
                f"{split_name} is missing required columns: {', '.join(missing_columns)}"
            )
        if split.empty:
            raise ValueError(f"{split_name} must not be empty")

        prepared = split.loc[:, REQUIRED_COLUMNS].copy()
        try:
            prepared["timestamp"] = pd.to_datetime(prepared["timestamp"], errors="raise")
        except (TypeError, ValueError) as error:
            raise ValueError(f"{split_name}.timestamp must contain valid datetimes") from error
        if prepared["timestamp"].isna().any():
            raise ValueError(f"{split_name}.timestamp must not contain null values")

        identity_columns = (
            "from_bank",
            "from_account",
            "to_bank",
            "to_account",
            "is_laundering",
        )
        if prepared.loc[:, identity_columns].isna().any().any():
            raise ValueError(f"{split_name} identity and label columns must not contain nulls")
        if not prepared["is_laundering"].isin([0, 1, False, True]).all():
            raise ValueError(f"{split_name}.is_laundering must contain only binary labels")
        try:
            prepared["amount_paid"] = pd.to_numeric(prepared["amount_paid"], errors="raise")
        except (TypeError, ValueError) as error:
            raise ValueError(f"{split_name}.amount_paid must contain numeric values") from error
        prepared_splits.append(prepared)

    train_prepared, validation_prepared = prepared_splits
    if train_prepared["timestamp"].max() >= validation_prepared["timestamp"].min():
        raise ValueError("validation timestamps must be strictly later than train timestamps")
    return train_prepared, validation_prepared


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


def _metric_summary(labels: list[int], scores: list[float]) -> MetricSummary:
    prevalence = sum(labels) / len(labels)
    average_precision = pr_auc(labels, scores)
    recall_0_1_percent = recall_at_alert_rate(labels, scores, ALERT_RATE_0_1_PERCENT)
    recall_0_5_percent = recall_at_alert_rate(labels, scores, ALERT_RATE_0_5_PERCENT)
    return {
        "prevalence": prevalence,
        "pr_auc": average_precision,
        "pr_auc_lift": average_precision / prevalence if prevalence > 0 else math.nan,
        "recall_at_0_1_percent_alert_rate": recall_0_1_percent,
        "recall_at_0_1_percent_alert_rate_lift": recall_0_1_percent / ALERT_RATE_0_1_PERCENT,
        "recall_at_0_5_percent_alert_rate": recall_0_5_percent,
        "recall_at_0_5_percent_alert_rate_lift": recall_0_5_percent / ALERT_RATE_0_5_PERCENT,
    }


def _model_features(
    train: pd.DataFrame, validation: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    feature_columns = ["amount_paid", "payment_format"]
    train_features = train.loc[:, feature_columns].copy()
    validation_features = validation.loc[:, feature_columns].copy()
    payment_categories = pd.unique(train_features["payment_format"].dropna())
    payment_dtype = CategoricalDtype(categories=payment_categories)
    train_features["payment_format"] = train_features["payment_format"].astype(payment_dtype)
    validation_features["payment_format"] = validation_features["payment_format"].astype(
        payment_dtype
    )
    return train_features, validation_features


def evaluate_baselines(train: pd.DataFrame, validation: pd.DataFrame) -> BaselineResults:
    """Evaluate the rules and two-column baselines on train and validation only."""
    train, validation = _validate_splits(train, validation)
    train_labels = train["is_laundering"].astype(int).tolist()
    validation_labels = validation["is_laundering"].astype(int).tolist()

    train_rules = _rules_transactions(train)
    validation_rules = _rules_transactions(validation)
    sender_threshold, receiver_threshold = fit_thresholds(train_rules)
    rules_scorer = RulesScorer(sender_threshold, receiver_threshold)
    train_rule_scores = [result.score for result in rules_scorer.score(train_rules)]
    combined_rules = pd.concat([train_rules, validation_rules], ignore_index=True)
    combined_rule_scores = [result.score for result in rules_scorer.score(combined_rules)]
    validation_rule_scores = combined_rule_scores[len(train_rules) :]

    train_features, validation_features = _model_features(train, validation)
    model = HistGradientBoostingClassifier(
        categorical_features="from_dtype",
        random_state=0,
    )
    model.fit(train_features, train_labels)
    train_model_scores = model.predict_proba(train_features)[:, 1].tolist()
    validation_model_scores = model.predict_proba(validation_features)[:, 1].tolist()

    return {
        "rules_baseline": {
            "train": _metric_summary(train_labels, train_rule_scores),
            "validation": _metric_summary(validation_labels, validation_rule_scores),
        },
        "two_column_model": {
            "train": _metric_summary(train_labels, train_model_scores),
            "validation": _metric_summary(validation_labels, validation_model_scores),
        },
    }


def _json_safe_results(results: BaselineResults) -> dict[str, Any]:
    return {
        "models": {
            model_name: {
                split_name: {
                    metric_name: value if math.isfinite(value) else None
                    for metric_name, value in metrics.items()
                }
                for split_name, metrics in splits.items()
            }
            for model_name, splits in results.items()
        }
    }


def write_baseline_results(
    results: BaselineResults, path: str | Path = BASELINE_RESULTS_PATH
) -> Path:
    """Write train and validation baseline metrics as JSON."""
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as results_file:
        json.dump(_json_safe_results(results), results_file, indent=2, allow_nan=False)
        results_file.write("\n")
    return output_path.resolve()
