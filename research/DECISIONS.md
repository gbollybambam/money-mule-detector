# Decisions Log

## D0: Project name and license
- **Question:** What do I call the project, and which license do I use for my own code?
- **Options:**
  - Name A: `money-mule-detector` (clear and easy to search, though generic) [opinion]
  - Name B: a shorter graph/risk name (such as `mule-graph-risk`, or rename later if needed) [opinion]
  - License A: MIT (short, simple, permissive) [opinion]
  - License B: Apache-2.0 (permissive, includes an express patent grant) [opinion]
  - License C: no license (others cannot legally reuse the code) [opinion]
- **Choice:** Name: `money-mule-detector` (working name). License: MIT (matches `LICENSE` in the repo root; covers my code only, not third-party datasets or papers). [opinion]
- **Why:** The name tells recruiters and other developers what the project does right away without guessing. MIT is short and permissive, so people can read, run, and build on the code easily. [opinion]
- **What would change my mind:** If the project expands noticeably beyond mule detection (such as identity signals, risk decisions, and multi-app API integration) and a sharper name fits better, I can rename it. If I bring in a dependency under a copyleft license (like GPL/AGPL) that requires compatible licensing, I would reconsider. [opinion]
- **Date:** 2026-11-25

## D1: Four transaction graph patterns to detect
- **Question:** Which 4 patterns will I detect first?
- **Options:** The eight patterns in the IBM paper: fan-in, fan-out, bipartite, stack, random, cycle, scatter-gather, gather-scatter.
- **Choice:** Fan-in, fan-out, cycle, scatter-gather.
- **Why:** Fan-in and fan-out are simple shapes that work with rules first. Cycle and scatter-gather show money being layered across accounts. Four patterns is enough for one person to build well.
- **Risk I found in review:** Honest users also make these shapes. Payroll is a fan-out. A market seller is a fan-in. Nigerian thrift groups like ajo or esusu may look like cycles [opinion, check this]. The shape alone is not enough. I also need amount, speed and account age.
- **What would change my mind:** If a pattern is too rare in the data, or gives too many false alerts even with amount, speed and account age, I will swap it for another pattern.
- **Date:** 2026-11-26

## D2: Nigerian signals to model
- **Question:** Which Nigerian identity and device signals will I model?
- **Options:** shared device, BVN reuse, new-account bursts, fast pass-through, agent cash-out.
- **Choice:** One device used on accounts of different people. New accounts that appear together. Money that passes through fast. BVN is context only, not proof.
- **Why:** One BVN on many accounts is normal. It is one person. A device or phone shared across different people is a stronger warning. CBN rules on device binding and new accounts point at the same signals.
- **Honest data rule:** My generator makes the data, so it can make the answer too easy. If I plant shared devices only in mule rings, the model will learn the trick. I will add honest cases, like a family sharing one phone, plus noise.
- **What would change my mind:** If a signal adds noise and does not separate rings from normal users, I will drop it or swap it for agent cash-out.
- **Date:** 2026-11-26

## D3: One-sentence thesis
- **Question:** What is my thesis in one sentence?
- **Options:**
  - A (broad): A fraud-risk service should follow money trails because AI can fake a person.
  - B (product): An API that finds mule rings from transaction graphs and shared device and ID signals, and returns allow, step-up or hold with reasons.
  - C (narrow): A batch tool that helps fraud analysts investigate rings after the fact, with no live decisions.
- **Choice:** B. DRAFT: "AI can fake a person, but it cannot hide the money trail. My API finds mule rings from transaction graphs and shared device and ID signals, then returns allow, step-up or hold, with reasons."
- **Why:** The $129M case shows attackers fooling people but still leaving a trail across accounts and crypto. Nigerian rules already push for device and ID checks. I will not claim to detect deepfakes.
- **Test:** Say it in 15 seconds. Change any word you would not say.
- **What would change my mind:** If graph features plus identity signals do not beat simple rules in my tests, I will narrow it to option C.
- **Date:** 2026-11-26

## D4: Main user persona
- **Question:** Who is my main user: a fraud analyst or a developer integrating the API?
- **Options:**
  - Option A: Developer integrating the API (calls the risk service from apps like PayMesh and a second demo app to score transactions and act on allow/step-up/hold decisions) [opinion]
  - Option B: Fraud analyst (uses the dashboard to inspect mule rings, graph links, and alert reasons during investigations) [opinion]
