# W2-T4 validation ablation

## Setup

- Test labels and predictors were not loaded or scored; timestamps were scanned only to identify chronological split boundaries.
- Two-column inputs: `amount_paid`, `payment_format`.
- Augmented inputs: the two base columns plus `FEATURE_COLUMNS`.
- Seeds: 42, 43, 44.
- HistGradientBoosting settings: W2-T3 selected configuration index 2; max_iter=200, learning_rate=0.05, max_leaf_nodes=63, min_samples_leaf=100, l2_regularization=5.0; balanced class weights; early stopping disabled.
- Alert count: ceil(target rate × validation rows); cutoff ties are broken by stable validation row order.
- Permutation importance: validation PR-AUC drop; five repeats per feature and seed.

## Execution

- Cached features reused: True.
- Cache path: `.cache\features\features_v1_all_rows_f2eab7adb1234567.npz`.
- Cached feature prefix used: 4062781 of 5078345 rows.
- Total wall-clock time: 2611.19 seconds.
- Data preparation: 42.085 seconds.
- Model fitting and permutation importance: 2569.105 seconds.
- Peak process working set: 1634566144 bytes.

## Two Column

| Seed | Prevalence | PR-AUC | PR-AUC lift | Recall @ 0.1% | Recall lift | Recall @ 0.5% | Recall lift |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 42 | 0.001064 | 0.024018 | 22.564577 | 0.043478 | 43.478261 | 0.199815 | 39.962997 |
| 43 | 0.001064 | 0.023807 | 22.366353 | 0.045328 | 45.328400 | 0.191489 | 38.297872 |
| 44 | 0.001064 | 0.023338 | 21.925591 | 0.040703 | 40.703053 | 0.193340 | 38.667900 |

## Two Column Plus Features

| Seed | Prevalence | PR-AUC | PR-AUC lift | Recall @ 0.1% | Recall lift | Recall @ 0.5% | Recall lift |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 42 | 0.001064 | 0.020092 | 18.875548 | 0.037003 | 37.002775 | 0.164662 | 32.932470 |
| 43 | 0.001064 | 0.020274 | 19.047132 | 0.037003 | 37.002775 | 0.155412 | 31.082331 |
| 44 | 0.001064 | 0.020860 | 19.597360 | 0.030527 | 30.527290 | 0.172988 | 34.597595 |

## Paired validation PR-AUC gains

| Seed | Features model minus two-column model |
| ---: | ---: |
| 42 | -0.003927 |
| 43 | -0.003533 |
| 44 | -0.002478 |

- Mean paired gain: -0.003313.
- Seed-noise spread (larger model-specific max–min range): 0.000768.
- Clear-help rule: positive PR-AUC gain for all three seeds, or mean gain greater than seed-noise spread; additionally, mean recall must not decline at either alert rate.

## Permutation importance on validation

| Feature | Mean PR-AUC drop | Min–max across seeds | Standard deviation across seeds |
| --- | ---: | ---: | ---: |
| `sender_count_1h` | 0.000617 | -0.000306–0.001204 | 0.000661 |
| `sender_count_24h` | 0.000702 | 0.000419–0.000866 | 0.000201 |
| `receiver_count_1h` | 0.001292 | 0.000639–0.001925 | 0.000525 |
| `receiver_count_24h` | -0.000088 | -0.000220–-0.000008 | 0.000094 |
| `receiver_pass_through_ratio_2h` | 0.000866 | 0.000712–0.000971 | 0.000112 |
| `sender_seconds_since_previous` | 0.001038 | 0.000804–0.001319 | 0.000213 |

## Conclusion

Mean validation PR-AUC gain across three seeds: -0.003313.
The larger within-model seed range is 0.000768; the gain is not larger than that spread.
Per-seed PR-AUC gains are not positive for all three seeds.
Mean recall declines at one or both alert rates.
Conclusion: features do not clearly help on validation; test-split evaluation remains gated.

Test-split evaluation: NOT RUN (W2-T4 validation gate).
