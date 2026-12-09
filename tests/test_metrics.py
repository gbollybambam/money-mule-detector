import math

import pytest

from mule_detector.metrics import (
    pr_auc,
    precision_at_alert_rate,
    recall_at_alert_rate,
)


def test_pr_auc_matches_hand_calculation_for_small_example():
    y_true = [0, 1, 1, 0]
    y_score = [0.9, 0.8, 0.7, 0.1]

    result = pr_auc(y_true, y_score)

    assert result == pytest.approx(7 / 12)


def test_recall_matches_hand_calculation_at_alert_rate():
    y_true = [0, 1, 1, 0]
    y_score = [0.9, 0.8, 0.7, 0.1]

    result = recall_at_alert_rate(y_true, y_score, alert_rate=0.5)

    assert result == pytest.approx(0.5)


def test_precision_matches_hand_calculation_at_alert_rate():
    y_true = [0, 1, 1, 0]
    y_score = [0.9, 0.8, 0.7, 0.1]

    result = precision_at_alert_rate(y_true, y_score, alert_rate=0.5)

    assert result == pytest.approx(0.5)


def test_alert_count_is_floored_for_fractional_alert_budget():
    y_true = [1, 0, 1, 0, 1]
    y_score = [0.9, 0.8, 0.7, 0.6, 0.5]

    result = precision_at_alert_rate(y_true, y_score, alert_rate=0.49)

    assert result == pytest.approx(0.5)


def test_cutoff_ties_preserve_original_input_order():
    y_true = [1, 0, 1, 0]
    y_score = [0.9, 0.8, 0.8, 0.1]

    result = precision_at_alert_rate(y_true, y_score, alert_rate=0.5)

    assert result == pytest.approx(0.5)


def test_metrics_handle_no_positive_labels():
    y_true = [0, 0, 0]
    y_score = [0.9, 0.5, 0.1]

    assert math.isnan(pr_auc(y_true, y_score))
    assert math.isnan(recall_at_alert_rate(y_true, y_score, alert_rate=0.5))
    assert precision_at_alert_rate(y_true, y_score, alert_rate=0.5) == 0


def test_precision_is_nan_when_floored_alert_count_is_zero():
    y_true = [1, 0, 0]
    y_score = [0.9, 0.5, 0.1]

    result = precision_at_alert_rate(y_true, y_score, alert_rate=0.1)

    assert math.isnan(result)


def test_empty_metrics_are_nan_when_no_rows_are_available():
    y_true = []
    y_score = []

    assert math.isnan(pr_auc(y_true, y_score))
    assert math.isnan(recall_at_alert_rate(y_true, y_score, alert_rate=1))
    assert math.isnan(precision_at_alert_rate(y_true, y_score, alert_rate=1))


def test_metrics_work_for_single_positive_row_at_full_alert_rate():
    y_true = [1]
    y_score = [0.7]

    assert pr_auc(y_true, y_score) == 1
    assert recall_at_alert_rate(y_true, y_score, alert_rate=1) == 1
    assert precision_at_alert_rate(y_true, y_score, alert_rate=1) == 1


def test_pr_auc_is_prevalence_when_all_scores_are_tied():
    y_true = [1, 0, 0, 1]
    y_score = [0.5, 0.5, 0.5, 0.5]

    result = pr_auc(y_true, y_score)

    assert result == pytest.approx(0.5)