- **Choice:** Developer integrating the API as the primary user, with the fraud analyst dashboard supporting review and inspection of flagged rings. [opinion]
- **Why:** Making the integrating developer the primary user keeps the core product focused on a clean, reusable risk API that multiple apps can call to enforce allow, step-up, or hold decisions inline. At the same time, including clear reason codes and a ring graph view helps analysts understand why a transaction or cluster was flagged rather than treating the score as a black box. Starting with one clear primary persona helps me stay focused within my solo build timeline. [opinion]
- **What would change my mind:** If during prototyping I find that graph-level ring inspection and analyst review workflows are far more compelling or easier to demonstrate clearly than inline API integration across two demo apps, I would flip the primary focus to the fraud analyst. [opinion]
- **Date:** 2026-11-26

## D5: Two separate experiments and postponed Elliptic
- **Question:** Which datasets will I use, and why postpone Elliptic?
- **Choice:** Run two separate experiments—Experiment A on IBM AML-Data (`HI-Small_Trans.csv`) alone (rules vs. graph features vs. model, no invented columns) and Experiment B on my own generator (Nigerian signals plus the `allow` / `step-up` / `hold` decision engine with honest cases and noise); postpone Elliptic. [opinion]
- **Why:** Keeping IBM data separate preserves an uncontaminated public benchmark and avoids `CDLA-Sharing-1.0` share-alike obligations on modified data (`Additions` vs. `Results` in Sec 1 & Sec 3.1). Elliptic is a Bitcoin transaction graph with pre-computed anonymous features, so adding it now would slow down my core fiat mule-ring build. [verified]
- **Data note:** `HI-Small_Trans.csv` is not sorted by timestamp in row order, so I must sort by `Timestamp` before any time split. [verified]
- **What would change my mind:** If I need a second public benchmark to test transferability across distinct graph topologies after the core API works, I would revisit Elliptic. [opinion]
- **Date:** 2026-11-30

## D6: Top 5 gaps and my edge against Mule-Hunt
- **Question:** What are the top 5 gaps in existing work, and what is my edge over `Mule-Hunt`?
- **Choice:** Top 5 gaps: (1) missing Nigerian regulatory/identity context (BVN/NIN linkage, device binding, new-account caps) and live payment gating (note: `Sentinel` models shared devices, so the gap is Nigerian context and live gating rather than device sharing alone); (2) no inline `allow` / `step-up` / `hold` API decisions with reason codes; (3) missing licenses and real tests in several repos (`Sentinel`, `mm-backend`); (4) uncalibrated or overly optimistic metrics on synthetic/imbalanced data; (5) heavy multi-service or GNN setups that are hard to explain or integrate across apps. [opinion]
- **Why:** `Mule-Hunt` already has honest metrics, ring-aware splits, tests, an MIT license, an API, and a dashboard, so my edge cannot just be having an API and metrics. My edge is Nigerian signals and rules, inline `allow` / `step-up` / `hold` decisions with reason codes, a generic API other apps can call, and a lean design I can explain end to end. [opinion]
- **What would change my mind:** Benchmark evidence showing that a heavier model or different API contract clearly outperforms a lean explainable pipeline. [opinion]
- **Date:** 2026-11-30

## D7: Reuse vs. build myself (with license rule)
- **Question:** What will I reuse, and what will I build myself?
- **Choice:** Reuse `NetworkX`, `scikit-learn`, `FastAPI`, `PostgreSQL`, public datasets (`IBM AML-Data`), and evaluation concepts like ring-aware splits; build the feature pipeline, decision policy, API contract, synthetic generator, tests, and dashboard myself. [opinion]
- **Why:** Reusing battle-tested libraries saves time on standard plumbing while keeping core risk logic, explanations, and system design under my direct control. I will not copy code from unlicensed repos (`Sentinel`, `mm-backend`), and if I reuse any code from `Mule-Hunt` (MIT), I will keep its copyright and license notice. [opinion]
- **What would change my mind:** Finding an MIT/Apache-licensed helper that solves a narrow subproblem cleaner and safer than a custom implementation. [opinion]
- **Date:** 2026-11-30

