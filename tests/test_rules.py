import pandas as pd
import pytest

from mule_detector.rules import RulesScorer, fit_thresholds


def _transactions(rows):
    return pd.DataFrame(rows)


def test_sender_count_24h_includes_exact_boundary_and_excludes_same_timestamp():
    base = pd.Timestamp("2024-01-01 00:00:00")
    transactions = _transactions(
        [
            {
                "timestamp": base - pd.Timedelta(hours=24),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": base - pd.Timedelta(hours=1),
                "sender_account": "B",
                "receiver_account": "X",
            },
            {"timestamp": base, "sender_account": "A", "receiver_account": "X"},
        ]
    )

    sender_threshold, receiver_threshold = fit_thresholds(transactions, percentile=95.0)
    scorer = RulesScorer(sender_threshold, receiver_threshold)

    scored = scorer.score(transactions)

    assert scored[-1].score == 1.0


def test_rule_counts_transactions_not_distinct_counterparties():
    base = pd.Timestamp("2024-01-01")
    transactions = _transactions(
        [
            {"timestamp": base, "sender_account": "A", "receiver_account": "X"},
            {
                "timestamp": base + pd.Timedelta(hours=1),
                "sender_account": "A",
                "receiver_account": "Y",
            },
            {
                "timestamp": base + pd.Timedelta(hours=2),
                "sender_account": "A",
                "receiver_account": "Z",
            },
        ]
    )
    scorer = RulesScorer(sender_threshold=2.0, receiver_threshold=99.0)

    scored = scorer.score(transactions)

    assert scored[-1].score == 0.5


def test_rule_fires_when_count_equals_threshold():
    transactions = _transactions(
        [
            {
                "timestamp": pd.Timestamp("2024-01-01"),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": pd.Timestamp("2024-01-01 01:00"),
                "sender_account": "A",
                "receiver_account": "Y",
            },
        ]
    )
    scorer = RulesScorer(sender_threshold=1.0, receiver_threshold=99.0)

    scored = scorer.score(transactions)

    assert scored[-1].score == 0.5


def test_rules_scorer_returns_continuous_normalized_scores():
    base = pd.Timestamp("2024-01-01")
    transactions = _transactions(
        [
            {
                "timestamp": base + pd.Timedelta(hours=hour),
                "sender_account": "A",
                "receiver_account": f"X{hour}",
            }
            for hour in range(4)
        ]
    )
    scorer = RulesScorer(sender_threshold=4.0, receiver_threshold=99.0)

    scored = scorer.score(transactions)

    assert [item.score for item in scored] == [0.0, 0.125, 0.25, 0.375]


def test_rules_scorer_handles_zero_thresholds():
    transactions = _transactions(
        [
            {
                "timestamp": pd.Timestamp("2024-01-01"),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": pd.Timestamp("2024-01-01 01:00"),
                "sender_account": "A",
                "receiver_account": "X",
            },
        ]
    )
    scorer = RulesScorer(sender_threshold=0.0, receiver_threshold=0.0)

    scored = scorer.score(transactions)

    assert scored[0].score == 0.0
    assert scored[1].score == 1.0


def test_future_invariance_adding_later_rows_does_not_change_earlier_counts():
    earlier = pd.Timestamp("2024-01-01")
    transactions = _transactions(
        [
            {"timestamp": earlier, "sender_account": "A", "receiver_account": "X"},
            {
                "timestamp": earlier + pd.Timedelta(hours=1),
                "sender_account": "A",
                "receiver_account": "X",
            },
        ]
    )
    later = pd.concat(
        [
            transactions,
            _transactions(
                [
                    {
                        "timestamp": earlier + pd.Timedelta(hours=10),
                        "sender_account": "A",
                        "receiver_account": "Z",
                    },
                    {
                        "timestamp": earlier + pd.Timedelta(hours=11),
                        "sender_account": "B",
                        "receiver_account": "X",
                    },
                ]
            ),
        ],
        ignore_index=True,
    )

    scorer = RulesScorer(sender_threshold=1.0, receiver_threshold=1.0)
    before = scorer.score(transactions)
    after = scorer.score(later)

    assert before[0].score == after[0].score
    assert before[1].score == after[1].score


