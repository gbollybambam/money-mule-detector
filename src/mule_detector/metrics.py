import math
from collections.abc import Iterable


def _prepare_inputs(
    y_true: Iterable[int], y_score: Iterable[float]
) -> tuple[tuple[int, ...], tuple[float, ...]]:
    labels = tuple(y_true)
    scores = tuple(y_score)

    if len(labels) != len(scores):
        raise ValueError("y_true and y_score must have the same length")
    if any(label not in (0, 1) for label in labels):
        raise ValueError("y_true must contain only binary labels 0 and 1")
    try:
        are_scores_finite = all(math.isfinite(score) for score in scores)
    except TypeError as error:
        raise ValueError("y_score must contain finite numeric values") from error
    if not are_scores_finite:
        raise ValueError("y_score must contain finite numeric values")

    return labels, scores


def _alert_count(row_count: int, alert_rate: float) -> int:
    try:
        is_valid_alert_rate = math.isfinite(alert_rate) and 0 <= alert_rate <= 1
    except TypeError:
        is_valid_alert_rate = False
    if not is_valid_alert_rate:
        raise ValueError("alert_rate must be a finite number between 0 and 1")

    return math.floor(row_count * alert_rate)


def pr_auc(y_true: Iterable[int], y_score: Iterable[float]) -> float:
    """Calculate average precision from binary labels and prediction scores."""
    labels, scores = _prepare_inputs(y_true, y_score)
    positive_count = sum(label == 1 for label in labels)
    if positive_count == 0:
        return math.nan

    sorted_indices = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)
    true_positive_count = 0
    observed_count = 0
    average_precision = 0.0
    previous_recall = 0.0
    position = 0

    while position < len(sorted_indices):
        threshold_score = scores[sorted_indices[position]]
        while (
            position < len(sorted_indices) and scores[sorted_indices[position]] == threshold_score
        ):
            true_positive_count += labels[sorted_indices[position]] == 1
            observed_count += 1
            position += 1

        recall = true_positive_count / positive_count
        precision = true_positive_count / observed_count
        average_precision += (recall - previous_recall) * precision
        previous_recall = recall

    return average_precision


def recall_at_alert_rate(
    y_true: Iterable[int], y_score: Iterable[float], alert_rate: float
) -> float:
    """Calculate recall among the highest-scored rows within the alert budget."""
    labels, scores = _prepare_inputs(y_true, y_score)
    alert_count = _alert_count(len(labels), alert_rate)
    positive_count = sum(label == 1 for label in labels)
    if positive_count == 0:
        return math.nan

    alerted_indices = sorted(range(len(scores)), key=lambda index: -scores[index])[:alert_count]
    true_positive_count = sum(labels[index] == 1 for index in alerted_indices)

    return true_positive_count / positive_count


def precision_at_alert_rate(
    y_true: Iterable[int], y_score: Iterable[float], alert_rate: float
) -> float:
    """Calculate precision among the highest-scored rows within the alert budget."""
    labels, scores = _prepare_inputs(y_true, y_score)
    alert_count = _alert_count(len(labels), alert_rate)
    if alert_count == 0:
        return math.nan

    alerted_indices = sorted(range(len(scores)), key=lambda index: -scores[index])[:alert_count]
    true_positive_count = sum(labels[index] == 1 for index in alerted_indices)

    return true_positive_count / alert_count
