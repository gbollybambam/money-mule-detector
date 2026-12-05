# Research question answers

Rules: 3 to 5 short lines each. My own words. End each with sources and decision IDs.
Tag claims: [verified] [measured] [unverified] [opinion].
If I cannot answer one, I write GAP and say what is missing.

## RQ1: What is a money mule, and how does laundering move money?
Answer:
A money mule is a person who moves illegal money through accounts for someone else—either tricked (unwitting), ignoring red flags (witting), or knowingly helping for a cut (complicit). [verified]
Money laundering moves funds in three stages: placement (entering the system), layering (splitting and routing across accounts to hide origin), and integration (spending or cashing out as clean funds). [verified]
Mule rings sit right in the placement and layering bridge, passing stolen funds quickly before banks freeze the trail. [opinion]
Sources & Decisions: Day 1 notes, GLOSSARY.md, FBI IC3 PSA 2019-12-04, Europol Money Muling page, Altman et al. (IBM paper Sec 3.3).

## RQ2: Which patterns exist, and which will I detect?
Answer:
The IBM AML paper models eight laundering topologies: fan-out, fan-in, cycle, bipartite, stack, random, scatter-gather, and gather-scatter. [verified]
In v0, I will detect four core shapes—fan-in, fan-out, cycle, and scatter-gather—combined with transfer speed, amount, and account age so legitimate payroll, market sellers, or thrift groups (`ajo`/`esusu`) are not blindly flagged. [opinion]
Sources & Decisions: IBM paper Sec 3.2, D1.

## RQ3: What is the Nigerian context (losses, rules, identity, who pays)?
Answer:
Nigerian institutions lost ₦52.26 billion to fraud in 2024. The 2025 figure fell about 51% to ₦25.85 billion. [verified: Vanguard]
Lagos had over 63% of fraud volume. [check: cases or naira?]
The CBN wants fraud response in under 30 minutes. [verified: Vanguard]
2026 rules add liveness and BVN/NIN checks, one active device per mobile profile, and a ₦20,000 cap for 24 hours after app activation. [verified: TechCabal]
Separately, in 2024 the CBN told NIBSS to debit banks that received fraud proceeds. Draft APP rules (Nov 2025) set refund timelines. [verified: TechCabal]
One person can hold many accounts under one BVN, so BVN count alone is weak. Shared devices across different people, bursts of new accounts and fast pass-through are stronger signals. [opinion]
Sources & Decisions: Vanguard (2026-01-22), TechCabal (2025-12-02, 2026-03-13), D2.

## RQ4: What did AI-enabled fraud change, and what stays detectable at the money level?
Answer:
Generative AI makes impersonation far more convincing—as seen in the $129M deepfake executive/lawyer wire scheme—reducing how much we can trust a caller's voice, face, or message alone. [verified]
Even when AI fools a human victim, the stolen money still has to move through accounts, devices, and rails in fast fan-out, scatter-gather, or pass-through trails. [opinion]
My detector focuses on catching those money and device trails rather than claiming to detect deepfakes. [opinion]
Sources & Decisions: US DOJ SDNY release 26-317, CBS News/AP (2026-11-06), Fourthline 2026 report, D3.

## RQ5: What already exists, and what is missing?
Answer:
Existing repos cover pieces of the problem: `sentinel` runs batch Postgres/Neo4j scoring without tests or splits, `mm-backend` runs deterministic graph rules with no metrics, and `Mule-Hunt` (MIT) provides a GNN, ring-aware splits, tests, and an API/dashboard with candid negative results. [verified]
Across existing tools, five gaps stand out: no Nigerian identity/device context or payment caps, no inline `allow` / `step-up` / `hold` API decisions with reason codes, missing licenses/tests in two repos, uncalibrated or synthetic-shortcut metrics, and heavy multi-service setups. [opinion]
Sources & Decisions: TEARDOWN.md (`sentinel`, `mm-backend`, `Mule-Hunt`), D6.

## RQ6: What data can I use legally and realistically? What are the limits of synthetic data?
Answer:
I use IBM AML-Data (`HI-Small_Trans.csv`, ~5.08M rows, ~0.102% laundering rate) for Experiment A under `CDLA-Sharing-1.0`—which keeps raw data out of my repo while allowing model outputs (`Results`) without share-alike—and a separate synthetic generator for Experiment B with Nigerian device/BVN/account-age context. [verified]
Synthetic data cannot prove real-world accuracy and easily leaks shortcuts (like fixed transfer amounts), so I avoid planted amount tricks, include honest shared-device and noise cases, and disclose synthetic limits in `README.md`. [opinion]
Sources & Decisions: D5, D8, IBM AML-Data & CDLA-Sharing-1.0 row in SOURCES.md.

## RQ7: How is detection done, and what fits my limits?
Answer:
AML literature shows that combining entity/account attributes with local network structure (such as 2-hop neighborhood density in `GARG-AML`) beats structure-only models and remains explainable without heavy black-box GNNs. [verified]
Within my solo build limits, I use a three-rung ladder—(1) deterministic rules, (2) windowed pandas + targeted NetworkX graph/context features, and (3) `HistGradientBoostingClassifier`—behind a pluggable `Scorer` interface supporting two built-in scorers (`rules`, gradient boosting) and at most one external HTTP scorer in week 6 if time allows. [opinion]
Sources & Decisions: D9, D9b, Deprez et al. survey (`arXiv:2405.19383`), GARG-AML (`arXiv:2506.04292`).

