"""Validation ablation for the W2-T4 HistGradientBoosting models."""

import ctypes
import hashlib
import json
import os
import tempfile
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score

from mule_detector.features import FEATURE_COLUMNS

SEEDS: Final = (42, 43, 44)
ALERT_RATES: Final = (0.001, 0.005)
PERMUTATION_REPEATS: Final = 5
REPORT_PATH: Final = Path("results/w2_t4_ablation_report.md")
CHECKPOINT_PATH: Final = Path(".cache/w2_t4_ablation_checkpoint.json")
CHECKPOINT_VERSION: Final = 1
BASE_COLUMNS: Final = ("amount_paid", "payment_format")
_REQUIRED_COLUMNS: Final = (*BASE_COLUMNS, *FEATURE_COLUMNS)
_MODEL_PARAMETERS: Final = {
    "max_iter": 200,
    "learning_rate": 0.05,
    "max_leaf_nodes": 63,
    "min_samples_leaf": 100,
    "l2_regularization": 5.0,
    "categorical_features": "from_dtype",
    "class_weight": "balanced",
    "early_stopping": False,
}
_METRIC_COLUMNS: Final = (
    "prevalence",
    "pr_auc",
    "pr_auc_lift",
    "recall_at_0_1_percent_alert_rate",
    "recall_at_0_1_percent_alert_rate_lift",
    "recall_at_0_5_percent_alert_rate",
    "recall_at_0_5_percent_alert_rate_lift",
)


def _validate_labels(
    labels: pd.Series | np.ndarray,
    expected_count: int,
    expected_index: pd.Index,
    split_name: str,
) -> np.ndarray:
    if isinstance(labels, pd.Series) and not labels.index.equals(expected_index):
        raise ValueError(f"{split_name} labels must match transaction row order and index")
    values = np.asarray(labels)
    if values.ndim != 1 or len(values) != expected_count:
        raise ValueError(f"{split_name} labels must contain one value per transaction")
    if pd.isna(values).any() or not np.isin(values, (0, 1)).all():
        raise ValueError(f"{split_name} labels must contain only binary values 0 and 1")
    if not np.isin((0, 1), values).all():
        raise ValueError(f"{split_name} labels must contain both classes 0 and 1")
    return values.astype("int64")


def _prepare_model_inputs(
    transactions: pd.DataFrame,
    categories: tuple[Any, ...] | None,
    include_features: bool,
) -> tuple[pd.DataFrame, tuple[Any, ...]]:
    columns = _REQUIRED_COLUMNS if include_features else BASE_COLUMNS
    missing_columns = [column for column in columns if column not in transactions]
    if missing_columns:
        raise ValueError(f"model inputs are missing columns: {', '.join(missing_columns)}")

    model_inputs = transactions.loc[:, columns].copy()
    numeric_columns = ("amount_paid", *FEATURE_COLUMNS) if include_features else ("amount_paid",)
    for column in numeric_columns:
        try:
            values = pd.to_numeric(model_inputs[column], errors="raise").to_numpy(
                dtype="float64",
                na_value=np.nan,
            )
        except (TypeError, ValueError) as error:
            raise ValueError(f"{column} must contain numeric values or NaN") from error
        if np.isinf(values).any():
            raise ValueError(f"{column} must not contain infinite values")
        model_inputs[column] = values

    if categories is None:
        categories = tuple(pd.unique(model_inputs["payment_format"].dropna()))
    known_formats = model_inputs["payment_format"].where(
        model_inputs["payment_format"].isin(categories)
    )
    model_inputs["payment_format"] = pd.Categorical(
        known_formats,
        categories=categories,
    )
    return model_inputs, categories


def _recall_at_alert_rate(
    labels: np.ndarray,
    scores: np.ndarray,
    alert_rate: float,
) -> float:
    positive_count = int(np.count_nonzero(labels))
    alert_count = max(1, int(np.ceil(len(labels) * alert_rate)))
    selected_rows = np.argsort(-scores, kind="stable")[:alert_count]
    return float(np.count_nonzero(labels[selected_rows]) / positive_count)


def _score_metrics(labels: np.ndarray, scores: np.ndarray) -> dict[str, float]:
    prevalence = float(np.mean(labels))
    pr_auc = float(average_precision_score(labels, scores))
    recall_0_1 = _recall_at_alert_rate(labels, scores, ALERT_RATES[0])
    recall_0_5 = _recall_at_alert_rate(labels, scores, ALERT_RATES[1])
    return {
        "prevalence": prevalence,
        "pr_auc": pr_auc,
        "pr_auc_lift": pr_auc / prevalence,
        "recall_at_0_1_percent_alert_rate": recall_0_1,
        "recall_at_0_1_percent_alert_rate_lift": recall_0_1 / ALERT_RATES[0],
        "recall_at_0_5_percent_alert_rate": recall_0_5,
        "recall_at_0_5_percent_alert_rate_lift": recall_0_5 / ALERT_RATES[1],
    }


