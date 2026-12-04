# Final conclusion memo: money-mule-detector

## 1. The problem (2 sentences)
Money mules move stolen funds across layered accounts and shared devices before teams can freeze the trail. Existing tools rely on isolated transaction rules or heavy graph stacks that miss Nigerian identity context and lack clear inline API decisions.

## 2. Why now: Nigeria and AI scams (with sources)
Nigerian digital payment fraud hit ₦52.26 billion in 2024 and fell 51% to ₦25.85 billion in 2025, with Lagos at 63% of losses and NIBSS targeting a 30-minute response window (Vanguard, Jan 2026). Meanwhile, CBN rules enforce single-device binding, BVN/NIN liveness checks, and a ₦20,000 24-hour cap on new accounts or devices, while draft APP rules push faster refunds (TechCabal, Dec 2025 & Mar 2026). At the same time, generative AI scams like the $129M deepfake wire case weaken voice and face checks, making money-trail detection essential (US DOJ SDNY 26-317; Fourthline 2026).

## 3. What exists, and the gap I fill
Existing repos (`sentinel`, `mm-backend`, `Mule-Hunt`) cover batch rules or academic GNN experiments, yet they miss inline API actions, Nigerian device/BVN context, and strict threshold calibration (`TEARDOWN.md`). I fill this gap with a lightweight service that pairs graph features and identity signals behind a clean `allow` / `step-up` / `hold` API with reason codes.

## 4. My approach and why (ladder, data, API, pluggable scorer)
I use a three-rung detection ladder: deterministic rules, windowed graph/context features (`GARG-AML` 2-hop density, pass-through speed, shared devices), and `HistGradientBoostingClassifier` (`Deprez et al.`). Experiment A trains on time-sorted IBM `HI-Small_Trans.csv` (`CDLA-Sharing-1.0`), while Experiment B tests synthetic Nigerian device/BVN signals. A FastAPI + PostgreSQL + NetworkX service exposes `evaluate`, `events`, `outcome`, and `rings` endpoints via a pluggable `Scorer` port.

## 5. How I will measure success
I will measure `PR-AUC`, precision, recall, and recall at `0.1%` and `0.5%` alert rates on chronological splits, beating my `0.0229` two-column floor and Week 1 rules baseline (`TARGETS.md`). I will also measure feature lift with vs. without identity signals, p95 API latency, `pytest` pass rate, and live demo integration.

## 6. Risks and limits (honest)
Main risks include synthetic shortcuts, class-imbalance false positives on legitimate payroll or `ajo` circles, 5M-row memory spikes, and solo time overruns (`RISKS.md`). Under NDPA 2023 s.37, automated `hold` actions stay interim pauses routed to human review with reason codes, and v0 makes no claim of legal compliance or real-world accuracy.

## 7. Scope in and out
In scope: rules + gradient boosting scorers, rolling-window graph/device features, synthetic generator with honest noise, FastAPI + Postgres endpoints, analyst ring dashboard, and second-app integration (`SCOPE.md`). Out of scope: deepfake detection, GNNs, Neo4j, real customer PII, and untrusted model uploads.

## 8. Go or no-go, and why
**GO.** The problem is timely, the `CDLA-Sharing-1.0` dataset and Postgres + NetworkX stack fit a solo build, and clear baselines prevent wasted work. Building starts with Week 1's `Scorer` interface, rules baseline, and locked `TARGETS.md`.