## RQ8: How do I evaluate honestly?
Answer:
Because laundering is ~0.10% of rows, raw accuracy (~99.89% when always predicting normal) is misleading, so I evaluate with `PR-AUC` (`average_precision_score`), precision, recall, and recall at `0.1%` and `0.5%` alert rates on a chronological `60/20/20` split sorted by `Timestamp` (plus ring-aware splits in Experiment B). [measured]
My two-column baseline (`Amount Paid`, `Payment Format`) achieved `PR-AUC ~0.0229` (~20x the ~0.0011 random baseline) and `0.0` precision/recall at a `0.5` cutoff on validation, which serves as a floor while my Week 1 rules baseline sets the real target before touching the test set. [measured]
Sources & Decisions: D10, scikit-learn common pitfalls & evaluation docs, Day 3 baseline run.

## RQ9: What decision model fits, and what do false positives cost?
Answer:
Like Stripe Radar's tiered actions, I map risk to `allow`, `step-up`, and `hold`, evaluated in strict priority order (`hold` -> `step-up` -> `allow`) so high-risk signals are never overridden by low-risk defaults and all matching reason codes are returned. [opinion]
False positives block legitimate family transfers, merchants, or thrift payouts, so thresholds (`T_hold` for a validation precision target, `T_step_up` within an alert-rate budget) are calibrated strictly on validation data per scorer and version. [opinion]
Sources & Decisions: D11, Stripe Radar rules reference.

## RQ10: What should a generic risk API look like?
Answer:
The v0 FastAPI contract exposes `POST /v0/risk/evaluate` (for single-transaction decisions), `POST /v0/events` (ingest and CSV backfill), `POST /v0/decisions/{id}/outcome` (analyst feedback), and `GET /v0/rings/{id}` (dashboard ring lookup). [opinion]
Callers authenticate via API/bearer token, pass `idempotency_key` in a header and `feature_schema_version` in payloads, and receive `decision` (`allow` | `step-up` | `hold`), `score`, `reasons`, `ring_id`, and `scorer` metadata (`name`, `version`), with timeouts and fallback to the default scorer. [opinion]
Sources & Decisions: D12, D9b, FastAPI docs, Stripe API idempotency ideas.

## RQ11: Which stack and architecture?
Answer:
I chose Option A—PostgreSQL + NetworkX behind a ports-and-adapters layout with a pluggable `Scorer` strategy—over Option B (adding Neo4j) to avoid dual-database sync bugs and extra RAM/ops overhead on a solo build. [opinion]
To avoid scanning 5M+ rows per request or causing train/serve skew, one shared feature module combines periodic batch baseline snapshots in PostgreSQL with bounded recent rolling-window subgraphs (using pandas for training windows and NetworkX only for small candidate cycles/rings). [opinion]
Sources & Decisions: D13, Day 3 review notes.

## RQ12: What is my unique angle, and what proof will recruiters see?
Answer:
My unique angle is pairing graph-based mule ring detection with Nigerian device/identity signals (`BVN`/`NIN` context, device binding, `NIP` rails) inside a generic inline `allow` / `step-up` / `hold` API that any payment app can call. [opinion]
Recruiters will see reproducible `PR-AUC` and alert-budget benchmarks on unmodified IBM data plus an ablation study on synthetic data, automated `pytest` suites, a live demo integrated with a second payment app, and an analyst ring-review dashboard. [opinion]
Sources & Decisions: D3, D4, D6, D8.

## RQ13: What can go wrong (legal, ethical, technical)?
Answer:
Legally and ethically, solely automated `hold` decisions that freeze funds implicate data-subject rights to human intervention, explanation, and contestation under Nigeria's NDPA 2023 (s.37, s.65), so v0 routes holds to human review with clear reason codes, minimizes/hashes identifiers, excludes demographics, and states it is not legal advice or compliance certified. [unverified]
Technically, major risks include future data leakage, train/serve feature drift, unverified date spans on short datasets, exponential cycle-search blowups on dense graphs, and unsafe deserialization (`pickle`), which I mitigate via time splits, shared feature code, bounded candidate subgraphs, and safe model loading. [opinion]
Sources & Decisions: D14, NDPA 2023 & GAID rows in SOURCES.md, Python `pickle` docs, Day 3 review notes.

## What I still do not know
- **GAP — Exact NDPA 2023 & GAID statutory verification:** I still need to personally re-read NDPA 2023 (s.27(1)(g), s.28, s.30, s.34(1)(a)(viii), s.37(1)–(3), s.65) and NDPC GAID 2025 (Art 3(2), 18(1)(f), 28(3), 41, 43) in the official gazette PDFs before changing their `[unverified]` tags, and decide whether `hold` should be human-confirmed rather than automated. [unverified]
- **GAP — `HI-Small_Trans.csv` full sorted date span:** I checked the first 200k rows (~3.5 days), so I still need to check the min/max `Timestamp` across the entire sorted 5.08M-row file before finalizing 7-day or 30-day rolling feature windows. [unverified]
- **GAP — Unresolved Day 1 Nigerian statistics:** Still need to confirm the exact NIBSS POI portal count (`3,417` vs. `13,417`), the exact base period for Q1 2025 fraud losses, and primary NIBSS/CBN report URLs (keeping unconfirmed figures out of `README.md`). [unverified]
- **GAP — Stripe Radar minor doc details:** Still need to confirm in the Stripe Radar docs whether "Reroute" exists as an action and exact null-attribute evaluation rules. [unverified]
