import math
from numbers import Real

import pandas as pd

from mule_detector.scorer import ScoredTransaction, ScorerMetadata

REQUIRED_COLUMNS = ("timestamp", "sender_account", "receiver_account")
WINDOW_24H = "24h"


def _validate_transactions(transactions: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(transactions, pd.DataFrame):
        raise ValueError("transactions must be a pandas DataFrame")

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in transactions.columns]
    if missing_columns:
        raise ValueError(f"transactions is missing required columns: {', '.join(missing_columns)}")

    for column in REQUIRED_COLUMNS:
        if transactions[column].isna().any():
            raise ValueError(f"{column} must not contain null values")

    validated = transactions.loc[:, REQUIRED_COLUMNS].copy()
    try:
        validated["timestamp"] = pd.to_datetime(validated["timestamp"], errors="raise")
    except (TypeError, ValueError) as error:
        raise ValueError("timestamp must contain valid datetime values") from error

    return validated


def _validate_threshold(name: str, threshold: float) -> float:
    if isinstance(threshold, bool) or not isinstance(threshold, Real):
        raise ValueError(f"{name} must be a real number")
    threshold = float(threshold)
    if not math.isfinite(threshold) or threshold < 0.0:
        raise ValueError(f"{name} must be finite and non-negative")
    return threshold


def _transaction_counts_24h(validated: pd.DataFrame, account_column: str) -> list[float]:
    if validated.empty:
        return []

    working = validated.assign(
        _original_position=range(len(validated)),
        _one=1,
    )
    working = working.sort_values(
        ["timestamp", "_original_position"],
        kind="stable",
        ignore_index=True,
    )
    events = (
        working.groupby([account_column, "timestamp"], sort=False, as_index=False)["_one"]
        .sum()
        .sort_values(["timestamp", account_column], kind="stable")
    )
    counts = (
        events.groupby(account_column, sort=False)
        .rolling(WINDOW_24H, on="timestamp", closed="both")["_one"]
        .sum()
        .rename("_count_with_current")
        .reset_index()
    )
    events = events.merge(
        counts[[account_column, "timestamp", "_count_with_current"]],
        on=[account_column, "timestamp"],
        validate="one_to_one",
    )
    events["_count"] = events["_count_with_current"] - events["_one"]
    working = working.merge(
        events[[account_column, "timestamp", "_count"]],
        on=[account_column, "timestamp"],
        validate="many_to_one",
    )
    ordered = working.sort_values("_original_position", kind="stable")
    return ordered["_count"].astype(float).tolist()


def _normalized_count(count: float, threshold: float) -> float:
    if threshold == 0.0:
        return 0.0 if count == 0.0 else 1.0
    return min(count / threshold, 1.0)


class RulesScorer:
    metadata = ScorerMetadata(name="rules_baseline", version="1.0.0")

    def __init__(self, sender_threshold: float, receiver_threshold: float) -> None:
        self.sender_threshold = _validate_threshold("sender_threshold", sender_threshold)
        self.receiver_threshold = _validate_threshold("receiver_threshold", receiver_threshold)

    def score(self, transactions: pd.DataFrame) -> list[ScoredTransaction]:
        """Return sender/receiver rule-hit scores for each transaction row."""
        validated = _validate_transactions(transactions)
        sender_counts = _transaction_counts_24h(validated, "sender_account")
        receiver_counts = _transaction_counts_24h(validated, "receiver_account")

        scored = []
        for row_index, (sender_count, receiver_count) in enumerate(
            zip(sender_counts, receiver_counts, strict=True)
        ):
            score = (
                _normalized_count(sender_count, self.sender_threshold)
                + _normalized_count(receiver_count, self.receiver_threshold)
            ) / 2.0
            scored.append(ScoredTransaction(row_index=row_index, score=score))
        return scored


def fit_thresholds(train: pd.DataFrame, percentile: float = 95.0) -> tuple[float, float]:
    """Fit sender and receiver count thresholds from a train split only."""
    if not isinstance(train, pd.DataFrame) or train.empty:
        raise ValueError("train must be a non-empty pandas DataFrame")
    if isinstance(percentile, bool) or not isinstance(percentile, Real):
        raise ValueError("percentile must be a real number")
    percentile = float(percentile)
    if not math.isfinite(percentile) or not 0.0 <= percentile <= 100.0:
        raise ValueError("percentile must be finite and between 0.0 and 100.0")

    validated = _validate_transactions(train)
    sender_counts = _transaction_counts_24h(validated, "sender_account")
    receiver_counts = _transaction_counts_24h(validated, "receiver_account")

    sender_series = pd.Series(sender_counts, dtype="float64")
    receiver_series = pd.Series(receiver_counts, dtype="float64")
    sender_threshold = float(sender_series.quantile(percentile / 100.0))
    receiver_threshold = float(receiver_series.quantile(percentile / 100.0))
    return sender_threshold, receiver_threshold
