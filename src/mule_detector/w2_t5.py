"""One-shot W2-T5 evaluation of the frozen two-column model."""

import json
import os
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from mule_detector.ablation import (
    _MODEL_PARAMETERS,
    SEEDS,
    _make_model,
    _prepare_model_inputs,
    _score_metrics,
    _validate_labels,
)
from mule_detector.data import load_transactions, split_by_time
from mule_detector.scorer import TUNING_LOG_PATH

REPORT_PATH: Final = Path("results\\w2_t5_test_report.md")
ATTEMPT_PATH: Final = Path(".cache\\w2_t5_test_evaluation_started")
DATA_PATH: Final = Path("data\\HI-Small_Trans.csv")
SELECTED_CONFIGURATION_INDEX: Final = 2
INPUT_COLUMNS: Final = ("amount_paid", "payment_format")
LOCKED_TARGETS: Final = {
    "pr_auc": 0.025,
    "recall_at_0_1_percent_alert_rate": 0.055,
    "recall_at_0_5_percent_alert_rate": 0.20,
}
_REQUIRED_COLUMNS: Final = (
    "timestamp",
    "amount_paid",
    "payment_format",
    "is_laundering",
)
_CONFIGURATION_COLUMNS: Final = (
    "max_iter",
    "learning_rate",
    "max_leaf_nodes",
    "min_samples_leaf",
    "l2_regularization",
)


def _validate_frozen_settings(tuning_log_path: str | Path) -> dict[str, Any]:
    path = Path(tuning_log_path)
    try:
        tuning_log = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"W2-T3 tuning log cannot be read: {path}") from error

    configurations = tuning_log.get("configurations") if isinstance(tuning_log, dict) else None
    if (
        not isinstance(configurations, list)
        or len(configurations) <= SELECTED_CONFIGURATION_INDEX
        or any(not isinstance(configuration, dict) for configuration in configurations)
    ):
        raise ValueError("W2-T3 tuning log does not match the frozen configuration index 2")
    expected_configuration = {
        column: _MODEL_PARAMETERS[column] for column in _CONFIGURATION_COLUMNS
    }
    if (
        not isinstance(tuning_log, dict)
        or tuning_log.get("model") != "HistGradientBoostingClassifier"
        or tuning_log.get("selected_configuration_index") != SELECTED_CONFIGURATION_INDEX
        or tuning_log.get("class_weight") != "balanced"
        or tuning_log.get("early_stopping") is not False
        or tuning_log.get("random_state") != 42
        or configurations[SELECTED_CONFIGURATION_INDEX].get("parameters") != expected_configuration
    ):
        raise ValueError("W2-T3 tuning log does not match the frozen configuration index 2")
    return dict(_MODEL_PARAMETERS)


def _validate_splits(
    train: pd.DataFrame,
    test: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray, np.ndarray]:
    if not isinstance(train, pd.DataFrame) or not isinstance(test, pd.DataFrame):
        raise TypeError("train and test must be pandas DataFrames")
    prepared_splits = []
    for split_name, split in (("train", train), ("test", test)):
        if split.empty:
            raise ValueError(f"{split_name} must not be empty")
        missing_columns = [column for column in _REQUIRED_COLUMNS if column not in split.columns]
        if missing_columns:
            raise ValueError(f"{split_name} is missing columns: {', '.join(missing_columns)}")
        prepared = split.loc[:, _REQUIRED_COLUMNS].copy()
        try:
            prepared["timestamp"] = pd.to_datetime(prepared["timestamp"], errors="raise")
        except (TypeError, ValueError) as error:
            raise ValueError(f"{split_name}.timestamp must contain valid datetimes") from error
        if prepared["timestamp"].isna().any():
            raise ValueError(f"{split_name}.timestamp must not contain null values")
        prepared_splits.append(prepared)

    train_prepared, test_prepared = prepared_splits
    if train_prepared["timestamp"].max() >= test_prepared["timestamp"].min():
        raise ValueError("test timestamps must be strictly later than train timestamps")
    train_labels = _validate_labels(
        train_prepared["is_laundering"],
        len(train_prepared),
        train_prepared.index,
        "train",
    )
    test_labels = _validate_labels(
        test_prepared["is_laundering"],
        len(test_prepared),
        test_prepared.index,
        "test",
    )
    return train_prepared, test_prepared, train_labels, test_labels