def _make_model(random_state: int) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        **_MODEL_PARAMETERS,
        random_state=random_state,
    )


def _input_signature(
    train: pd.DataFrame,
    train_labels: np.ndarray,
    validation: pd.DataFrame,
    validation_labels: np.ndarray,
) -> str:
    digest = hashlib.sha256()
    for frame, labels in (
        (train, train_labels),
        (validation, validation_labels),
    ):
        digest.update("\0".join(frame.columns).encode("utf-8"))
        digest.update(
            pd.util.hash_pandas_object(frame, index=False, categorize=True).values.tobytes()
        )
        digest.update(labels.tobytes())
    return digest.hexdigest()


def _load_checkpoint(path: Path, input_signature: str) -> dict[str, Any]:
    if not path.exists():
        return {
            "version": CHECKPOINT_VERSION,
            "input_signature": input_signature,
            "complete": False,
            "model_metrics": {
                "two_column": {},
                "two_column_plus_features": {},
            },
            "feature_importance": {feature: {} for feature in FEATURE_COLUMNS},
            "elapsed_wall_clock_seconds": 0.0,
            "peak_process_working_set_bytes": 0,
            "execution_metadata": {},
        }

    try:
        checkpoint = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"ablation checkpoint is not valid JSON: {path}") from error
    if not isinstance(checkpoint, dict) or checkpoint.get("version") != CHECKPOINT_VERSION:
        raise ValueError(f"ablation checkpoint version is invalid: {path}")
    if checkpoint.get("input_signature") != input_signature:
        raise ValueError("ablation checkpoint belongs to different inputs")
    required_keys = {
        "complete",
        "model_metrics",
        "feature_importance",
        "elapsed_wall_clock_seconds",
        "peak_process_working_set_bytes",
        "execution_metadata",
    }
    if not required_keys.issubset(checkpoint):
        raise ValueError(f"ablation checkpoint is incomplete: {path}")
    return checkpoint


def _peak_working_set_bytes() -> int:
    if os.name == "nt":
        from ctypes import wintypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(ProcessMemoryCounters)
        get_current_process = ctypes.windll.kernel32.GetCurrentProcess
        get_current_process.restype = wintypes.HANDLE
        get_process_memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
        get_process_memory_info.argtypes = (
            wintypes.HANDLE,
            ctypes.POINTER(ProcessMemoryCounters),
            wintypes.DWORD,
        )
        get_process_memory_info.restype = wintypes.BOOL
        succeeded = get_process_memory_info(
            get_current_process(),
            ctypes.byref(counters),
            counters.cb,
        )
        if not succeeded:
            raise OSError("GetProcessMemoryInfo failed")
        return int(counters.PeakWorkingSetSize)

    import resource

    peak_usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak_usage if os.name == "darwin" else peak_usage * 1024)