## D8: Honesty checklist for synthetic data
- **Question:** How will I stay honest about synthetic data?
- **Choice:** Enforce a testable checklist: (1) no special fixed amount for mule transfers (my `Mule-Hunt` teardown showed a fixed `₹9,999` amount pushed edge AUC near `1.0`); (2) include honest shared-device cases (families, POS agents) and noise on normal accounts; (3) evaluate with both a ring-aware split and a time split; (4) report precision, recall, and `PR-AUC` (`AUC-PR`) as primary metrics, with `ROC-AUC` only as secondary context; (5) show ablation results with and without identity/device signals; (6) state clearly in `README.md` that Experiment B uses synthetic data with no real-world accuracy claim. [opinion]
- **Why:** Synthetic generators easily leak planted labels through unrealistic shortcuts or inflate metrics under heavy class imbalance. Following a strict checklist keeps benchmark claims credible and reproducible. [opinion]
- **What would change my mind:** Access to anonymized institutional transaction data with verified ground truth. [opinion]
- **Date:** 2026-11-30

## D9: Detection ladder levels
- Question: Which ladder levels will I build for `money-mule-detector`?
- Choice: Build a three-level detection ladder—(1) deterministic rules, (2) graph and context features, and (3) a gradient boosting tabular model—rather than starting with heavy graph neural networks or network embeddings. [opinion]
- Why: Rules and graph/context features give fast, transparent reason codes and clear baselines, while gradient boosting captures non-linear feature interactions on tabular features without adding heavy deep-graph training complexity before the core API works. [opinion]
- What would change my mind: If the core API, rules, features, and gradient boosting baseline are complete and a specific benchmark or post-MVP experiment shows deeper graph models are needed, I would revisit them then. [opinion]
- Date: 2026-12-02

## D9b: Pluggable scorer scope and boundaries
- Question: Should the detector support pluggable scorers (`yes` or `no`), and how far should that pluggability go in v0?
- Choice: **Yes**—use the Strategy pattern behind a `Scorer` port (`name`, `version`, `score(event, features)`), scoped to **swappable scoring/model strategies** (default baseline/model scorer vs. alternative/custom scorers or future marketplace models), while keeping **core safety & decision enforcement** (`hold` -> `step-up` -> `allow` priority order, threshold calibration from the validation set, input validation, and reason-code formatting) inside the core decision engine rather than handing full decision authority to untrusted external plugins. [opinion]
- Why: Allowing pluggable scorers lets developers use the default model or swap in stronger models without rewriting the API or ports-and-adapters core, while keeping priority rules and validation outside untrusted plugins protects safety, consistency, and model-artifact security. [opinion]
- What would change my mind: If a future model marketplace requires custom post-processing or marketplace-specific metadata contracts, I would extend the scorer output contract cleanly while keeping core `hold` -> `step-up` -> `allow` safety guarantees intact. [opinion]
- Date: 2026-12-03

## D10: Baseline success bar and evaluation protocol
- Question: What are the exact evaluation metric, data split, and baseline score our detector must beat?
- Choice: Use `PR-AUC` (`average_precision_score`) as the primary evaluation metric (alongside precision and recall at validation-tuned thresholds rather than raw accuracy), evaluate on `HI-Small_Trans.csv` sorted by `Timestamp` and split `60%` train / `20%` validation / `20%` test chronologically, and beat the two-column (`Amount Paid`, `Payment Format`) `HistGradientBoostingClassifier` baseline (`PR-AUC ~0.02293`, `0.022925844076248474`; `precision = 0.0`, `recall = 0.0` at default `0.5` threshold on the validation slice). [verified]
- Why: Raw accuracy (~99.89% when always predicting non-laundering) is misleading under severe class imbalance, chronological splitting prevents future leakage, and recording the exact two-column baseline gives a concrete benchmark to measure gains from graph features, context signals, and model upgrades. [verified]
- What would change my mind: If an audit uncovers a bug in the timestamp sort, label mapping, or baseline pipeline—or if we add a separate ring-aware / synthetic evaluation suite alongside it—I would update the recorded baseline and log the revision explicitly. [opinion]
- Date: 2026-12-02

