# Week 1: build the measuring stick and a baseline

## Context (read this first, human or agent)
We are building an API that scores money transfers for mule-ring risk. It returns allow, step_up or hold.
Before we build any detector, we need a trustworthy way to measure whether a detector works.
A mistake in splitting data by time, or a leak of future information, would make every later result fake.
So Week 1 builds: a data loader, a time split, metrics, a tiny scorer interface, a simple rules baseline, and written targets.

Data: IBM synthetic AML data, file HI-Small_Trans.csv. About 5.08 million rows. About 0.102% are laundering.
It lives in data/ (git-ignored). Never commit it. Tests use tiny hand-made tables only.
Columns: Timestamp, From Bank, Account, To Bank, Account.1, Amount Received, Receiving Currency,
Amount Paid, Payment Currency, Payment Format, Is Laundering.
The file is NOT sorted by time. An account (a node) is bank + account number.

Decisions already made (do not reopen):
- Split 60/20/20 by time: train, validation, test.
- Main metric: PR-AUC. Also recall at 0.1% and 0.5% alert rates.
- The test split stays sealed until TARGETS.md is committed.
- Earlier measured floor: a two-column model (Amount Paid, Payment Format) got PR-AUC about 0.0229 on validation.

## End state (what exists when Week 1 is done)
1. CI runs ruff and pytest on every pull request.
2. A loader and a time split that never let the future leak.
3. Functions for the three metrics above.
4. A Scorer interface and a rules scorer.
5. A baseline report with real numbers.
6. TARGETS.md committed, before any test-split run.

## Order and size
About 12 hours, plus 50% buffer. T0, T1, T2, T3, T4, T5 in that order.
Each task is one issue, one branch and one pull request.

### T0: Setup and CI (review tier T3, about 1.5 h)
Goal: every pull request is checked automatically.
Why: later changes stay safe without manual checking.
Done when: `pip install -e ".[dev,notebook]"`, `ruff check .`, `ruff format --check .` and `pytest` pass locally and in GitHub Actions on a pull request.
Out of scope: data, models.

### T1: Load data and split by time (review tier T1, about 2 h)
Goal: load the CSV into clean typed columns, sorted by time, then split into train, validation and test by time.
Why: every result depends on correct order. Train must always be earlier than validation, and validation earlier than test.
Done when:
- columns have snake_case names;
- rows are sorted by timestamp;
- the three sets do not overlap, and together they equal all rows;
- every train time is earlier than every validation time, and every validation time is earlier than every test time;
- rows with the same timestamp are never split across sets.
Decisions the agent must ask me about: how to handle ties at a boundary; how to rename the duplicate Account columns; split by row count or by time value; what to do if the file is too big for memory.
Out of scope: features, models.

### T2: Metrics (review tier T1, about 2 h)
Goal: functions for PR-AUC, recall at an alert rate, and precision at an alert rate.
Why: accuracy is useless when 99.9% of rows are normal. Analysts can review only a small share of transfers, so recall at a fixed alert rate is the honest number.
Done when: for a small hand-made example, the three numbers match values worked out by hand; ties and the no-positives case behave as I decided.
Decisions the agent must ask me about: how to break ties at the cutoff; what to return when there are no positive labels.
Out of scope: plots, thresholds, models.

### T3: Scorer interface (review tier T1, about 1 h)
Goal: one small contract that every detector follows (rules, a model, someone else's), plus one trivial scorer that proves it.
Why: later we can swap detectors without changing the rest of the system.
Done when: a contract test passes for the trivial scorer: one score per row, every score between 0 and 1, the same input gives the same output.
Decisions the agent must ask me about: batch (a table in, scores out) or one transaction at a time; where the name and version live.
Out of scope: reason codes, HTTP, plugins.

### T4: Rules baseline (review tier T1, about 3.5 h)
Goal: two simple features and two rules that produce a score, built as a Scorer.
Why: this is the baseline that every later model must beat.
Done when:
- for each transaction, the sender's transaction count and the receiver's transaction count in the previous 24 hours are computed using only strictly earlier rows;
- a future-invariance test passes;
- thresholds come from the train split only;
- the rules scorer passes the T3 contract test.
Decisions the agent must ask me about: counts of transactions or counts of distinct counterparties (distinct counts are harder on 5M rows); how rule hits become a score; the rule thresholds.
Out of scope: a third rule, graph libraries, model training.

### T5: Baseline report and locked targets (review tier T2, about 1.5 h)
Goal: run the rules scorer and the two-column model on train and validation, record the numbers, then write targets.
Why: goals written before we see test results prove we did not move the goalposts.
Done when: a results file with PR-AUC and both recall values exists; TARGETS.md has real numbers and is committed; the test split has not been touched.
Out of scope: any test-split run.

## Open items (do not block Week 1)
The date span of the full file. Naming: `step_up` with an underscore (Stripe style) instead of `step-up`. D15: plan length.