def test_future_invariance_same_timestamp_rows_do_not_count():
    timestamp = pd.Timestamp("2024-01-01")
    transactions = _transactions(
        [
            {"timestamp": timestamp, "sender_account": "A", "receiver_account": "X"},
            {"timestamp": timestamp, "sender_account": "A", "receiver_account": "X"},
            {"timestamp": timestamp, "sender_account": "A", "receiver_account": "X"},
        ]
    )

    scored = RulesScorer(sender_threshold=1.0, receiver_threshold=1.0).score(transactions)

    assert [item.score for item in scored] == [0.0, 0.0, 0.0]


def test_cross_account_isolation():
    base = pd.Timestamp("2024-01-01")
    transactions = _transactions(
        [
            {"timestamp": base, "sender_account": "A", "receiver_account": "X"},
            {
                "timestamp": base + pd.Timedelta(hours=1),
                "sender_account": "B",
                "receiver_account": "Y",
            },
            {
                "timestamp": base + pd.Timedelta(hours=2),
                "sender_account": "A",
                "receiver_account": "X",
            },
        ]
    )

    scored = RulesScorer(sender_threshold=1.0, receiver_threshold=1.0).score(transactions)

    assert scored[-1].score == 1.0


def test_unsorted_input_preserves_original_row_positions():
    transactions = _transactions(
        [
            {
                "timestamp": pd.Timestamp("2024-01-01 02:00"),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": pd.Timestamp("2024-01-01"),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": pd.Timestamp("2024-01-01 01:00"),
                "sender_account": "A",
                "receiver_account": "X",
            },
        ]
    )

    scored = RulesScorer(sender_threshold=1.0, receiver_threshold=1.0).score(transactions)

    assert [item.row_index for item in scored] == [0, 1, 2]
    assert [item.score for item in scored] == [1.0, 0.0, 1.0]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("timestamp", pd.NaT),
        ("sender_account", None),
        ("receiver_account", None),
    ],
)
def test_null_values_raise_value_error(column, value):
    transactions = _transactions(
        [
            {
                "timestamp": pd.Timestamp("2024-01-01"),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": pd.Timestamp("2024-01-01 01:00"),
                "sender_account": "B",
                "receiver_account": "Y",
            },
        ]
    )
    transactions.loc[1, column] = value

    with pytest.raises(ValueError, match="must not contain null"):
        RulesScorer(sender_threshold=1.0, receiver_threshold=1.0).score(transactions)


def test_empty_input_returns_empty_scores():
    transactions = _transactions(
        {
            "timestamp": pd.Series(dtype="datetime64[ns]"),
            "sender_account": pd.Series(dtype="object"),
            "receiver_account": pd.Series(dtype="object"),
        }
    )

    assert RulesScorer(sender_threshold=1.0, receiver_threshold=1.0).score(transactions) == []


@pytest.mark.parametrize("train", [None, pd.DataFrame()])
def test_empty_or_invalid_train_split_raises_value_error(train):
    with pytest.raises(ValueError):
        fit_thresholds(train, percentile=95.0)


def test_fit_thresholds_uses_only_train_split():
    train = _transactions(
        [
            {
                "timestamp": pd.Timestamp("2024-01-01"),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": pd.Timestamp("2024-01-01 01:00"),
                "sender_account": "A",
                "receiver_account": "X",
            },
            {
                "timestamp": pd.Timestamp("2024-01-01 02:00"),
                "sender_account": "B",
                "receiver_account": "Y",
            },
        ]
    )

    sender_threshold, receiver_threshold = fit_thresholds(train, percentile=95.0)

    assert sender_threshold == pytest.approx(0.9)
    assert receiver_threshold == pytest.approx(0.9)
