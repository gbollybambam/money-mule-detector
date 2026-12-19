# Week 2 Engineering Note — Money Mule Detector

## 1. Context & Problem Scope
W2-T0 updates the Week 1 baseline report with per-split prevalence and lift, replaces the three-level volume-rule score with a graded score, and measures the `Scorer` contract on one million rows.

- **Evaluation boundary:** Baseline calculations use only the supplied `train` and `validation` split inputs. The sealed `test` split was not evaluated.
- **Data boundary:** The source CSV was loaded through the existing transaction loader and chronological splitter. Only train and validation were evaluated; no test metrics were computed or reported. The raw file was not edited, copied, or committed.

## 2. Architecture & Key Design Choices

### Continuous Volume-Rules Score
- **Code & tests:** [`src/mule_detector/rules.py`](../src/mule_detector/rules.py), [`tests/test_rules.py`](../tests/test_rules.py).
- **Count mapping:** Each sender and receiver count is divided by its train-fitted threshold and capped at `1.0`; the two components are averaged.
- **Zero threshold:** A zero count maps to `0.0`; a positive count maps to `1.0`.
- **Time boundary:** Existing prior-only 24-hour counts remain unchanged: the exact `T - 24h` boundary is included, while same-time and future rows are excluded.

### Baseline Metrics
- **Code, tests & artifact:** [`src/mule_detector/baseline.py`](../src/mule_detector/baseline.py), [`tests/test_baseline.py`](../tests/test_baseline.py), and [`results/baseline_t5.json`](../results/baseline_t5.json).
- **Per-split metrics:** The evaluator derives prevalence from each split's labels and reports PR-AUC lift (`PR-AUC / prevalence`) and recall lift (`recall / alert rate`) alongside PR-AUC and recalls at 0.1% and 0.5% alert rates.
- **Undefined values:** Zero-positive splits retain zero prevalence; undefined PR-AUC, recall, and lift serialize as JSON `null`.
- **Artifact status:** [`results/baseline_t5.json`](../results/baseline_t5.json) was regenerated from the actual train and validation splits and contains no test results.

## 3. Baseline Snapshot (Train & Validation Only)

The rules rows below use the continuous count score. Lift values are ratios to the split prevalence (PR-AUC) or alert rate (recall).

| Baseline | Split | Prevalence | PR-AUC | PR-AUC Lift | Recall @ 0.1% | Recall Lift @ 0.1% | Recall @ 0.5% | Recall Lift @ 0.5% |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Rules (continuous) | Train | `0.075446%` | `0.000912` | `1.209x` | `0.174%` | `1.740x` | `1.174%` | `2.349x` |
| Rules (continuous) | Validation | `0.106443%` | `0.001021` | `0.959x` | `0.093%` | `0.925x` | `0.278%` | `0.555x` |
| Two-column model | Train | `0.075446%` | `0.013365` | `17.714x` | `3.045%` | `30.448x` | `13.571%` | `27.142x` |
| Two-column model | Validation | `0.106443%` | `0.023453` | `22.033x` | `4.903%` | `49.029x` | `18.039%` | `36.078x` |

**Three-line validation verdict:**
1. Continuous volume rules reached PR-AUC `0.001021` (`0.959x` prevalence) on validation.
2. Recall lift was `0.925x` at 0.1% alerts and `0.555x` at 0.5% alerts, both below random.
3. **Volume rules carry no signal here, so they are not a bar.**