## D11: Action triggers and threshold calibration
- Question: What triggers each action (`allow`, `step-up`, `hold`), and where do score thresholds come from?
- Choice: Evaluate in risk priority order (`hold` -> `step-up` -> `allow`) and collect all matching reason codes. Trigger `hold` on high-severity mule rules or model score >= `T_hold`; trigger `step-up` (if not held) on moderate risk rules or `T_step_up <= score < T_hold`; default to `allow` otherwise. Choose `T_step_up` and `T_hold` on the validation set only, never on the test set. [opinion]
- Why: High-risk mule rings should not be overridden by low-risk defaults or stopped at the first rule before collecting full reason codes, and tuning thresholds on the validation set preserves an uncontaminated test evaluation. [opinion]
- What would change my mind: If live/simulated operational feedback shows that specific hard rules or threshold trade-offs create excessive friction on legitimate users or miss key mule patterns, I would re-tune on the validation set (and log the change). [opinion]
- Date: 2026-12-02

## D12: API contract v0 and second-app integration
- Question: What is the v0 API contract for single-transaction risk evaluation, and how does a second application call it?
- Choice: Expose a synchronous HTTP JSON endpoint (`POST /v0/risk/evaluate`) over HTTPS using FastAPI/Pydantic request and response models, authenticated via API key / bearer token and supporting an `idempotency_key` header or body field. A second application (such as a payment gateway, checkout/transfer service, or bank app) sends a `POST` request with `event` (transaction fields) and optional `context` (device, IP, account age, BVN/NIN verification flags), and receives a JSON response containing `decision` (`"allow" | "step-up" | "hold"`), `score` (`0.0`–`1.0`), `reasons`, `ring_id` (string or `null`), and `scorer` metadata (`name`, `version`). [opinion]
- Why: A clean JSON request/response contract with idempotency and explicit `decision` + `reasons` + `ring_id` makes integration straightforward for external apps while keeping graph/context extraction and decision enforcement decoupled from the caller's internal schema. [opinion]
- What would change my mind: If integrating apps require batch throughput or asynchronous webhook callbacks for slow graph/external lookups, I would add a batch or async job endpoint alongside `POST /v0/risk/evaluate` rather than breaking v0. [opinion]
- Date: 2026-12-03

## D13: Stack and architecture for v0
- Question: Which graph/storage stack and feature-computation strategy should power the v0 money-mule risk API, and how do they compare to adding Neo4j?
- Choice: Choose **Option A (PostgreSQL + NetworkX)** behind a **ports-and-adapters** architecture with a **pluggable `Scorer` strategy**, using a **hybrid feature strategy** of **periodic batch precomputed baselines** plus **bounded recent rolling-window graph slices** (never scanning the full multi-million-row graph per request), rather than **Option B (adding Neo4j)** in v0. [opinion]
- Why: Option A avoids two-database synchronization overhead, extra memory/hosting costs, and early operational complexity for a solo build, while bounded rolling windows + batch snapshots keep latency fast and capture recent pass-through and burst behavior without full-dataset recomputation on every call. [opinion]
- What would change my mind: If real-world query patterns or multi-hop traversal requirements outgrow bounded in-memory NetworkX slices and batch Postgres snapshots—or if a live shared graph database becomes operationally necessary—I would implement a Neo4j graph-store adapter behind the existing port and benchmark it against Option A. [opinion]
- Date: 2026-12-03

## D14: Privacy, ethics, and system limits (NDPA 2023 alignment)
- Question: What are the ethical boundaries, privacy safeguards, and operational limits of our money-mule risk API, especially regarding automated `hold` decisions under the Nigeria Data Protection Act (NDPA) 2023?
- Choice: Treat every automated `hold` decision as an **interim preventive hold routed to mandatory human analyst review**—never a final, unappealable automated lockout—paired with human-readable reason codes (`reasons`) so integrating apps can support human intervention, customer explanation, and contestation (aligned with NDPA 2023 Section 37(3) safeguards and transparency principles). Enforce data minimization (hash/tokenize sensitive identifiers, avoid storing unnecessary PII), exclude sensitive demographic attributes from model features, and document explicit system limits (risk scores indicate statistical/structural risk, not legal proof of crime). [verified]
- Why: Under NDPA 2023 Section 37, solely automated decisions with significant financial impact (such as holding funds) require safeguards for human intervention, expressing one's view, and contesting the outcome; combining interim holds with mandatory human review, explainable reason codes, and strict feature/data boundaries protects legitimate users from false-positive lockouts while preserving fast fraud prevention. [verified]
- What would change my mind: If integrating institutional partners or legal/compliance counsel require additional audit trails, retention windows, or formal contest-workflow webhooks in the API contract, I would add dedicated human-review disposition and appeal endpoints to v1. [opinion]
- Date: 2026-12-03

