# Week 1 Engineering Note — Money Mule Detector

## 1. Context & Problem Scope
Week 1 establishes the core scoring interface, a leak-free rolling-window rules baseline, and a train/validation evaluation report with locked targets before touching the sealed `test` split.

- **Core design goal:** Explicit contracts, immutable outputs, strict input/boundary validation, and zero data leakage across chronological splits.
- **Data boundary:** Train-only fitting for thresholds and baseline models; prior history allowed for rolling validation windows where approved; `test` split remains untouched during Week 1 reporting.

## 2. Architecture & Key Design Choices

### Scorer Contract & Runtime Guardrails (`T3`)
- **Code & tests:** [`src/mule_detector/scorer.py`](../src/mule_detector/scorer.py), [`tests/test_scorer.py`](../tests/test_scorer.py).
- **Immutable data shapes:** Frozen dataclasses for scorer metadata (`ScorerMetadata` with non-empty `name` and `version`) and scored rows (`ScoredTransaction` with `row_index`, `score` in `[0.0, 1.0]`, and optional context).
- **Protocol boundary:** A structural `Scorer` protocol (`typing.Protocol`) and a `ConstantZeroScorer` baseline (`constant_zero`, `1.0.0`).
- **Runtime validation (`run_scorer`):** Checks metadata, output row count, positional `row_index` alignment, finite values, and `[0.0, 1.0]` bounds—raising `TypeError` for wrong types and `ValueError` for invalid values or shapes.

### Rolling 24-Hour Rules Baseline (`T4`)
- **Code & tests:** [`src/mule_detector/rules.py`](../src/mule_detector/rules.py), [`tests/test_rules.py`](../tests/test_rules.py).
- **Window definition:** Strictly earlier transactions within `[T - 24h, T)`—including the exact `T - 24h` boundary while excluding same-timestamp (`>= T`) and future rows.
- **Metric choice:** Total transaction count per account over the window rather than distinct counterparty count, avoiding heavy distinct-set overhead on large datasets.
- **Threshold derivation & rule firing:** 95th-percentile thresholds computed per feature (`sender` and `receiver` 24h counts) strictly on the `train` split and stored explicitly on the scorer; a rule fires when `count >= threshold`.
- **Score mapping:** Hit sum normalized to `[0.0, 1.0]` (`0` hits -> `0.0`, `1` hit -> `0.5`, `2` hits -> `1.0`).
- **Safety & scale guards:** Internal timestamp sorting with deterministic tie-breaking while preserving caller input order and `row_index`; explicit rejection of missing/null account IDs or timestamps and empty/invalid train splits; account isolation between sender and receiver histories; windowed/indexed lookups to avoid `O(N^2)` scans at 5M-row scale.

### Train / Validation Evaluation & Locked Targets (`T5`)
- **Code, tests & artifacts:** [`src/mule_detector/baseline.py`](../src/mule_detector/baseline.py), [`tests/test_baseline.py`](../tests/test_baseline.py), [`results/baseline_t5.json`](../results/baseline_t5.json), and [`research/TARGETS.md`](../research/TARGETS.md).
- **Evaluation scope:** Evaluated the rules baseline and two-column model on `train` and `validation` only; the `test` split was not scored or reported.
- **Anti-leakage discipline:** Thresholds and model parameters fit strictly on `train`; validation rules scoring uses prior train history where configured; numeric targets recorded in `research/TARGETS.md` before any `test` evaluation.

## 3. Baseline Snapshot (Train & Validation Only)

| Baseline | Split | PR-AUC | Recall @ 0.1% Alerts | Recall @ 0.5% Alerts |
| :--- | :--- | :--- | :--- | :--- |
| Rules | Train | `0.000861` | `0.174%` | `1.000%` |
| Rules | Validation | `0.001087` | `0.093%` | `0.278%` |
| Two-column model | Train | `0.013365` | `3.045%` | `13.571%` |
| Two-column model | Validation | `0.023453` | `4.903%` | `18.039%` |

- **Locked validation targets (`research/TARGETS.md`):** PR-AUC `>= 0.025`, recall at `0.1%` alerts `>= 5.5%`, recall at `0.5%` alerts `>= 20%`.
- **Why this matters:** Train metrics are in-sample only, while the test split stayed sealed from scoring and reporting throughout Week 1, protecting the integrity of the evaluation.

## 4. Standard Engineering Practices & Verification
- **Test-first & gated workflow:** Agreed on test lists, edge cases, and explicit decisions before writing implementation code.
- **Quality gates:** Verified with `pytest`, `ruff check .`, `ruff format --check .`, and `git diff --check`.
- **Deferred items:** Parked non-blocking enhancements and large-scale benchmark follow-ups in `docs/LATER.md` rather than expanding task scope mid-flight.

## 5. Known Limitations & Handoff to Week 2
- **Task numbering:** T3, T4, and T5 match the task numbers in `docs/WEEK1.md`.
- **In-sample caveat:** Train metrics are in-sample and not used as generalization proof; validation guides model progress until the final `test` evaluation phase.
- **Scale check:** Windowed lookups are designed for multi-million-row scale, though full 5M-row timing benchmarks remain a follow-up item rather than a unit-test fixture.
- **Week 2 readiness:** Ready to branch into Week 2 tasks building on the `Scorer` contract, `results/baseline_t5.json`, and `research/TARGETS.md`.