## 4. Scale & Verification
- **1M-row timing:** `run_scorer(RulesScorer(100.0, 100.0), transactions)` scored and contract-validated 1,000,000 generated rows in `29.427` seconds. The input used one-second timestamps and 1,000 reusable account identifiers; input construction was outside the timed interval.
- **Real split timing:** Loading and splitting took `30.468` seconds; evaluating the 3,047,216-row train split and 1,015,565-row validation split took `833.499` seconds. The evaluation included the continuous rules scorer and two-column model; test rows were not evaluated.
- **W2-T1 actual-data 1M-row timing:** `RulesScorer(100.0, 100.0).score` processed the first 1,000,000 rows of `data/HI-Small_Trans.csv` in `196.569` seconds. Input loading and account-key construction were outside the timed interval. Peak process RSS was `741,466,112` bytes (about `707 MiB`), measured with Windows `GetProcessMemoryInfo`; this high-water mark includes Python startup, input preparation, and scoring, not just the timed scoring section.
- **W2-T1 5M-row run:** Not run. The available physical memory was about `0.96 GiB` before the 1M run, and the measured 1M peak was about `707 MiB`; scaling the complete workload to 5M was judged impractical in this environment. A simple 5x extrapolation would be about `16.4 minutes` and `3.45 GiB` peak RSS, but these are estimates, not measured results.
- **W2-T2 full-data feature build:** Built all `5,078,345` transaction rows from `data/HI-Small_Trans.csv`; no labels were loaded and no scoring or evaluation was run. End-to-end time, including CSV loading and input preparation, was `967.640` seconds (`16m 7.640s`); feature computation and cache writing took `938.800` seconds. Peak process working set was approximately `3,998 MiB` (`3.90 GiB`), captured from the Windows process peak-working-set counter. The peak is process RSS and includes Python startup, CSV loading, and feature construction.
- **Feature cache:** Generated `.cache/features/features_v1_all_rows_f2eab7adb1234567.npz` (`243,762,752` bytes). It contains all six feature arrays, each with `5,078,345` rows, and version `1`. Parquet engines were unavailable, so the agreed `.npz` fallback was used. `.cache/features/` is ignored by `.gitignore`; the raw CSV and cache are not tracked.
- **Tests:** `pytest -q` passed; `ruff check .` passed; `ruff format --check .` passed.
- **Focused cases:** Per-split metrics and lifts, continuous rules scoring on validation, zero-positive serialization, expanded JSON output, graded rule scores, and the zero-threshold fallback.

## 5. W2-T3 Gradient Boosting Scorer
- **Model, tests & tuning log:** [`src/mule_detector/scorer.py`](../src/mule_detector/scorer.py), [`tests/test_scorer.py`](../tests/test_scorer.py), and [`results/w2_t3_hgb_tuning.json`](../results/w2_t3_hgb_tuning.json).
- **Settings:** `HistGradientBoostingClassifier`, native categorical handling for payment format and currency, unseen values treated as missing, `class_weight="balanced"`, `early_stopping=False`, random seed `42`, and binary labels with `1` positive. Candidates were selected by validation average precision.
- **Train and validation:** 3,047,216 train rows (2,299 positive) and 1,015,565 validation rows (1,081 positive). The 60/20 boundary kept timestamp ties together.
- **Validation tuning:**

  | Configuration | `max_iter` | `learning_rate` | `max_leaf_nodes` | `min_samples_leaf` | `l2_regularization` | Validation average precision |
  | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
  | 1 | 100 | 0.1 | 31 | 20 | 0.0 | `0.041416` |
  | 2 | 150 | 0.05 | 31 | 50 | 1.0 | `0.041071` |
  | 3 (highest validation AP) | 200 | 0.05 | 63 | 100 | 5.0 | `0.043174` |

- **Runtime and memory:** Tuning took `367.204` seconds; total run wall time was `397.933` seconds. Peak process RSS was `1.158 GiB`.
- **Data boundary:** Reused the v1 feature cache, matching its version and row count. The CSV timestamp column was scanned across the file to locate the tie-safe time boundary because source rows are not timestamp-sorted. Test features, labels, and predictions were not loaded or evaluated; the full cache input signature was not recomputed.
- **Verification:** `pytest -q`, `ruff check .`, and `ruff format --check .` passed.