## Idea note (2026-12-01): pluggable scorer
- **Idea:** The scoring model is one swappable step. The platform keeps the graph features, decision engine, API, and dashboard. My model is the default; others can plug in theirs through a defined contract.
- **Effect on earlier decisions:** None are changed. It fits D3 and D4, adds a possible gap to D6, and will be decided in Day 3 (D9b and D12).
- **Status:** Open. Not adopted yet.

---

## D9b Addendum (Day 4 Review — External Scorer Security & Privacy Risks)
- **SSRF risk:** Allowing the server to call an arbitrary external scorer URL introduces Server-Side Request Forgery (SSRF) if an attacker points the endpoint at internal services or cloud metadata IPs. Any future external scorer URL must be admin-configured via allowlist, require HTTPS, and block private/loopback/link-local IP ranges.
- **Privacy & cross-border transfer risk:** Sending transaction and device/identity features to a third-party scorer endpoint exposes personal data to an external processor and may constitute a cross-border data transfer restricted under Nigeria's NDPA 2023 Part VIII (Sections 41–43). [unverified — verify exact NDPA Part VIII conditions in official gazette] In v0, no real customer PII leaves the service; any future external scorer integration requires data minimization, strict processor terms, and verified NDPA Part VIII compliance.

## D11 / D14 / README Contract Note (Day 4 Review)
- **Advisory vs. enforcement boundary (to include in `README.md`):** `money-mule-detector` advises (`allow`, `step-up`, `hold`), and the calling payment app enforces. Because Nigerian instant transfers (`NIP`) settle in seconds, the integrating app must decide how to pause or delay a transfer before settlement when it receives a `hold` or `step-up` response, and route `hold` cases to human analyst review.

## D15: Schedule, Hours Alignment & Scope Cut Order (Day 4 Review)
- **Context:** My realistic weekly time budget is `10–15` hours/week. The original 7-week draft assumed `15–20` hours/week (~105 hours, or ~160 hours with my 50% buffer), which requires `10–16` weeks without cuts, and Weeks 2 and 3 were overloaded.
- **Options:**
  - **Option A (Stretch to 10 weeks):** Keep all original deliverables (external HTTP scorer, second demo app, interactive ring graph view) and extend the build timeline to 10 weeks at `10–15` hours/week.
  - **Option B (Keep 7 weeks and cut non-core extras):** Keep a tight 7-week build at `10–15` hours/week by cutting non-core items in strict order: (1) drop the external HTTP scorer from v0, (2) replace the full second demo app with a `curl` script and Postman collection calling the live API, and (3) ship a ring-members table in the dashboard first before adding a visual graph canvas.
- **Decision:** **Option B (7 weeks at 10–15 hours/week with strict cuts).**
- **Why:** Finishing a smaller, rock-solid core in 7 weeks (rules, graph/context features, gradient boosting, FastAPI + Postgres endpoints, tests, and a clean dashboard) gives me a working, deployed portfolio project sooner without burning out or stalling on nice-to-haves.
- **Week 2 Checkpoint:** At the end of Week 2, if the feature-based model does not beat my Week 1 rules baseline on validation `PR-AUC`, cut complex graph ambitions and double down on strong tabular/window features and clean API/decision engineering.

## D16: Gate override and the spent test split
- **Question:** The W2-T4 gate said not to run the test split. It was run for the two-column model. What does that change?
- **Options:** (A) record it, and treat the test split as spent for Experiment A; (B) hide it; (C) re-run after tuning.
- **Choice:** A. Experiment A reports one test result for the two-column model. Any later Experiment A model has no clean test. New claims need a new holdout.
- **Why:** The override cannot be undone. Honest records are worth more than a clean-looking history.
- **Lesson:** If I want to override a gate, I write the reason in DECISIONS.md before I run anything.
- **Date:** 2026-12-19

