import hashlib
import os
import re
import tempfile
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

FEATURE_VERSION: Final = 1
FEATURE_COLUMNS: Final = (
    "sender_count_1h",
    "sender_count_24h",
    "receiver_count_1h",
    "receiver_count_24h",
    "receiver_pass_through_ratio_2h",
    "sender_seconds_since_previous",
)
REQUIRED_COLUMNS: Final = (
    "timestamp",
    "sender_account",
    "receiver_account",
    "amount_paid",
    "payment_currency",
    "amount_received",
    "receiving_currency",
)


def _validate_transactions(transactions: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(transactions, pd.DataFrame):
        raise ValueError("transactions must be a pandas DataFrame")

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in transactions]
    if missing_columns:
        raise ValueError(f"transactions is missing required columns: {', '.join(missing_columns)}")
    if transactions.loc[:, REQUIRED_COLUMNS].isna().any().any():
        raise ValueError("feature input columns must not contain null values")

    validated = transactions.loc[:, REQUIRED_COLUMNS].copy()
    try:
        validated["timestamp"] = pd.to_datetime(validated["timestamp"], errors="raise")
        for column in ("amount_paid", "amount_received"):
            validated[column] = pd.to_numeric(validated[column], errors="raise")
    except (TypeError, ValueError) as error:
        raise ValueError("timestamps must be valid and amounts must be numeric") from error

    if validated["timestamp"].isna().any():
        raise ValueError("timestamp must not contain null values")
    for column in ("amount_paid", "amount_received"):
        if not np.isfinite(validated[column].to_numpy(dtype="float64")).all():
            raise ValueError(f"{column} must contain finite values")
    return validated


def _prior_window_sum(
    source: pd.DataFrame,
    query: pd.DataFrame,
    entity_columns: list[str],
    value_column: str,
    window: str,
) -> np.ndarray:
    keys = [*entity_columns, "timestamp"]
    source_events = (
        source.loc[:, [*keys, value_column]]
        .groupby(keys, sort=False, as_index=False)[value_column]
        .sum()
    )
    query_events = query.loc[:, keys].drop_duplicates()
    query_events[value_column] = 0.0
    events = (
        pd.concat([source_events, query_events], ignore_index=True)
        .groupby(keys, sort=False, as_index=False)[value_column]
        .sum()
        .sort_values(keys, kind="stable")
    )
    rolling = (
        events.groupby(entity_columns, sort=False)
        .rolling(window, on="timestamp", closed="both")[value_column]
        .sum()
        .rename("_inclusive_sum")
        .reset_index()
    )
    events = events.merge(
        rolling[[*keys, "_inclusive_sum"]],
        on=keys,
        validate="one_to_one",
    )
    events["_prior_sum"] = events["_inclusive_sum"] - events[value_column]

    positioned_query = query.loc[:, [*keys, "_position"]]
    matched = positioned_query.merge(
        events[[*keys, "_prior_sum"]],
        on=keys,
        how="left",
        validate="many_to_one",
    )
    return (
        matched.sort_values("_position", kind="stable")["_prior_sum"]
        .fillna(0.0)
        .to_numpy(dtype="float64")
    )


def _count_features(transactions: pd.DataFrame, account_column: str) -> dict[str, np.ndarray]:
    source = transactions.loc[:, ["timestamp", account_column]].copy()
    source["_one"] = 1
    query = source.copy()
    query["_position"] = np.arange(len(query), dtype="int64")
    features = {}
    for suffix, window in (("1h", "1h"), ("24h", "24h")):
        name = f"{account_column.removesuffix('_account')}_count_{suffix}"
        features[name] = _prior_window_sum(source, query, [account_column], "_one", window).astype(
            "int64"
        )
    return features


def _pass_through_feature(transactions: pd.DataFrame) -> np.ndarray:
    positions = np.arange(len(transactions), dtype="int64")
    query = transactions.loc[:, ["timestamp", "receiver_account", "receiving_currency"]].copy()
    query["_position"] = positions

    outflows = transactions.loc[
        :, ["timestamp", "sender_account", "payment_currency", "amount_paid"]
    ].rename(
        columns={
            "sender_account": "account",
            "payment_currency": "currency",
            "amount_paid": "_amount",
        }
    )
    outflow_query = query.rename(
        columns={
            "receiver_account": "account",
            "receiving_currency": "currency",
        }
    )
    prior_outflow = _prior_window_sum(
        outflows,
        outflow_query,
        ["account", "currency"],
        "_amount",
        "2h",
    )

    inflows = transactions.loc[
        :, ["timestamp", "receiver_account", "receiving_currency", "amount_received"]
    ].rename(
        columns={
            "receiver_account": "account",
            "receiving_currency": "currency",
            "amount_received": "_amount",
        }
    )
    prior_inflow = _prior_window_sum(
        inflows,
        outflow_query,
        ["account", "currency"],
        "_amount",
        "2h",
    )
    return np.divide(
        prior_outflow,
        prior_inflow,
        out=np.full(len(transactions), np.nan, dtype="float64"),
        where=prior_inflow != 0.0,
    )


