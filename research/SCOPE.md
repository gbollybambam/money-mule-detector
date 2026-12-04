# Scope

## Problem (2 sentences)
Money mules move illicit funds across layers of accounts, shared devices, and fast pass-through transfers before investigators can freeze the trail. Existing fraud tools either rely on rigid rules without graph context or heavy black-box setups that lack Nigerian identity/device signals and clear `allow` / `step-up` / `hold` decisions with reason codes.

## Main user (from D4)
A developer or risk engineer integrating a payment app (such as PayMesh) who needs a real-time risk decision (`allow`, `step-up`, or `hold`), reason codes, optional ring grouping, and a fraud analyst review dashboard without building a custom graph ML pipeline from scratch.

## Thesis (from D3, 15 seconds)
Combining transaction graph features (like local neighborhood density, pass-through speed, and fan-in/fan-out structure) with shared device and identity context (`BVN`/`NIN` context and device binding) catches multi-hop money trails better than isolated transaction checks—and returning `allow`, `step-up`, or `hold` with reason codes behind a simple API makes it practical for real payment apps.

## In scope, by week (draft, edit it)
- Week 1: Scorer interface. Rules baseline. Experiment A chronological split. Lock `TARGETS.md` before touching the test set.
- Week 2: Time-window features. Gradient boosting (`HistGradientBoostingClassifier`). Validation evaluation and ablation.
- Week 3: Synthetic generator with honest cases and noise. Identity/device signals (`BVN`/`NIN` context, device sharing, new-account/device bursts). Decision engine (`hold` -> `step-up` -> `allow`).
- Week 4: FastAPI endpoints (`POST /v0/risk/evaluate`, `POST /v0/events`, `POST /v0/decisions/{id}/outcome`, `GET /v0/rings/{id}`). PostgreSQL persistence. Auth, idempotency, and `pytest` suite.
- Week 5: Fraud analyst dashboard showing candidate ring graph, risk scores, reason codes, and analyst outcome feedback.
- Week 6: Second demo app and PayMesh integration. Docker setup. At most one external HTTP scorer only if ahead of schedule.
- Week 7: Live deployment. `README.md` with verified/measured numbers only. Architecture write-up. 2-minute demo video.

## Out of scope
- Deepfake detection, audio/video analysis, or biometric liveness modeling.
- Graph neural networks (GNNs) or adding Neo4j in v0.
- Real customer data, live production PII, or unverified claims of legal compliance or real-world accuracy.
- Open model marketplaces, arbitrary model file uploads, or unverified external model weights.

## Success metrics (numbers)
- Experiment A: model `PR-AUC` beating the Week 1 rules baseline on the held-out test set (locked in `TARGETS.md` prior to test evaluation).
- Recall at `0.1%` and `0.5%` alert rates on validation and test sets.
- Experiment B: controlled comparison of model performance with vs. without Nigerian device/identity signals (`BVN`/`NIN` context, device sharing, account age).
- API: measured p95 decision latency for `POST /v0/risk/evaluate` under target: `<= 150 ms` warm (edit to fit your target).
- Passing `pytest` suite, working live demo + second app integration, and `README.md` reporting only verified/measured figures.

## Time budget
Hours per week I can truly give: `10–15` hours (edit to your realistic weekly hours, including low-power/phone fallback days).
Buffer: add 50% to every estimate (for example, a 4-hour task is budgeted at 6 hours).

## Risks
See `research/RISKS.md`.
