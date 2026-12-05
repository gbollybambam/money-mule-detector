# Scope

## Problem (2 sentences)
Money mules move stolen money through many accounts, fast. Most tools check one transfer at a time, so they miss the network and Nigerian device/identity signals.

## Main user (from D4)
A developer or risk engineer integrating a payment app (such as PayMesh) who needs an inline `allow`, `step-up`, or `hold` decision, reason codes, optional ring grouping, and an analyst review view.

## Thesis (from D3, 15 seconds)
Combining transaction graph features (2-hop neighborhood density, pass-through speed, fan-in/fan-out structure) with Nigerian device and identity context (`BVN`/`NIN` context and device binding) catches multi-hop money trails better than isolated transfer checks—and an advisory `allow` / `step-up` / `hold` API lets payment apps act before funds vanish.

## In scope, by week (Option B — 7 weeks at 10–15 hrs/week; see D15)
- Week 1: `Scorer` interface. Rules baseline. Experiment A chronological split. Lock `TARGETS.md` before touching the test set.
- Week 2: Core time-window and 2-hop/pass-through features. `HistGradientBoostingClassifier`. Validation evaluation (**Week 2 checkpoint:** if the feature model does not beat the rules baseline, cut complex graph ambitions).
- Week 3: Synthetic generator with honest cases (`payroll`, `markets`, `ajo`) and noise. Nigerian identity/device signals. Decision engine (`hold` -> `step-up` -> `allow`).
- Week 4: FastAPI endpoints (`evaluate`, `events`, `outcome`, `rings`), PostgreSQL storage, auth, idempotency, `pytest` suite, and latency measurement.
- Week 5: Analyst dashboard starting with a ring-members table, scores, reason codes, and human review outcomes (visual graph view only if time allows).
- Week 6: PayMesh integration plus a `curl` script and Postman collection for external callers. Docker setup.
- Week 7: Deploy. `README.md` with verified/measured numbers only (noting the API advises and the calling app enforces). Write-up. 2-minute demo video.

## Out of scope
- Deepfake detection, graph neural networks (GNNs), Neo4j, real customer data, and model uploads.
- External HTTP scorer in v0, full separate second demo app, and visual graph canvas if behind schedule (cut per D15).
- Claims of legal compliance or real-world accuracy.

## Success metrics (numbers)
- Experiment A: model `PR-AUC` vs. my Week 1 rules baseline (locked in `TARGETS.md` before test evaluation).
- Recall at `0.1%` and `0.5%` alert rates on validation and test splits.
- Experiment B: controlled comparison with and without Nigerian identity/device signals.
- API: decision time for one request — **measure in Week 4, then set the target** (a rolling-window query plus model call needs real measurement first).
- Passing `pytest` suite, live demo link, and `README.md` with real measured numbers.

## Time budget
Hours per week I can truly give: `10–15` hours/week over 7 weeks (Option B in D15).
Buffer: add 50% to every task estimate and enforce the D15 cut order if tasks slip.

## Risks
See `research/RISKS.md`.