## 6. W2-T4 Validation Ablation
- **Code, tests & report:** [`src/mule_detector/ablation.py`](../src/mule_detector/ablation.py), [`tests/test_ablation.py`](../tests/test_ablation.py), and [`results/w2_t4_ablation_report.md`](../results/w2_t4_ablation_report.md). The report contains all required per-seed metrics, lifts, paired gains, recall guard, and permutation-importance summaries.
- **Comparison:** The two-column model uses `amount_paid` and `payment_format`; the augmented model adds all six `FEATURE_COLUMNS`. Both used frozen W2-T3 configuration 2, balanced class weights, early stopping disabled, and seeds 42, 43, and 44. Permutation importance used validation PR-AUC and five repeats per feature and seed.
- **Per-seed validation metrics:**

  | Model | Seed | Prevalence | PR-AUC | PR-AUC lift | Recall @ 0.1% | Recall lift | Recall @ 0.5% | Recall lift |
  | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
  | Two-column | 42 | `0.001064` | `0.024018` | `22.564577` | `0.043478` | `43.478261` | `0.199815` | `39.962997` |
  | Two-column | 43 | `0.001064` | `0.023807` | `22.366353` | `0.045328` | `45.328400` | `0.191489` | `38.297872` |
  | Two-column | 44 | `0.001064` | `0.023338` | `21.925591` | `0.040703` | `40.703053` | `0.193340` | `38.667900` |
  | Two-column plus features | 42 | `0.001064` | `0.020092` | `18.875548` | `0.037003` | `37.002775` | `0.164662` | `32.932470` |
  | Two-column plus features | 43 | `0.001064` | `0.020274` | `19.047132` | `0.037003` | `37.002775` | `0.155412` | `31.082331` |
  | Two-column plus features | 44 | `0.001064` | `0.020860` | `19.597360` | `0.030527` | `30.527290` | `0.172988` | `34.597595` |
- **Validation PR-AUC:** Two-column scores for seeds 42/43/44 were `0.024018`, `0.023807`, and `0.023338`. Adding features gave `0.020092`, `0.020274`, and `0.020860`; paired gains were `-0.003927`, `-0.003533`, and `-0.002478`.
- **Alert selection:** Alert counts used the ceiling of the target rate times validation rows; cutoff ties were broken by stable validation row order.
- **Noise and recall guard:** Mean paired PR-AUC gain was `-0.003313`, versus a larger within-model seed range of `0.000768`. Gains were negative for all three seeds. Mean recall also declined at both alert budgets, so the recall guard failed.
- **Permutation importance:** Mean validation PR-AUC drops across seeds were `0.000617` (sender count 1h), `0.000702` (sender count 24h), `0.001292` (receiver count 1h), `-0.000088` (receiver count 24h), `0.000866` (receiver pass-through ratio 2h), and `0.001038` (sender seconds since previous). The report gives each feature's range and standard deviation.
- **Conclusion and gate:** The six added features do not clearly help beyond the two shortcut columns on validation, so the W2-T4 gate initially withheld test evaluation. The owner later overrode that gate for the two-column model only; the one-shot result is in [`results/w2_t5_test_report.md`](../results/w2_t5_test_report.md). The augmented model remains unevaluated on the test split.
- **Runtime and memory:** Total wall-clock time was `2,611.19` seconds (`43m 31s`), including `42.085` seconds of data preparation and `2,569.105` seconds for fitting and permutation importance. Peak process working set was `1,634,566,144` bytes (about `1.52 GiB`).
- **Cache and split boundary:** Reused `.cache/features/features_v1_all_rows_f2eab7adb1234567.npz`, reading only the chronological train/validation prefix (`4,062,781` of `5,078,345` feature rows). Cache version and row count matched; its full input signature was not recomputed, to avoid reading test-row inputs. The CSV timestamp column was scanned to establish the time split; test labels, predictors, and cached test features were not loaded or scored.
- **Resume checkpoint:** `.cache/w2_t4_ablation_checkpoint.json` stores completed model metrics and per-feature permutation results atomically. It is marked complete after all seeds/features finish; no model objects are serialized.
- **Verification:** `pytest -q`, focused Ruff checks, and `git diff --check` passed. Tests used synthetic fixtures; no test-split evaluation was run.

## 7. Known Limitations & Handoff
- **Performance decision:** Revisit vectorization in W2-T1 only if real-data feature or scoring times get in the way of the workflow.
- **Test split:** The two-column model was evaluated once using seeds 42, 43, and 44; the augmented model was not evaluated. See [`results/w2_t5_test_report.md`](../results/w2_t5_test_report.md) for all test metrics and target misses.

## 8. Week 2 Closeout (W2-T6)

### W2-T6a: Validation reconciliation

All rows use configuration index 2: `max_iter=200`, `learning_rate=0.05`, `max_leaf_nodes=63`, `min_samples_leaf=100`, `l2_regularization=5.0`, `class_weight=balanced`, `early_stopping=False`.

