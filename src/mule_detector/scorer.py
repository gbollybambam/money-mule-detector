import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from numbers import Real
from pathlib import Path
from typing import Any, Final, Protocol

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score

from mule_detector.features import FEATURE_COLUMNS

MODEL_INPUT_COLUMNS: Final = ("amount_paid", "payment_format", "payment_currency", *FEATURE_COLUMNS)
CATEGORICAL_COLUMNS: Final = ("payment_format", "payment_currency")
NUMERIC_COLUMNS: Final = ("amount_paid", *FEATURE_COLUMNS)
TUNING_LOG_PATH: Final = Path("results/w2_t3_hgb_tuning.json")
_TUNING_CONFIGURATIONS: Final = (
    (
        ("max_iter", 100),
        ("learning_rate", 0.1),
        ("max_leaf_nodes", 31),
        ("min_samples_leaf", 20),
        ("l2_regularization", 0.0),
    ),
    (
        ("max_iter", 150),
        ("learning_rate", 0.05),
        ("max_leaf_nodes", 31),
        ("min_samples_leaf", 50),
        ("l2_regularization", 1.0),
    ),
    (
        ("max_iter", 200),
        ("learning_rate", 0.05),
        ("max_leaf_nodes", 63),
        ("min_samples_leaf", 100),
        ("l2_regularization", 5.0),
    ),
)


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


def _validate_model_inputs(
    transactions: pd.DataFrame,
    categories: Mapping[str, tuple[Any, ...]] | None = None,
) -> tuple[pd.DataFrame, dict[str, tuple[Any, ...]]]:
    if not isinstance(transactions, pd.DataFrame):
        raise TypeError("model inputs must be a pandas DataFrame")
    missing_columns = [column for column in MODEL_INPUT_COLUMNS if column not in transactions]
    if missing_columns:
        raise ValueError(f"model inputs are missing columns: {', '.join(missing_columns)}")

    model_inputs = transactions.loc[:, MODEL_INPUT_COLUMNS].copy()
    for column in NUMERIC_COLUMNS:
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
        categories = {
            column: tuple(pd.unique(model_inputs[column].dropna()))
            for column in CATEGORICAL_COLUMNS
        }
    category_values = dict(categories)
    for column in CATEGORICAL_COLUMNS:
        known_values = model_inputs[column].where(
            model_inputs[column].isin(category_values[column])
        )
        model_inputs[column] = pd.Categorical(
            known_values,
            categories=category_values[column],
        )
    return model_inputs, category_values


def _validate_binary_labels(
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


class HistGradientBoostingScorer:
    """Score model-input rows with a train-fitted HistGradientBoosting classifier."""

    metadata = ScorerMetadata(name="hist_gradient_boosting", version="1.0.0")

    def __init__(
        self,
        model: HistGradientBoostingClassifier,
        categories: Mapping[str, tuple[Any, ...]],
    ) -> None:
        self._model = model
        self._categories = dict(categories)

    def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
        """Return positive-class probabilities for each transaction row."""
        if not isinstance(transactions, pd.DataFrame):
            raise TypeError("transactions must be a pandas DataFrame")
        if transactions.empty:
            return []
        model_inputs, _ = _validate_model_inputs(transactions, self._categories)
        probabilities = self._model.predict_proba(model_inputs)[:, 1]
        if not np.isfinite(probabilities).all():
            raise ValueError("model produced non-finite scores")
        return [
            ScoredTransaction(row_index=row_index, score=float(probability))
            for row_index, probability in enumerate(probabilities)
        ]


def _fit_and_select_model(
    train_inputs: pd.DataFrame,
    train_targets: np.ndarray,
    validation_inputs: pd.DataFrame,
    validation_targets: np.ndarray,
    random_state: int,
) -> tuple[HistGradientBoostingClassifier, int, list[dict[str, Any]]]:
    configuration_results = []
    best_average_precision = -math.inf
    best_model = None
    best_configuration_index = -1
    for configuration_index, configuration_values in enumerate(_TUNING_CONFIGURATIONS):
        configuration = dict(configuration_values)
        model = HistGradientBoostingClassifier(
            **configuration,
            categorical_features="from_dtype",
            class_weight="balanced",
            early_stopping=False,
            random_state=random_state,
        )
        model.fit(train_inputs, train_targets)
        validation_probabilities = model.predict_proba(validation_inputs)[:, 1]
        average_precision = float(
            average_precision_score(validation_targets, validation_probabilities)
        )
        configuration_results.append(
            {
                "parameters": configuration,
                "validation_average_precision": average_precision,
            }
        )
        if average_precision > best_average_precision:
            best_average_precision = average_precision
            best_model = model
            best_configuration_index = configuration_index
    if best_model is None:
        raise RuntimeError("no HistGradientBoosting configuration was evaluated")
    return best_model, best_configuration_index, configuration_results


def _write_tuning_log(
    configuration_results: list[dict[str, Any]],
    best_configuration_index: int,
    random_state: int,
) -> None:
    tuning_log = {
        "model": "HistGradientBoostingClassifier",
        "selection_metric": "average_precision",
        "class_weight": "balanced",
        "early_stopping": False,
        "random_state": random_state,
        "selected_configuration_index": best_configuration_index,
        "configurations": configuration_results,
    }
    TUNING_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    TUNING_LOG_PATH.write_text(
        json.dumps(tuning_log, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def train_hist_gradient_boosting_scorer(
    train: pd.DataFrame,
    train_labels: pd.Series | np.ndarray,
    validation: pd.DataFrame,
    validation_labels: pd.Series | np.ndarray,
    *,
    random_state: int,
) -> HistGradientBoostingScorer:
    """Fit up to three candidate models on train and select one using validation."""
    if not isinstance(random_state, int) or isinstance(random_state, bool) or random_state < 0:
        raise ValueError("random_state must be a non-negative integer")
    if not isinstance(train, pd.DataFrame) or not isinstance(validation, pd.DataFrame):
        raise TypeError("train and validation must be pandas DataFrames")
    if train.empty or validation.empty:
        raise ValueError("train and validation inputs must not be empty")

    train_inputs, categories = _validate_model_inputs(train)
    validation_inputs, _ = _validate_model_inputs(validation, categories)
    train_targets = _validate_binary_labels(train_labels, len(train), train.index, "train")
    validation_targets = _validate_binary_labels(
        validation_labels,
        len(validation),
        validation.index,
        "validation",
    )

    best_model, best_configuration_index, configuration_results = _fit_and_select_model(
        train_inputs,
        train_targets,
        validation_inputs,
        validation_targets,
        random_state,
    )
    _write_tuning_log(configuration_results, best_configuration_index, random_state)
    return HistGradientBoostingScorer(best_model, categories)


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
