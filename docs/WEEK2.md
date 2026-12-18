# Week 2: features and a model, judged honestly (Experiment A, IBM data)

## Context (read this first, human or agent)
Week 1 built the measuring tools and a baseline. Week 2 builds a model with time-window features and tests whether those features really help.

Week 1 results on validation (train history allowed for windows; test split sealed):

| Baseline | PR-AUC | Recall at 0.1% alerts | Recall at 0.5% alerts |
| --- | --- | --- | --- |
| Rules (24h counts) | 0.001087 | 0.093% | 0.278% |
| Two-column model (Amount Paid, Payment Format) | 0.023453 | 4.903% | 18.039% |

Locked minimum targets (research/TARGETS.md): PR-AUC >= 0.025, recall at 0.1% >= 5.5%, recall at 0.5% >= 20%.

Four things Week 1 taught us:
1. Random guessing gives recall equal to the alert rate (0.1% alerts catch about 0.1% of fraud). The rules score about 0.9x and 0.6x of random. So the rules carry no signal as built. One likely cause: the score has only three values (0, 0.5, 1), so the top 0.1% of alerts is mostly decided by ties.
2. The two-column model catches about 49x random at 0.1% alerts and 36x at 0.5%. Amount and payment type alone do this. This smells like a shortcut in the synthetic data. So graph and window features must be judged by how much they ADD to the two-column model (an ablation), not by absolute numbers.
3. The share of laundering rows may differ between splits. PR-AUC depends on that share, so every report must show the share (prevalence) and a lift: PR-AUC divided by prevalence, and recall divided by alert rate.
4. We have not timed feature building on the full 5M rows.

Decisions already made (do not reopen): split 60/20/20 by time; leakage rule (strictly earlier rows only); the test split stays sealed until W2-T5; the Scorer contract from Week 1.

## End state (when Week 2 is done)
1. Reports that show prevalence and lift.
2. A timing of feature building on the full data, and a cached feature file.
3. A small set of leak-free window features, each with a future-invariance test.
4. A gradient boosting Scorer.
5. An ablation: two columns versus two columns plus features, with an honest conclusion.
6. One test-split run, reported as is. Tag v0.2.0.

## Order and size
About 13 hours, plus 50% buffer. This may take 1.5 weeks. Track real hours and agent prompts per task.
W2-T0, W2-T1, W2-T2, W2-T3, W2-T4, W2-T5. One issue, one branch and one pull request each.

### W2-T0: Fix the reporting and diagnose the rules (review tier T2, about 2 h)
Goal: reports show prevalence and lift, and we learn why the rules look random.
Why: without prevalence and lift, numbers can't be compared across splits. A baseline at random level can't be a bar.
Done when:
- the baseline report shows, per split: prevalence, PR-AUC, PR-AUC lift, recall at 0.1% and 0.5% alerts, and recall divided by alert rate;
- a version of the rules with a continuous score (not three levels) is scored on validation;
- three lines are written: either "rules now reach X" or "volume rules carry no signal here, so they are not a bar";
- the time to run the scorer on 1 million rows through the Scorer contract is measured and written down.
Decisions the agent must ask me about: how to make the score continuous; whether to keep the rules as a bar; whether a vectorised scoring path is needed if the per-row path is too slow.
Out of scope: new rules, tuning the rules.
Also, before W2-T2: I write STRETCH targets in TARGETS.md and commit them (the locked minimums stay).

### W2-T1: Time the features at scale (review tier T2, about 1.5 h)
Goal: know how long window features take on 1M rows and on all 5M rows, and how much memory.
Why: Week 1 never tested the full size. A slow design should be found now.
Done when: timings and peak memory are written down for 1M and 5M rows; the decision on caching (a local file, git-ignored) is made.
Decisions the agent must ask me about: how to cache; what to do if the full run is too slow or too big.
Out of scope: new features.

