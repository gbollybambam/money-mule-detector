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

## 5. W2-T4 Validation Ablation
- **Code, tests & report:** [`src/mule_detector/ablation.py`](../src/mule_detector/ablation.py), [`tests/test_ablation.py`](../tests/test_ablation.py), and [`results/w2_t4_ablation_report.md`](../results/w2_t4_ablation_report.md). The report contains all required per-seed metrics, lifts, paired gains, recall guard, and permutation-importance summaries.
- **Comparison:** The two-column model uses `amount_paid` and `payment_format`; the augmented model adds all six `FEATURE_COLUMNS`. Both used frozen W2-T3 configuration 2, balanced class weights, early stopping disabled, and seeds 42, 43, and 44. Permutation importance used validation PR-AUC and five repeats per feature and seed.
- **Validation PR-AUC:** Two-column scores for seeds 42/43/44 were `0.024018`, `0.023807`, and `0.023338`. Adding features gave `0.020092`, `0.020274`, and `0.020860`; paired gains were `-0.003927`, `-0.003533`, and `-0.002478`.
- **Noise and recall guard:** Mean paired PR-AUC gain was `-0.003313`, versus a larger within-model seed range of `0.000768`. Gains were negative for all three seeds. Mean recall also declined at both alert budgets, so the recall guard failed.
- **Permutation importance:** Mean validation PR-AUC drops across seeds were `0.000617` (sender count 1h), `0.000702` (sender count 24h), `0.001292` (receiver count 1h), `-0.000088` (receiver count 24h), `0.000866` (receiver pass-through ratio 2h), and `0.001038` (sender seconds since previous). The report gives each feature's range and standard deviation.
- **Conclusion and gate:** The six added features do not clearly help beyond the two shortcut columns on validation. Do not run W2-T5 or score the test split without reviewing this result with the advisor.
- **Runtime and memory:** Total wall-clock time was `2,611.19` seconds (`43m 31s`), including `42.085` seconds of data preparation and `2,569.105` seconds for fitting and permutation importance. Peak process working set was `1,634,566,144` bytes (about `1.52 GiB`).
- **Cache and split boundary:** Reused `.cache/features/features_v1_all_rows_f2eab7adb1234567.npz`, reading only the chronological train/validation prefix (`4,062,781` of `5,078,345` feature rows). Cache version and row count matched; its full input signature was not recomputed, to avoid reading test-row inputs. The CSV timestamp column was scanned to establish the time split; test labels, predictors, and cached test features were not loaded or scored.
- **Resume checkpoint:** `.cache/w2_t4_ablation_checkpoint.json` stores completed model metrics and per-feature permutation results atomically. It is marked complete after all seeds/features finish; no model objects are serialized.
- **Verification:** `pytest -q`, focused Ruff checks, and `git diff --check` passed. Tests used synthetic fixtures; no test-split evaluation was run.

## 6. Known Limitations & Handoff
- **Performance decision:** Revisit vectorization in W2-T1 only if real-data feature or scoring times get in the way of the workflow.
- **Test split:** Remains sealed and was not scored.
