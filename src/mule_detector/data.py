from pathlib import Path

import pandas as pd
from pandas.api.types import is_datetime64_any_dtype

TRAIN_FRACTION = 0.6
TRAIN_VALIDATION_FRACTION = 0.8

COLUMN_RENAMES = {
    "Timestamp": "timestamp",
    "From Bank": "from_bank",
    "Account": "from_account",
    "To Bank": "to_bank",
    "Account.1": "to_account",
    "Amount Received": "amount_received",
    "Receiving Currency": "receiving_currency",
    "Amount Paid": "amount_paid",
    "Payment Currency": "payment_currency",
    "Payment Format": "payment_format",
    "Is Laundering": "is_laundering",
}

CSV_DTYPES = {
    "From Bank": "string",
    "Account": "string",
    "To Bank": "string",
    "Account.1": "string",
    "Amount Received": "float64",
    "Receiving Currency": "string",
    "Amount Paid": "float64",
    "Payment Currency": "string",
    "Payment Format": "string",
    "Is Laundering": "string",
}


def load_transactions(path: str | Path) -> pd.DataFrame:
    """Load, type, rename, and chronologically sort the transaction CSV."""
    transactions = pd.read_csv(path, dtype=CSV_DTYPES)
    if set(transactions.columns) != set(COLUMN_RENAMES):
        raise ValueError("CSV columns do not match the expected HI-Small transaction schema")

    transactions["Timestamp"] = pd.to_datetime(transactions["Timestamp"], errors="raise")
    if transactions["Timestamp"].isna().any():
        raise ValueError("Timestamp must not contain missing values")

    labels = transactions["Is Laundering"].map({"0": False, "1": True})
    if labels.isna().any():
        raise ValueError("Is Laundering must contain only 0 or 1")
    transactions["Is Laundering"] = labels.astype("boolean")

    transactions = transactions.rename(columns=COLUMN_RENAMES)
    return transactions.sort_values("timestamp", kind="stable").reset_index(drop=True)


def split_by_time(transactions: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Split transactions 60/20/20 by row count without separating timestamp ties."""
    if "timestamp" not in transactions.columns:
        raise ValueError("transactions must contain a timestamp column")
    if not is_datetime64_any_dtype(transactions["timestamp"]):
        raise ValueError("timestamp must have a datetime dtype")
    if transactions["timestamp"].isna().any():
        raise ValueError("timestamp must not contain missing values")

    ordered = transactions.sort_values("timestamp", kind="stable").reset_index(drop=True)
    row_count = len(ordered)
    train_end = _move_boundary_after_timestamp_ties(ordered, int(row_count * TRAIN_FRACTION))
    validation_end = _move_boundary_after_timestamp_ties(
        ordered, int(row_count * TRAIN_VALIDATION_FRACTION)
    )

    return {
        "train": ordered.iloc[:train_end].copy(),
        "validation": ordered.iloc[train_end:validation_end].copy(),
        "test": ordered.iloc[validation_end:].copy(),
    }


def _move_boundary_after_timestamp_ties(transactions: pd.DataFrame, boundary: int) -> int:
    timestamps = transactions["timestamp"]
    if boundary == 0 or boundary == len(transactions):
        return boundary
    if timestamps.iloc[boundary - 1] == timestamps.iloc[boundary]:
        return timestamps.searchsorted(timestamps.iloc[boundary], side="right")
    return boundary