### W2-T2: Feature set v1 (review tier T1, about 4 h)
Goal: at most 6 leak-free time-window features per transaction, computed for all rows and cached.
Why: this is the "graph and window" signal we claim helps.
Done when:
- each feature uses only strictly earlier rows;
- each feature has a future-invariance test;
- all features compute for the full data within the time agreed in W2-T1;
- the missing-value rule is decided and tested.
Candidates (the agent proposes a final list of 6 or fewer, and I choose):
- sender's transaction count in the last 1h and 24h;
- receiver's transaction count in the last 1h and 24h;
- receiver pass-through: money sent out divided by money received in, over the last 2h, in the same currency;
- time since the sender's previous transaction;
- is this the first time this sender paid this receiver (prior rows only);
- amount compared with the sender's earlier average (prior rows only).
Decisions the agent must ask me about: the final list; window sizes; currency handling; how to cache.
Out of scope: cycles, PageRank, NetworkX, distinct-counterparty counts, device or identity features.

### W2-T3: Gradient boosting scorer (review tier T1, about 2 h)
Goal: HistGradientBoosting trained on train, using the two columns plus the new features, built as a Scorer.
Why: this is the model we compare against the two-column floor.
Done when: training uses only the train split; a fixed seed gives the same scores twice; the scorer passes the Scorer contract test.
Decisions the agent must ask me about:
- class weighting;
- how to encode payment format and currency;
- early stopping: scikit-learn may switch it on by default for large data and use a RANDOM part of train as its internal check, which is wrong for time-ordered data [check the docs]. Decide it explicitly;
- the tuning budget: at most 3 configurations compared on validation, all of them logged.
Out of scope: heavy tuning, other model types.

Engineering notes:
- Decisions: `class_weight="balanced"`; native categorical handling for payment format and currency (unseen values treated as missing); `early_stopping=False`; seed 42; binary labels with 1 positive; average precision for validation selection; three configurations maximum.
- Train: 3,047,216 rows (2,299 positive). Validation: 1,015,565 rows (1,081 positive). The time split kept timestamp ties together.
- Validation results:

  | Configuration | `max_iter` | `learning_rate` | `max_leaf_nodes` | `min_samples_leaf` | `l2_regularization` | Validation average precision |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: |
  | 1 | 100 | 0.1 | 31 | 20 | 0.0 | 0.041416 |
  | 2 | 150 | 0.05 | 31 | 50 | 1.0 | 0.041071 |
  | 3 (selected) | 200 | 0.05 | 63 | 100 | 5.0 | 0.043174 |

- Tuning took 367.2 seconds; total run wall time was 397.9 seconds; peak process RSS was 1.158 GiB. Full settings and metrics are in `results/w2_t3_hgb_tuning.json`.
- No test features, labels, or predictions were loaded or evaluated. The CSV's timestamp column was scanned across the file to locate the tie-safe time boundary because the source rows are not timestamp-sorted; model inputs and cached features were restricted to train and validation.

### W2-T4: The ablation report (review tier T2, about 2.5 h)
Goal: compare the two-column model with the two-column plus features model on validation.
Why: this answers the honest question: do the window features add anything beyond the shortcut columns?
Done when:
- the report shows both models: prevalence, PR-AUC, lift, recall at 0.1% and 0.5% alerts, recall divided by alert rate;
- each model is run with 3 seeds, and the report says whether the difference is bigger than the seed-to-seed noise;
- permutation importance on validation is shown for the new model;
- a 5-line conclusion says plainly whether the features help.
Optional if the IBM patterns file is available [check]: recall by pattern type (fan-in, fan-out, cycle, scatter-gather). This links back to D1.
Gate: if the features do not clearly help on validation, do NOT run the test split. Stop and talk to the advisor.
Out of scope: more features, more tuning.

### W2-T5: One test run and the tag (review tier T2, about 1 h)
Goal: run the final model once on the test split and report it as is.
Why: the test split is the only honest estimate. One look, no retries.
Done when: the final model and its settings are committed before the run; the test is run once; the numbers are compared with the locked targets, including any miss; tag v0.2.0.
Out of scope: any change after seeing the test result.

## Open items (do not block Week 2)
Date span of the full file. Naming: step_up. D15: plan length.