def _claim_test_evaluation(attempt_path: str | Path) -> None:
    path = Path(attempt_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as attempt_file:
            attempt_file.write("W2-T5 test evaluation started\n")
    except FileExistsError as error:
        raise RuntimeError("W2-T5 test evaluation has already been attempted") from error


def _target_results(metrics: dict[str, float]) -> dict[str, bool]:
    return {metric: metrics[metric] >= target for metric, target in LOCKED_TARGETS.items()}


def _render_report(result: dict[str, Any]) -> str:
    settings = result["model_settings"]
    lines = [
        "# W2-T5 one-shot test evaluation",
        "",
        "## Setup",
        "",
        "- The W2-T4 gate was overridden by the owner for the two-column model only.",
        "- Model: `HistGradientBoostingClassifier`, W2-T3 selected configuration index 2.",
        "- Inputs: `amount_paid`, `payment_format` only; no window features.",
        "- Settings: "
        f"max_iter={settings['max_iter']}, learning_rate={settings['learning_rate']}, "
        f"max_leaf_nodes={settings['max_leaf_nodes']}, "
        f"min_samples_leaf={settings['min_samples_leaf']}, "
        f"l2_regularization={settings['l2_regularization']}, "
        f"categorical_features={settings['categorical_features']}, "
        f"class_weight={settings['class_weight']}, "
        f"early_stopping={settings['early_stopping']}.",
        "- Fit data: train split only; validation was not used for fitting or selection.",
        "- Seeds: " + ", ".join(str(seed) for seed in result["seeds"]) + ".",
        "- Each seed is reported separately; no ensemble or target-based adjustment.",
        "- This test split was evaluated once; reported values are compared as measured.",
        "",
        "## Test metrics",
        "",
        "| Seed | Prevalence | PR-AUC | PR-AUC lift | Recall @ 0.1% | Recall lift | "
        "Recall @ 0.5% | Recall lift |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for seed in result["seeds"]:
        metrics = result["metrics_by_seed"][str(seed)]
        lines.append(
            "| "
            + " | ".join(
                [
                    str(seed),
                    f"{metrics['prevalence']:.9f}",
                    f"{metrics['pr_auc']:.9f}",
                    f"{metrics['pr_auc_lift']:.9f}",
                    f"{metrics['recall_at_0_1_percent_alert_rate']:.9f}",
                    f"{metrics['recall_at_0_1_percent_alert_rate_lift']:.9f}",
                    f"{metrics['recall_at_0_5_percent_alert_rate']:.9f}",
                    f"{metrics['recall_at_0_5_percent_alert_rate_lift']:.9f}",
                ]
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## Locked-target comparison",
            "",
            "| Seed | Metric | Measured | Locked target | Result |",
            "| ---: | --- | ---: | ---: | --- |",
        ]
    )
    for seed in result["seeds"]:
        metrics = result["metrics_by_seed"][str(seed)]
        target_results = result["target_results_by_seed"][str(seed)]
        for metric, target in LOCKED_TARGETS.items():
            status = "Met" if target_results[metric] else "Missed"
            lines.append(
                f"| {seed} | `{metric}` | {metrics[metric]:.9f} | {target:.9f} | {status} |"
            )

    lines.extend(
        [
            "",
            "## v0.2.0 local tag/release preflight",
            "",
            "- Tag created by this run: no.",
            "- GitHub Actions tag automation: none.",
            "- Before tagging, review this report and commit the evaluation code, frozen model "
            "settings, and report.",
            "- Locally confirm the intended branch and a clean worktree, and confirm "
            "`v0.2.0` is not already present.",
            "- After review, create the annotated tag manually with "
            '`git tag -a v0.2.0 -m "Release v0.2.0"`.',
            "",
        ]
    )
    return "\n".join(lines)


def run_test_evaluation(
    train: pd.DataFrame,
    test: pd.DataFrame,
    *,
    report_path: str | Path = REPORT_PATH,
    attempt_path: str | Path = ATTEMPT_PATH,
    tuning_log_path: str | Path = TUNING_LOG_PATH,
) -> dict[str, Any]:
    """Fit the frozen two-column model on train and evaluate test once."""
    model_settings = _validate_frozen_settings(tuning_log_path)
    train_prepared, test_prepared, train_labels, test_labels = _validate_splits(train, test)
    train_inputs, categories = _prepare_model_inputs(
        train_prepared,
        None,
        include_features=False,
    )
    test_inputs, _ = _prepare_model_inputs(
        test_prepared,
        categories,
        include_features=False,
    )
    output_path = Path(report_path)
    if output_path.exists():
        raise FileExistsError(f"W2-T5 report already exists: {output_path}")
    _claim_test_evaluation(attempt_path)

    metrics_by_seed = {}
    target_results_by_seed = {}
    for seed in SEEDS:
        model = _make_model(seed)
        model.fit(train_inputs, train_labels)
        probabilities = np.asarray(model.predict_proba(test_inputs), dtype="float64")
        if probabilities.shape != (len(test_inputs), 2):
            raise ValueError("model must return two class probabilities per test transaction")
        scores = probabilities[:, 1]
        if not np.isfinite(scores).all():
            raise ValueError("model produced non-finite test scores")
        metrics = _score_metrics(test_labels, scores)
        metrics_by_seed[str(seed)] = metrics
        target_results_by_seed[str(seed)] = _target_results(metrics)

    result = {
        "model": "HistGradientBoostingClassifier",
        "selected_configuration_index": SELECTED_CONFIGURATION_INDEX,
        "input_columns": list(INPUT_COLUMNS),
        "model_settings": model_settings,
        "seeds": list(SEEDS),
        "metrics_by_seed": metrics_by_seed,
        "target_results_by_seed": target_results_by_seed,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_report = output_path.with_suffix(output_path.suffix + ".tmp")
    try:
        temporary_report.write_text(_render_report(result), encoding="utf-8")
        os.replace(temporary_report, output_path)
    finally:
        if temporary_report.exists():
            temporary_report.unlink()
    return result


def main() -> None:
    """Load the benchmark, run the one-shot test evaluation, and write its report."""
    transactions = load_transactions(DATA_PATH)
    splits = split_by_time(transactions)
    run_test_evaluation(splits["train"], splits["test"])
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