## D17: Outcome of Week 2 and the next step
- **Question:** Window volume features did not help. What do we do?
- **Options:** (A) Diagnose first (T6), then build the product (decision engine and API) with the gradient boosting scorer as the default. Run a time-boxed structural-features experiment later, only if time allows; (B) Spend 1 to 2 more weeks on graph features now (distinct counterparties, cycles); (C) Drop the graph claim now and reframe the project around the decision API.
- **Choice:** A. Diagnose first (T6), then build the product (decision engine and API) with the gradient boosting scorer as the default. Run a time-boxed structural-features experiment later, only if time allows.
- **Why:** The API and decision engine work with any scorer, so product work is not blocked by model strength. A working API is visible early. The graph claim stays untested, not disproven.
- **What would change my mind:** T6 shows a bug that makes the features unfair. Then I fix it first.
- **Date:** 2026-12-19

## Decision drafts (edit before saving; these are proposals)

### D16: Gate override and the spent test split
- Question: The W2-T4 gate said not to run the test split. It was run for the two-column model. What does that change?
- Options: (A) record it, and treat the test split as spent for Experiment A; (B) hide it; (C) re-run after tuning.
- Choice: A. Experiment A reports one test result for the two-column model. Any later Experiment A model has no clean test. New claims need a new holdout.
- Why: the override cannot be undone. Honest records are worth more than a clean-looking history.
- Lesson: if I want to override a gate, I write the reason in DECISIONS.md before I run anything.
- Date:

### D17: Outcome of Week 2 and the next step
- Question: Window volume features did not help. What do we do?
- Choice (decided by me): Keep the roadmap order (Weeks 3 to 10) as it is. Run the structural graph feature experiment as the LAST phase, after everything else on the roadmap is built.
- Why: I want the product built first. The experiment must test my planned features, not substitutes.
- Consequence: Until that phase is done, the README does not claim that graph features improve detection. Weeks 4 to 6 build the live feature path so a new feature set is a new feature_schema_version, not a rewrite. [confirm]
- What would change my mind: W2-T6 finds a bug that makes the v1 features unfair. Then I fix that first.
- Date:

## Deviation: W2-T2 feature set
- Planned (D9 rung 2, Day 3 feature table): in_out_degree_ratio_24h, unique_counterparties_24h, two_hop_density_24h, short_cycle_count_24h, local_pagerank_24h, plus device and identity signals.
- Delivered: six volume and timing features: sender_count_1h, sender_count_24h, receiver_count_1h, receiver_count_24h, receiver_pass_through_ratio_2h, sender_seconds_since_previous.
- Who changed it: the advisor chat (Claude). It wrote W2-T2 with structural features out of scope, and called the volume features "graph and window" features. It was not flagged as a deviation from D9.
- Effect: Week 2 tested volume features. It says nothing about graph structure.
- Status: the planned experiment is restored as the final roadmap phase (D17).

## Tag message for v0.2.0 (suggestion)
v0.2.0: Experiment A closed. Two-column model: test PR-AUC 0.040, about 22x random. Window volume features did not improve validation.


## F1: Currency is a strong shortcut (2026-12-19)
- Finding: Seed 42, validation AP. amount+format 0.0240. Plus payment_currency 0.0529. Currency plus six volume features 0.0432. Six features without currency 0.0201.
- Meaning: the real cheap floor is amount + format + currency. The volume features lowered it. One seed only.
- The locked PR-AUC target (0.025) was set against the weaker floor. I do not edit it. It is no longer a meaningful bar.

## F2: Late-data tail in the IBM file (2026-12-19)
- Finding: after about day 10.6 the file has 864 rows (bins 7 to 10). 510 are laundering (58% to 67%).
- Meaning: the test split contains this tail. It holds about 28% of the test positives. [hypothesis: normal activity stops and laundering continues; check timestamps and the patterns file]
- Rule: report results with and without the tail, and by time regime.

## F3: Warm-up (2026-12-19)
- Finding: 36.6% of train rows are in the first 24 hours. Positive share there: 0.029%.
- Meaning: truncated windows can teach "low counts mean normal".
- Rule: decide warm-up handling before the structural experiment (drop those rows from training, or flag them).
