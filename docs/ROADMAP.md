# Roadmap: 10 weeks

Plan: 10 weeks at about 12 hours a week. These estimates are guesses.
After Week 1, measure my real speed and fix this plan. Log the change in research/DECISIONS.md (D15).
Detailed task lists are written one week at a time (Week 1 is in docs/WEEK1.md).

## Week 1: Measuring stick and baseline
- Have at the end: CI, data loader, time split, metrics, Scorer interface, rules baseline, TARGETS.md locked.
- Why: without a trusted baseline, no result means anything.
- Hard part: no future leakage.
- Tag: v0.1.0

## Week 2: Features and model (Experiment A, IBM data)
- Have at the end: time-window features, a gradient boosting scorer, a report comparing it to the rules baseline. The test split is run once, at the end.
- Gate: the model must beat the two-column floor AND the window features must add real lift over it (ablation, 3 seeds). The Week 1 rules baseline scored at random level, so it is not a bar. If features do not help, do not run the test split. Diagnose first.
- Hard part: computing features on 5M rows. Using the same feature code for training and live scoring.
- Result so far: volume features did not help on IBM. Test split was used for the two-column model, so it is spent. Capped diagnosis in docs/WEEK2.md (W2-T6, W2-T7). If no lift, document the negative result and move on.
- Tag: v0.2.0

## Week 3: Generator and Nigerian signals (Experiment B)
- Have at the end: a synthetic data generator with planted rings, honest shared-device cases (families, agents), noise and random amounts. A with-and-without comparison for the identity signals.
- Gate: if the signals do not help, say so and drop the claim.
- Hard part: not making the answer too easy.
- Tag: v0.3.0

## Week 4: Decision engine and live scoring path
- Have at the end: allow / step_up / hold with reason codes. Thresholds chosen from validation. A way to compute features for one new transaction from recent history.
- Hard part: a live request must produce the same features that training used.

## Week 5: API v0 core
- Have at the end: POST /v0/risk/evaluate with auth, idempotency, Stripe-style errors, Request-Id, version header, OpenAPI docs and Postgres storage. Tests for idempotency replay and conflict.
- Tag: v0.4.0

## Week 6: API completion and Docker
- Have at the end: event ingest and CSV backfill, analyst outcome feedback, ring lookup, Docker compose (API and Postgres). Measured latency, and a real latency target.

## Week 7: Analyst dashboard
- Have at the end: alert list, decision detail page with reasons, ring view (members table first, graph second), outcome buttons.
- Tag: v0.5.0

## Week 8: Integrations
- Have at the end: one demo app (and PayMesh if time allows) calling the API and handling all three decisions. An external HTTP scorer only if on schedule.
- Hard part: the API advises, the calling app enforces. Say this clearly.
- Feature freeze at the end of this week.

## Week 9: Hardening and honesty
- Have at the end: README with real numbers and limits, architecture diagram, security checks (pip-audit, no secrets in git), NDPA note, changelog, live deploy.
- Rule: no new features this week.

## Week 10: Ship and share
- Have at the end: live demo link, 2-minute video, short write-up of what worked and what failed, LinkedIn post, cold emails that include the project link.
- Tag: v1.0.0

## Final phase: structural graph feature experiment (my planned D9 features)
- When: last. After Weeks 1 to 10 are done. The order of the weeks above does not change.
- Why: Week 2 tested volume and timing counts, not the graph features I planned in D1, D3 and D9. That swap was not approved by me. This phase tests the real plan.
- Features: in_out_degree_ratio_24h, unique_counterparties_24h, two_hop_density_24h, short_cycle_count_24h, local_pagerank_24h. Combined with the device and identity signals from Experiment B.
- No substitutions: if a feature cannot be computed at full scale, stop and report with measurements and options. I decide.
- Before building: write down how each feature is computed (pandas windows, or NetworkX on small windows). Time it on a 1M-row slice first.
- Needs a fresh holdout: the IBM test split was used in Week 2. Options to decide then: another IBM file, or the Experiment B data.
- Gate: compare against the best earlier model, by ablation, 3 seeds, on validation first.
- Until this phase is done, the README does not claim that graph features improve detection.
- Design consequence (confirm): Weeks 4 to 6 build the live feature path so a new feature set is a new feature_schema_version, not a rewrite.

## Checkpoints
- End of Week 2: model beats rules, or narrow the idea.
- End of Week 3: identity signals show real lift, or drop that claim.
- End of Week 5: a curl request works against a running API.
- End of Week 8: feature freeze.

## If I fall behind, cut in this order
1. The external HTTP scorer.
2. The PayMesh integration. Keep one demo app.
3. The ring graph. Keep the members table.
4. Cycle detection with NetworkX.
5. Extra polish on the generator.

Never cut: honest metrics, the leakage and idempotency tests, the README limits.

## Be visible early
- After Week 2: post the real numbers.
- After Week 5: post a working API demo.
- Keep sending applications the whole time. Do not wait for Week 10.

## Progress
- [ x ] Week 1   - [ x ] Week 2   - [ ] Week 3   - [ ] Week 4   - [ ] Week 5
- [ ] Week 6   - [ ] Week 7   - [ ] Week 8   - [ ] Week 9   - [ ] Week 10
- [ ] Final phase: structural graph features