def _sender_elapsed_seconds(transactions: pd.DataFrame) -> np.ndarray:
    events = (
        transactions.loc[:, ["sender_account", "timestamp"]]
        .drop_duplicates()
        .sort_values(["sender_account", "timestamp"], kind="stable")
    )
    events["_previous_timestamp"] = events.groupby("sender_account", sort=False)[
        "timestamp"
    ].shift()
    events["_elapsed_seconds"] = (
        events["timestamp"] - events["_previous_timestamp"]
    ).dt.total_seconds()

    query = transactions.loc[:, ["sender_account", "timestamp"]].copy()
    query["_position"] = np.arange(len(query), dtype="int64")
    matched = query.merge(
        events[["sender_account", "timestamp", "_elapsed_seconds"]],
        on=["sender_account", "timestamp"],
        how="left",
        validate="many_to_one",
    )
    return matched.sort_values("_position", kind="stable")["_elapsed_seconds"].to_numpy(
        dtype="float64"
    )


def _input_signature(transactions: pd.DataFrame) -> str:
    row_hashes = pd.util.hash_pandas_object(transactions, index=False, categorize=True)
    return hashlib.sha256(row_hashes.to_numpy().tobytes()).hexdigest()[:16]


def _cache_path(cache_dir: Path, split_name: str, input_signature: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", split_name):
        raise ValueError("split_name must contain only letters, numbers, underscores, or hyphens")
    return cache_dir / f"features_v{FEATURE_VERSION}_{split_name}_{input_signature}.npz"


def _read_cache(path: Path, row_count: int, index: pd.Index) -> pd.DataFrame | None:
    if not path.exists():
        return None

    with np.load(path, allow_pickle=False) as cached:
        if int(cached["feature_version"]) != FEATURE_VERSION:
            raise ValueError(f"cached feature version does not match: {path}")
        if int(cached["row_count"]) != row_count:
            raise ValueError(f"cached feature row count does not match: {path}")
        features = {column: cached[column] for column in FEATURE_COLUMNS}
    return pd.DataFrame(features, index=index)


def _write_cache(path: Path, features: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, suffix=".npz", delete=False
    ) as temporary_file:
        temporary_path = Path(temporary_file.name)
    try:
        np.savez(
            temporary_path,
            feature_version=np.array(FEATURE_VERSION),
            row_count=np.array(len(features)),
            **{column: features[column].to_numpy() for column in FEATURE_COLUMNS},
        )
        os.replace(temporary_path, path)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def build_features(
    transactions: pd.DataFrame,
    split_name: str,
    cache_dir: str | Path,
) -> pd.DataFrame:
    """Build and cache strictly prior-only transaction features."""
    validated = _validate_transactions(transactions)
    cache_path = _cache_path(Path(cache_dir), split_name, _input_signature(validated))
    cached_features = _read_cache(cache_path, len(validated), transactions.index)
    if cached_features is not None:
        return cached_features

    if validated.empty:
        result = pd.DataFrame(
            {
                column: np.array([], dtype="int64" if "count" in column else "float64")
                for column in FEATURE_COLUMNS
            },
            index=transactions.index,
        )
        _write_cache(cache_path, result)
        return result

    features = {
        **_count_features(validated, "sender_account"),
        **_count_features(validated, "receiver_account"),
        "receiver_pass_through_ratio_2h": _pass_through_feature(validated),
        "sender_seconds_since_previous": _sender_elapsed_seconds(validated),
    }
    result = pd.DataFrame(features, index=transactions.index).loc[:, FEATURE_COLUMNS]
    if np.isinf(result.to_numpy(dtype="float64")).any():
        raise ValueError("computed feature values must not contain infinity")
    _write_cache(cache_path, result)
    return result