def _save_checkpoint(path: Path, checkpoint: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(checkpoint, temporary_file, indent=2, allow_nan=False)
            temporary_file.write("\n")
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _permutation_importance_for_feature(
    model: HistGradientBoostingClassifier,
    validation: pd.DataFrame,
    labels: np.ndarray,
    feature: str,
    baseline_pr_auc: float,
    random_state: int,
) -> float:
    original_values = validation[feature].to_numpy()
    random_generator = np.random.default_rng(random_state)
    pr_auc_drops = []
    for _ in range(PERMUTATION_REPEATS):
        permuted_validation = validation.copy()
        permutation = random_generator.permutation(len(validation))
        permuted_validation[feature] = original_values[permutation]
        permuted_scores = model.predict_proba(permuted_validation)[:, 1]
        pr_auc_drops.append(
            baseline_pr_auc - float(average_precision_score(labels, permuted_scores))
        )
    return float(np.mean(pr_auc_drops))


def _summarize_feature_importance(
    per_seed_importance: Mapping[str, list[float]],
) -> dict[str, dict[str, Any]]:
    summary = {}
    for feature, values in per_seed_importance.items():
        seed_values = np.asarray(values, dtype="float64")
        summary[feature] = {
            "mean": float(np.mean(seed_values)),
            "minimum": float(np.min(seed_values)),
            "maximum": float(np.max(seed_values)),
            "standard_deviation": float(np.std(seed_values)),
            "per_seed": [
                {"seed": seed, "mean_pr_auc_drop": value}
                for seed, value in zip(SEEDS, values, strict=True)
            ],
        }
    return summary


def _classify_help(
    model_results: Mapping[str, list[dict[str, float]]],
    paired_gains: list[dict[str, float | int]],
) -> tuple[float, float, bool]:
    baseline_results = model_results["two_column"]
    feature_results = model_results["two_column_plus_features"]
    gains = [float(row["pr_auc_gain"]) for row in paired_gains]
    mean_gain = float(np.mean(gains))
    baseline_range = float(np.ptp([row["pr_auc"] for row in baseline_results]))
    feature_range = float(np.ptp([row["pr_auc"] for row in feature_results]))
    noise_spread = max(baseline_range, feature_range)
    recall_guard = all(
        float(np.mean([row[key] for row in feature_results]))
        >= float(np.mean([row[key] for row in baseline_results]))
        for key in (
            "recall_at_0_1_percent_alert_rate",
            "recall_at_0_5_percent_alert_rate",
        )
    )
    pr_auc_help = all(gain > 0.0 for gain in gains) or mean_gain > noise_spread
    return mean_gain, noise_spread, bool(pr_auc_help and recall_guard)


def _format_metric(value: float) -> str:
    return f"{value:.6f}"


def _render_report(result: Mapping[str, Any]) -> str:
    lines = [
        "# W2-T4 validation ablation",
        "",
        "## Setup",
        "",
        "- Test labels and predictors were not loaded or scored; timestamps were scanned "
        "only to identify chronological split boundaries.",
        "- Two-column inputs: `amount_paid`, `payment_format`.",
        "- Augmented inputs: the two base columns plus `FEATURE_COLUMNS`.",
        "- Seeds: " + ", ".join(str(seed) for seed in result["seeds"]) + ".",
        "- HistGradientBoosting settings: W2-T3 selected configuration index 2; "
        "max_iter=200, learning_rate=0.05, max_leaf_nodes=63, min_samples_leaf=100, "
        "l2_regularization=5.0; balanced class weights; early stopping disabled.",
        "- Alert count: ceil(target rate × validation rows); cutoff ties are broken by "
        "stable validation row order.",
        "- Permutation importance: validation PR-AUC drop; five repeats per feature and seed.",
        "",
    ]
    execution = result.get("execution")
    if isinstance(execution, Mapping):
        lines.extend(
            [
                "## Execution",
                "",
                f"- Cached features reused: {execution.get('cache_reused', 'unknown')}.",
                f"- Cache path: `{execution.get('cache_path', 'none')}`.",
                f"- Cached feature prefix used: "
                f"{execution.get('cache_rows_used', 'unknown')} of "
                f"{execution.get('cache_total_rows', 'unknown')} rows.",
                f"- Total wall-clock time: "
                f"{execution.get('wall_clock_seconds', 'unknown')} seconds.",
                f"- Data preparation: "
                f"{execution.get('data_preparation_wall_clock_seconds', 'unknown')} seconds.",
                f"- Model fitting and permutation importance: "
                f"{execution.get('model_fit_wall_clock_seconds', 'unknown')} seconds.",
                f"- Peak process working set: "
                f"{execution.get('peak_process_working_set_bytes', 'unknown')} bytes.",
                "",
            ]
        )
    for model_name, model_result in result["models"].items():
        lines.extend(
            [
                f"## {model_name.replace('_', ' ').title()}",
                "",
                "| Seed | Prevalence | PR-AUC | PR-AUC lift | "
                "Recall @ 0.1% | Recall lift | Recall @ 0.5% | Recall lift |",
                "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for row in model_result["per_seed"]:
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(row["seed"]),
                        *(_format_metric(row[key]) for key in _METRIC_COLUMNS),
                    ]
                )
                + " |"
            )
        lines.append("")

    lines.extend(
        [
            "## Paired validation PR-AUC gains",
            "",
            "| Seed | Features model minus two-column model |",
            "| ---: | ---: |",
        ]
    )
    for row in result["paired_pr_auc_gains"]:
        lines.append(f"| {row['seed']} | {_format_metric(row['pr_auc_gain'])} |")
    lines.extend(
        [
            "",
            f"- Mean paired gain: {_format_metric(result['mean_pr_auc_gain'])}.",
            f"- Seed-noise spread (larger model-specific max–min range): "
            f"{_format_metric(result['pr_auc_noise_spread'])}.",
            "- Clear-help rule: positive PR-AUC gain for all three seeds, or mean gain "
            "greater than seed-noise spread; additionally, mean recall must not decline "
            "at either alert rate.",
            "",
            "## Permutation importance on validation",
            "",
            "| Feature | Mean PR-AUC drop | Min–max across seeds | "
            "Standard deviation across seeds |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for feature, importance in result["feature_importance"].items():
        lines.append(
            f"| `{feature}` | {_format_metric(importance['mean'])} | "
            f"{_format_metric(importance['minimum'])}–"
            f"{_format_metric(importance['maximum'])} | "
            f"{_format_metric(importance['standard_deviation'])} |"
        )

    spread_comparison = (
        "larger" if result["mean_pr_auc_gain"] > result["pr_auc_noise_spread"] else "not larger"
    )
    seed_gain_summary = (
        "positive for all three seeds"
        if result["all_seed_gains_positive"]
        else "not positive for all three seeds"
    )
    conclusion = [
        "## Conclusion",
        "",
        f"Mean validation PR-AUC gain across three seeds: "
        f"{_format_metric(result['mean_pr_auc_gain'])}.",
        f"The larger within-model seed range is "
        f"{_format_metric(result['pr_auc_noise_spread'])}; "
        f"the gain is {spread_comparison} than that spread.",
        f"Per-seed PR-AUC gains are {seed_gain_summary}.",
        f"Mean recall {'does not decline' if result['recall_guard_passed'] else 'declines'} "
        "at one or both alert rates.",
        "Conclusion: features "
        f"{'clearly help' if result['clear_help'] else 'do not clearly help'} on validation; "
        "test-split evaluation remains gated.",
    ]
    lines.extend(
        ["", *conclusion, "", "Test-split evaluation: NOT RUN (W2-T4 validation gate).", ""]
    )
    return "\n".join(lines)


def run_validation_ablation(
    train: pd.DataFrame,
    train_labels: pd.Series | np.ndarray,
    validation: pd.DataFrame,
    validation_labels: pd.Series | np.ndarray,
    *,
    report_path: str | Path = REPORT_PATH,
    execution_metadata: Mapping[str, Any] | None = None,
    checkpoint_path: str | Path = CHECKPOINT_PATH,
) -> dict[str, Any]:
    """Train, checkpoint, and report the three-seed validation ablation."""
    if not isinstance(train, pd.DataFrame) or not isinstance(validation, pd.DataFrame):
        raise TypeError("train and validation must be pandas DataFrames")
    if train.empty or validation.empty:
        raise ValueError("train and validation inputs must not be empty")

    train_targets = _validate_labels(train_labels, len(train), train.index, "train")
    validation_targets = _validate_labels(
        validation_labels,
        len(validation),
        validation.index,
        "validation",
    )
    train_base, categories = _prepare_model_inputs(train, None, include_features=False)
    validation_base, _ = _prepare_model_inputs(
        validation,
        categories,
        include_features=False,
    )
    train_augmented, _ = _prepare_model_inputs(train, categories, include_features=True)
    validation_augmented, _ = _prepare_model_inputs(
        validation,
        categories,
        include_features=True,
    )

    checkpoint_file = Path(checkpoint_path)
    signature = _input_signature(
        train_augmented,
        train_targets,
        validation_augmented,
        validation_targets,
    )
    checkpoint = _load_checkpoint(checkpoint_file, signature)
    if execution_metadata is not None:
        for key, value in execution_metadata.items():
            if key == "data_preparation_wall_clock_seconds":
                checkpoint["execution_metadata"][key] = float(
                    checkpoint["execution_metadata"].get(key, 0.0)
                ) + float(value)
            else:
                checkpoint["execution_metadata"][key] = value
    elapsed_before_resume = float(checkpoint["elapsed_wall_clock_seconds"])
    run_started = time.perf_counter()

    def save_progress() -> None:
        checkpoint["complete"] = False
        checkpoint["elapsed_wall_clock_seconds"] = elapsed_before_resume + (
            time.perf_counter() - run_started
        )
        checkpoint["peak_process_working_set_bytes"] = max(
            int(checkpoint["peak_process_working_set_bytes"]),
            _peak_working_set_bytes(),
        )
        _save_checkpoint(checkpoint_file, checkpoint)

    save_progress()
    for seed in SEEDS:
        seed_key = str(seed)
        if seed_key not in checkpoint["model_metrics"]["two_column"]:
            base_model = _make_model(seed)
            base_model.fit(train_base, train_targets)
            base_scores = base_model.predict_proba(validation_base)[:, 1]
            checkpoint["model_metrics"]["two_column"][seed_key] = _score_metrics(
                validation_targets,
                base_scores,
            )
            save_progress()

        missing_importance = [
            feature
            for feature in FEATURE_COLUMNS
            if seed_key not in checkpoint["feature_importance"][feature]
        ]
        augmented_model = None
        if (
            seed_key not in checkpoint["model_metrics"]["two_column_plus_features"]
            or missing_importance
        ):
            augmented_model = _make_model(seed)
            augmented_model.fit(train_augmented, train_targets)
            if seed_key not in checkpoint["model_metrics"]["two_column_plus_features"]:
                augmented_scores = augmented_model.predict_proba(validation_augmented)[:, 1]
                checkpoint["model_metrics"]["two_column_plus_features"][seed_key] = _score_metrics(
                    validation_targets, augmented_scores
                )
                save_progress()

        if missing_importance:
            if augmented_model is None:
                raise RuntimeError("augmented model was not fitted for pending importance work")
            baseline_pr_auc = float(
                checkpoint["model_metrics"]["two_column_plus_features"][seed_key]["pr_auc"]
            )
            for feature_index, feature in enumerate(FEATURE_COLUMNS):
                if seed_key in checkpoint["feature_importance"][feature]:
                    continue
                importance = _permutation_importance_for_feature(
                    augmented_model,
                    validation_augmented,
                    validation_targets,
                    feature,
                    baseline_pr_auc,
                    seed + feature_index,
                )
                checkpoint["feature_importance"][feature][seed_key] = importance
                save_progress()

    model_results = {
        model_name: [
            {"seed": seed, **checkpoint["model_metrics"][model_name][str(seed)]} for seed in SEEDS
        ]
        for model_name in ("two_column", "two_column_plus_features")
    }
    importance_by_seed = {
        feature: [float(checkpoint["feature_importance"][feature][str(seed)]) for seed in SEEDS]
        for feature in FEATURE_COLUMNS
    }
    paired_gains = [
        {
            "seed": seed,
            "pr_auc_gain": (
                model_results["two_column_plus_features"][index]["pr_auc"]
                - model_results["two_column"][index]["pr_auc"]
            ),
        }
        for index, seed in enumerate(SEEDS)
    ]
    mean_gain, noise_spread, clear_help = _classify_help(model_results, paired_gains)
    recall_guard_passed = all(
        float(np.mean([row[key] for row in model_results["two_column_plus_features"]]))
        >= float(np.mean([row[key] for row in model_results["two_column"]]))
        for key in (
            "recall_at_0_1_percent_alert_rate",
            "recall_at_0_5_percent_alert_rate",
        )
    )
    result = {
        "seeds": list(SEEDS),
        "models": {name: {"per_seed": rows} for name, rows in model_results.items()},
        "paired_pr_auc_gains": paired_gains,
        "mean_pr_auc_gain": mean_gain,
        "pr_auc_noise_spread": noise_spread,
        "all_seed_gains_positive": all(float(row["pr_auc_gain"]) > 0.0 for row in paired_gains),
        "recall_guard_passed": recall_guard_passed,
        "clear_help": clear_help,
        "feature_importance": _summarize_feature_importance(importance_by_seed),
        "permutation_repeats": PERMUTATION_REPEATS,
    }
    model_wall_clock = elapsed_before_resume + (time.perf_counter() - run_started)
    data_preparation_wall_clock = float(
        checkpoint["execution_metadata"].get("data_preparation_wall_clock_seconds", 0.0)
    )
    peak_working_set = max(
        int(checkpoint["peak_process_working_set_bytes"]),
        _peak_working_set_bytes(),
    )
    checkpoint["complete"] = True
    checkpoint["elapsed_wall_clock_seconds"] = model_wall_clock
    checkpoint["peak_process_working_set_bytes"] = peak_working_set
    _save_checkpoint(checkpoint_file, checkpoint)
    result["execution"] = {
        **checkpoint["execution_metadata"],
        "wall_clock_seconds": round(model_wall_clock + data_preparation_wall_clock, 3),
        "model_fit_wall_clock_seconds": round(model_wall_clock, 3),
        "peak_process_working_set_bytes": peak_working_set,
    }
    report = _render_report(result)
    output_path = Path(report_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_report = output_path.with_suffix(output_path.suffix + ".tmp")
    try:
        temporary_report.write_text(report, encoding="utf-8")
        os.replace(temporary_report, output_path)
    finally:
        if temporary_report.exists():
            temporary_report.unlink()
    return result
