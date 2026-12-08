import pandas as pd
from pandas.api.types import is_datetime64_any_dtype

from mule_detector.data import load_transactions, split_by_time

CSV_HEADER = (
    "Timestamp,From Bank,Account,To Bank,Account,Amount Received,"
    "Receiving Currency,Amount Paid,Payment Currency,Payment Format,Is Laundering\n"
)


def _write_transactions_csv(path, rows):
    path.write_text(CSV_HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def _transactions_with_unique_timestamps():
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2022-01-01", periods=10),
            "transaction_id": range(10),
        }
    )


def test_load_transactions_normalizes_columns_and_distinguishes_accounts(tmp_path):
    path = _write_transactions_csv(
        tmp_path / "transactions.csv",
        [
            "2022-01-02 00:00:00,001,0001,002,0002,12.5,USD,12.5,USD,Wire,0",
            "2022-01-01 00:00:00,003,0003,004,0004,20,EUR,20,EUR,ACH,1",
        ],
    )

    transactions = load_transactions(path)

    assert transactions.columns.tolist() == [
        "timestamp",
        "from_bank",
        "from_account",
        "to_bank",
        "to_account",
        "amount_received",
        "receiving_currency",
        "amount_paid",
        "payment_currency",
        "payment_format",
        "is_laundering",
    ]
    assert transactions.loc[0, "from_account"] == "0003"
    assert transactions.loc[0, "to_account"] == "0004"
    assert is_datetime64_any_dtype(transactions["timestamp"])
    assert transactions["from_account"].dtype == "string"
    assert transactions["amount_received"].dtype == "float64"
    assert transactions["is_laundering"].dtype == "boolean"


def test_load_transactions_sorts_rows_by_timestamp(tmp_path):
    path = _write_transactions_csv(
        tmp_path / "transactions.csv",
        [
            "2022-01-02 00:00:00,001,0001,002,0002,12.5,USD,12.5,USD,Wire,0",
            "2022-01-01 00:00:00,003,0003,004,0004,20,EUR,20,EUR,ACH,1",
        ],
    )

    transactions = load_transactions(path)

    assert transactions["timestamp"].is_monotonic_increasing


def test_split_by_time_partitions_all_rows_once():
    transactions = _transactions_with_unique_timestamps()

    splits = split_by_time(transactions)

    assert set(splits) == {"train", "validation", "test"}
    assert [len(splits[name]) for name in ("train", "validation", "test")] == [6, 2, 2]
    assert (
        pd.concat(splits.values())["transaction_id"].sort_values().tolist()
        == transactions["transaction_id"].tolist()
    )


def test_split_by_time_orders_timestamps_across_boundaries():
    splits = split_by_time(_transactions_with_unique_timestamps())

    assert splits["train"]["timestamp"].max() < splits["validation"]["timestamp"].min()
    assert splits["validation"]["timestamp"].max() < splits["test"]["timestamp"].min()


def test_split_by_time_keeps_boundary_ties_in_earlier_split():
    transactions = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                [
                    "2022-01-01",
                    "2022-01-02",
                    "2022-01-03",
                    "2022-01-04",
                    "2022-01-05",
                    "2022-01-06",
                    "2022-01-06",
                    "2022-01-07",
                    "2022-01-08",
                    "2022-01-09",
                ]
            ),
            "transaction_id": range(10),
        }
    )

    splits = split_by_time(transactions)

    assert splits["train"]["transaction_id"].tolist() == list(range(7))
    assert splits["validation"]["timestamp"].tolist() == [pd.Timestamp("2022-01-07")]
    assert splits["test"]["transaction_id"].tolist() == [8, 9]


def test_split_by_time_returns_empty_splits_for_empty_input():
    transactions = pd.DataFrame({"timestamp": pd.Series(dtype="datetime64[ns]")})

    splits = split_by_time(transactions)

    assert set(splits) == {"train", "validation", "test"}
    assert all(split.empty for split in splits.values())


def test_split_by_time_preserves_a_single_row():
    transactions = pd.DataFrame(
        {"timestamp": pd.to_datetime(["2022-01-01"]), "transaction_id": [42]}
    )

    splits = split_by_time(transactions)

    assert pd.concat(splits.values())["transaction_id"].tolist() == [42]


def test_split_by_time_keeps_all_equal_timestamps_together():
    transactions = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2022-01-01"] * 10),
            "transaction_id": range(10),
        }
    )

    splits = split_by_time(transactions)

    assert splits["train"]["transaction_id"].tolist() == list(range(10))
    assert splits["validation"].empty
    assert splits["test"].empty