| Run | Exact input columns | Seed | Validation average precision |
| --- | --- | ---: | ---: |
| W2-T3 | `amount_paid`, `payment_format`, `payment_currency`, `sender_count_1h`, `sender_count_24h`, `receiver_count_1h`, `receiver_count_24h`, `receiver_pass_through_ratio_2h`, `sender_seconds_since_previous` | 42 | 0.043173747 |
| W2-T4 two-column | `amount_paid`, `payment_format` | 42 | 0.024018 |
| W2-T4 two-column | `amount_paid`, `payment_format` | 43 | 0.023807 |
| W2-T4 two-column | `amount_paid`, `payment_format` | 44 | 0.023338 |
| W2-T4 augmented | `amount_paid`, `payment_format`, `sender_count_1h`, `sender_count_24h`, `receiver_count_1h`, `receiver_count_24h`, `receiver_pass_through_ratio_2h`, `sender_seconds_since_previous` | 42 | 0.020092 |
| W2-T4 augmented | `amount_paid`, `payment_format`, `sender_count_1h`, `sender_count_24h`, `receiver_count_1h`, `receiver_count_24h`, `receiver_pass_through_ratio_2h`, `sender_seconds_since_previous` | 43 | 0.020274 |
| W2-T4 augmented | `amount_paid`, `payment_format`, `sender_count_1h`, `sender_count_24h`, `receiver_count_1h`, `receiver_count_24h`, `receiver_pass_through_ratio_2h`, `sender_seconds_since_previous` | 44 | 0.020860 |
| W2-T6a currency-only | `amount_paid`, `payment_format`, `payment_currency` | 42 | 0.052891963 |

Currency is a strong likely contributor: adding only `payment_currency` to W2-T4's seed-42 two-column inputs raises validation AP from 0.024018 to 0.052892, above W2-T3's 0.043174.
This isolates currency under this configuration and seed, but does not establish its interaction with the six window features or generalize the effect across seeds.

### W2-T6b: Timestamp span and warm-up

- Full-file timestamps: 2022-09-01 00:00:00 through 2022-09-18 16:18:00 (17.6792 days).
- First 24 hours contain 1,114,921 of 3,047,216 TRAIN rows (36.59%); 322 are positive, a 0.0289% positive share.
- The positive share is below 5%; no warm-up-row training rerun was triggered. The early rows still have truncated prior windows.

### W2-T6c: Full-file prevalence by equal-time bin

Overall label prevalence is 0.1019%.

| Equal-time bin | Rows | Positive labels | Prevalence |
| ---: | ---: | ---: | ---: |
| 1 | 1,698,563 | 646 | 0.0380% |
| 2 | 495,808 | 693 | 0.1398% |
| 3 | 729,551 | 783 | 0.1073% |
| 4 | 855,992 | 926 | 0.1082% |
| 5 | 987,489 | 960 | 0.0972% |
| 6 | 310,078 | 659 | 0.2125% |
| 7 | 490 | 290 | 59.1837% |
| 8 | 251 | 145 | 57.7689% |
| 9 | 87 | 51 | 58.6207% |
| 10 | 36 | 24 | 66.6667% |

Prevalence is highly nonstationary; the locked PR-AUC target of 0.025 is about 24.5 times full-file prevalence, but this aggregate target does not represent every time regime equally.

### W2-T6d: Week 2 conclusion

- Known: validation AP changes sharply with input columns; the seed-42 currency-only run scored 0.052892, while W2-T3 scored 0.043174 and W2-T4 scored 0.020092–0.024018.
- Currency is a strong contributor in this comparison, but its interaction with window features and cross-seed stability remain unknown.
- W2-T4's six volume/timing features did not improve validation AP over its two-column model.
- The first 24 hours are 36.59% of TRAIN but only 0.0289% positive; truncated history remains a warm-up caveat, not evidence that early rows are positive-heavy.
- Full-file prevalence shifts from about 0.04–0.21% in bins 1–6 to about 58–67% in bins 7–10, so the locked PR-AUC target does not imply uniform difficulty over time.
- W2-T5's test result is spent for Experiment A: the two-column model was evaluated once; no test result exists for the augmented or currency-only model.
- W2-T2 tested volume/timing proxies, not the D1/D9 structural graph features; those remain untested, not disproven, and may receive a later time-boxed experiment.
- No new features, model tuning, or test-split scoring were done for this closeout.
