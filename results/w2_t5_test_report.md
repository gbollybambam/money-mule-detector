# W2-T5 one-shot test evaluation

## Setup

- The W2-T4 gate was overridden by the owner for the two-column model only.
- Model: `HistGradientBoostingClassifier`, W2-T3 selected configuration index 2.
- Inputs: `amount_paid`, `payment_format` only; no window features.
- Settings: max_iter=200, learning_rate=0.05, max_leaf_nodes=63, min_samples_leaf=100, l2_regularization=5.0, categorical_features=from_dtype, class_weight=balanced, early_stopping=False.
- Fit data: train split only; validation was not used for fitting or selection.
- Seeds: 42, 43, 44.
- Each seed is reported separately; no ensemble or target-based adjustment.
- This test split was evaluated once; reported values are compared as measured.

## Test metrics

| Seed | Prevalence | PR-AUC | PR-AUC lift | Recall @ 0.1% | Recall lift | Recall @ 0.5% | Recall lift |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 42 | 0.001769460 | 0.041478792 | 23.441495626 | 0.040066778 | 40.066777963 | 0.184752365 | 36.950473011 |
| 43 | 0.001769460 | 0.039521295 | 22.335227907 | 0.033388982 | 33.388981636 | 0.190317195 | 38.063439065 |
| 44 | 0.001769460 | 0.040532156 | 22.906510137 | 0.035058431 | 35.058430718 | 0.191430161 | 38.286032276 |

## Locked-target comparison

| Seed | Metric | Measured | Locked target | Result |
| ---: | --- | ---: | ---: | --- |
| 42 | `pr_auc` | 0.041478792 | 0.025000000 | Met |
| 42 | `recall_at_0_1_percent_alert_rate` | 0.040066778 | 0.055000000 | Missed |
| 42 | `recall_at_0_5_percent_alert_rate` | 0.184752365 | 0.200000000 | Missed |
| 43 | `pr_auc` | 0.039521295 | 0.025000000 | Met |
| 43 | `recall_at_0_1_percent_alert_rate` | 0.033388982 | 0.055000000 | Missed |
| 43 | `recall_at_0_5_percent_alert_rate` | 0.190317195 | 0.200000000 | Missed |
| 44 | `pr_auc` | 0.040532156 | 0.025000000 | Met |
| 44 | `recall_at_0_1_percent_alert_rate` | 0.035058431 | 0.055000000 | Missed |
| 44 | `recall_at_0_5_percent_alert_rate` | 0.191430161 | 0.200000000 | Missed |

## v0.2.0 local tag/release preflight

- Tag created by this run: no.
- GitHub Actions tag automation: none.
- Before tagging, review this report and commit the evaluation code, frozen model settings, and report.
- Locally confirm the intended branch and a clean worktree, and confirm `v0.2.0` is not already present.
- After review, create the annotated tag manually with `git tag -a v0.2.0 -m "Release v0.2.0"`.
