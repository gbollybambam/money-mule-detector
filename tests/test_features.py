import pandas as pd
import pytest

from mule_detector.features import FEATURE_COLUMNS, build_features


def _transactions(rows):
    return pd.DataFrame(rows)


def _row(
    timestamp,
    sender,
    receiver,
    amount_paid=1.0,
    payment_currency="USD",
    amount_received=1.0,
    receiving_currency="USD",
):
    return {
        "timestamp": pd.Timestamp(timestamp),
        "sender_account": sender,
        "receiver_account": receiver,
        "amount_paid": amount_paid,
        "payment_currency": payment_currency,
        "amount_received": amount_received,
        "receiving_currency": receiving_currency,
    }


def test_window_counts_use_prior_rows_and_include_exact_lower_boundary(tmp_path):
    transactions = _transactions(
        [
            _row("2024-01-01 00:00", "A", "X"),
            _row("2024-01-01 00:59", "A", "X"),
            _row("2024-01-01 01:00", "A", "X"),
            _row("2024-01-01 01:00", "A", "X"),
            _row("2024-01-02 00:00", "A", "X"),
        ]
    )

    features = build_features(transactions, "boundary", tmp_path)

    assert features.loc[2, "sender_count_1h"] == 2
    assert features.loc[3, "sender_count_1h"] == 2
    assert features.loc[4, "sender_count_24h"] == 4
    assert features.loc[4, "receiver_count_24h"] == 4


def test_counts_preserve_original_row_order_for_unsorted_input(tmp_path):
    transactions = _transactions(
        [
            _row("2024-01-01 02:00", "A", "X"),
            _row("2024-01-01 00:00", "A", "X"),
            _row("2024-01-01 01:00", "A", "X"),
        ]
    )

    features = build_features(transactions, "unsorted", tmp_path)

    assert features["sender_count_1h"].tolist() == [1, 0, 1]


@pytest.mark.parametrize("feature", FEATURE_COLUMNS)
def test_each_feature_is_future_invariant(feature, tmp_path):
    earlier = pd.Timestamp("2024-01-01")
    transactions = _transactions(
        [
            _row(earlier, "A", "R", amount_paid=5, amount_received=4),
            _row(earlier + pd.Timedelta(hours=1), "R", "B", amount_paid=2),
            _row(
                earlier + pd.Timedelta(hours=2),
                "C",
                "R",
                amount_paid=3,
                amount_received=3,
            ),
        ]
    )
    later = pd.concat(
        [
            transactions,
            _transactions(
                [
                    _row(
                        earlier + pd.Timedelta(hours=10),
                        "A",
                        "R",
                        amount_paid=100,
                        amount_received=100,
                    ),
                    _row(
                        earlier + pd.Timedelta(hours=11),
                        "R",
                        "B",
                        amount_paid=200,
                        amount_received=200,
                    ),
                ]
            ),
        ],
        ignore_index=True,
    )

    before = build_features(transactions, "future-before", tmp_path)
    after = build_features(later, "future-after", tmp_path)

    pd.testing.assert_series_equal(
        before[feature].reset_index(drop=True),
        after.loc[: len(transactions) - 1, feature].reset_index(drop=True),
    )


def test_pass_through_uses_prior_receipts_and_payments_in_matching_currency(tmp_path):
    transactions = _transactions(
        [
            _row(
                "2024-01-01 00:00",
                "A",
                "R",
                amount_paid=6,
                payment_currency="USD",
                amount_received=5,
                receiving_currency="USD",
            ),
            _row(
                "2024-01-01 00:30",
                "R",
                "B",
                amount_paid=4,
                payment_currency="USD",
                amount_received=4,
                receiving_currency="USD",
            ),
            _row(
                "2024-01-01 00:45",
                "C",
                "R",
                amount_paid=3,
                payment_currency="EUR",
                amount_received=3,
                receiving_currency="USD",
            ),
        ]
    )

    features = build_features(transactions, "currency", tmp_path)

    assert features.loc[2, "receiver_pass_through_ratio_2h"] == pytest.approx(4 / 5)


def test_pass_through_excludes_transactions_at_the_same_timestamp(tmp_path):
    timestamp = "2024-01-01 01:00"
    transactions = _transactions(
        [
            _row("2024-01-01 00:00", "A", "R", amount_received=10),
            _row(timestamp, "R", "B", amount_paid=10),
            _row(timestamp, "C", "R", amount_received=20),
        ]
    )

    features = build_features(transactions, "same-time-pass-through", tmp_path)

    assert features.loc[2, "receiver_pass_through_ratio_2h"] == 0.0


def test_time_since_previous_uses_prior_distinct_sender_timestamp(tmp_path):
    transactions = _transactions(
        [
            _row("2024-01-01 00:00", "A", "X"),
            _row("2024-01-01 01:00", "A", "Y"),
            _row("2024-01-01 01:00", "A", "Z"),
        ]
    )

    features = build_features(transactions, "sender-time", tmp_path)

    assert pd.isna(features.loc[0, "sender_seconds_since_previous"])
    assert features["sender_seconds_since_previous"].iloc[1:].tolist() == [3600, 3600]


def test_missing_values_follow_decided_rule(tmp_path):
    transactions = _transactions(
        [
            _row("2024-01-01 00:00", "A", "X"),
            _row("2024-01-01 00:01", "B", "Y"),
        ]
    )

    features = build_features(transactions, "missing", tmp_path)

    assert features.loc[0, "sender_count_1h"] == 0
    assert pd.isna(features.loc[0, "sender_seconds_since_previous"])
    assert pd.isna(features.loc[0, "receiver_pass_through_ratio_2h"])


def test_feature_cache_round_trip_is_split_specific(tmp_path):
    transactions = _transactions(
        [
            _row("2024-01-01 00:00", "A", "X"),
            _row("2024-01-01 01:00", "A", "X"),
        ]
    )

    first = build_features(transactions, "train", tmp_path)
    cached = build_features(transactions, "train", tmp_path)
    validation = build_features(transactions, "validation", tmp_path)

    pd.testing.assert_frame_equal(first, cached)
    pd.testing.assert_frame_equal(first, validation)
    assert len(list(tmp_path.glob("*.npz"))) == 2


def test_feature_cache_does_not_reuse_values_for_changed_transactions(tmp_path):
    original = _transactions(
        [
            _row("2024-01-01 00:00", "A", "X"),
            _row("2024-01-01 01:00", "A", "X"),
        ]
    )
    changed = _transactions(
        [
            _row("2024-01-01 00:00", "A", "X"),
            _row("2024-01-01 01:00", "B", "X"),
        ]
    )

    original_features = build_features(original, "same-split", tmp_path)
    changed_features = build_features(changed, "same-split", tmp_path)

    assert original_features.loc[1, "sender_count_24h"] == 1
    assert changed_features.loc[1, "sender_count_24h"] == 0


def test_empty_transactions_return_empty_feature_frame(tmp_path):
    transactions = pd.DataFrame(
        {
            "timestamp": pd.Series(dtype="datetime64[ns]"),
            "sender_account": pd.Series(dtype="object"),
            "receiver_account": pd.Series(dtype="object"),
            "amount_paid": pd.Series(dtype="float64"),
            "payment_currency": pd.Series(dtype="object"),
            "amount_received": pd.Series(dtype="float64"),
            "receiving_currency": pd.Series(dtype="object"),
        }
    )

    features = build_features(transactions, "empty", tmp_path)

    assert list(features.columns) == list(FEATURE_COLUMNS)
    assert features.empty
