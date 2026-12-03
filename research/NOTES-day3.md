# Day 3 Notes — Detection Ladder, Baseline Evaluation, Decision Engine, API & Ethics

Status: updated after review on 2026-12-03. Changes from the first version are marked **[amended]**.

## Blank-Page Recall Summary (From Day 2)

- **Thesis:** Combine transaction graph structure with local device and identity context (BVN/NIN verification flags, account age, shared device IDs) to detect multi-hop money-mule rings and return `allow`, `step-up`, or `hold` decisions with explainable reason codes.
- **Data & Research Anchors:**
  - `IBM AML-Data` (`HI-Small_Trans.csv`, ~5.08M rows, ~0.102% laundering rate, `CDLA-Sharing-1.0`): rows are **not** sorted chronologically by default and must be sorted by `Timestamp` before splitting.
  - `GARG-AML` (`arXiv:2506.04292`): interpretable 2-hop neighborhood density distinguishes scatter-gather and gather-scatter smurfing patterns without black-box graph neural networks.
  - `Deprez et al.` (`arXiv:2405.19383`): combine entity/node attributes with network features, evaluate extreme class imbalance with `PR-AUC`, and enforce strict time/group splits to prevent data leakage.

---

## Block 3.1: Detection Ladder & Candidate Features

### Core Reading Takeaways

- **Network features (`arXiv:2405.19383`):** Graph structure exposes multi-hop fund movement (fan-in, fan-out, pass-through chains, short cycles) that single-row transaction attributes miss. Combining entity attributes with structural graph features improves discrimination.
- **NetworkX (`DiGraph`, `in_degree`, `out_degree`, `simple_cycles`, `pagerank`):**
  - `DiGraph` models directed money flows (`sender -> receiver`).
  - `in_degree` / `out_degree` (unweighted and amount-weighted) run fast in $O(1)$ / $O(\text{deg})$ and capture fan-in/fan-out asymmetry.
  - `pagerank` computes iterative structural centrality over a graph slice.
  - `simple_cycles` enumerates elementary cycles (Johnson's algorithm) and can blow up exponentially on dense graphs. So cycle checks must be restricted to **bounded recent time windows and small hop depths** (e.g., 2–4 hops) rather than run globally across millions of edges.

### Two experiments **[amended]**

- **Experiment A (IBM data only):** features 1 to 7 and 10.
- **Experiment B (my own generator):** adds features 8 and 9 and the BVN/NIN flags. IBM data has no device IDs, account creation dates, or BVN/NIN flags.

### Candidate Feature Table (10 Features + Leakage Guardrails) **[amended]**

| # | Exp. | Feature Name | What It Captures | How to Compute It (Strictly $\le t_{\text{event}}$) | How It Could Leak the Future |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | A | `in_out_degree_ratio_24h` | Fan-in vs. fan-out asymmetry (collector vs. distributor behavior) | $\frac{\text{in\_degree}_{24\text{h}}(u) + 1}{\text{out\_degree}_{24\text{h}}(u) + 1}$ on subgraph of edges in $[t - 24\text{h}, t)$ | Computing degrees across the entire dataset or including edges with $\text{timestamp} > t$ |
| 2 | A | `pass_through_ratio_2h` | Rapid mule forwarding (funds received and immediately sent out) | $\frac{\sum \text{out\_amount}_{[t-2\text{h}, t]}}{\sum \text{in\_amount}_{[t-2\text{h}, t]} + \epsilon}$ for account $u$. **Per currency, or convert first.** | Measuring outbound transfers occurring *after* $t$ when scoring an inbound transfer at time $t$ |
| 3 | A | `median_hold_time_sec_24h` | Speed at which incoming funds leave an account | Median time delta between incoming edge and subsequent outgoing edge for $u$ within $[t - 24\text{h}, t)$ | Pairing an incoming edge at $t$ with an outgoing edge at $t + \Delta t$ during offline feature generation |
| 4 | A | `unique_counterparties_24h` | Sudden burst in distinct senders or recipients | Count of distinct neighbors in $N_{\text{in}}(u) \cup N_{\text{out}}(u)$ over $[t - 24\text{h}, t)$ | Counting distinct counterparties over the full validation/test horizon |
| 5 | A | `two_hop_density_24h` | Smurfing / scatter-gather 2-hop neighborhood concentration (`GARG-AML` inspired) | Ratio of observed edges to possible edges in the 2-hop ego-graph around $(u, v)$ over $[t - 24\text{h}, t)$ | Building the 2-hop ego-graph from future edges after $t$ |
| 6 | A | `short_cycle_count_24h` | Round-tripping / wash loops returning funds toward origin | Count of bounded cycles (length $\le 4$) touching $u$ or $v$ inside the $[t - 24\text{h}, t)$ subgraph | Running `simple_cycles` across the entire unwindowed graph |
| 7 | A | `local_pagerank_24h` | Relative structural centrality inside the recent active transfer subgraph | `nx.pagerank` on the bounded $[t - 24\text{h}, t)$ weighted `DiGraph` slice | Running PageRank once on the full train+val+test graph |
| 8 | B | `shared_device_account_count_7d` | Multiple accounts operating from the same physical device (mule farm signal) | Count of distinct `account_id`s seen on `device_id` in $[t - 7\text{d}, t]$ (synthetic/context layer) | Counting accounts linked to `device_id` in future days after $t$ |
| 9 | B | `account_age_days` | Newly opened/recruited mule accounts bursting immediately | $(t_{\text{event}} - t_{\text{account\_created}})$ in days | Using current wall-clock date instead of event timestamp $t_{\text{event}}$ |
| 10 | A | `amount_vs_sender_p95_30d` | Abnormal transfer size relative to sender's own prior history | $\frac{\text{amount}_t}{\text{P95}(\text{amounts}_{[t-30\text{d}, t)}) + \epsilon}$ on past history only. **Per currency, or convert first.** | Computing sender percentiles across all rows (including future spikes) |

### How to build the features **[amended]**

- **TODO:** Check the date span of `HI-Small_Trans.csv`. If it covers only a few weeks, the 7-day and 30-day windows will not work. [check it]
- **Training:** Use fast grouped time windows in pandas. Building a NetworkX graph for each of 5M rows will never finish.
- **NetworkX:** Use it only for cycles and ring-finding on small candidate groups.
- **One feature function:** Training and live scoring must use the same feature code. Otherwise they drift apart. This is called train/serve skew.

### Decision D9

```markdown
## D9: Detection ladder architecture
- Question: Which detection ladder levels will we build for the v0 money-mule detector?
- Choice: Build a three-rung detection ladder: (1) deterministic hard/soft rules for obvious compliance and high-confidence mule patterns, (2) windowed graph + local context features (pass-through velocity, degree asymmetry, bounded 2-hop/cycle structure, account age, shared device, BVN/NIN flags), and (3) a tabular gradient-boosted tree model (`HistGradientBoostingClassifier`) trained on those features. [opinion]
- Why: Combining interpretable rules, domain-grounded graph/context features, and fast tabular boosting gives strong transparency, low latency, and reliable tabular performance without the complexity and tuning fragility of full GNNs in v0. [opinion]
- What would change my mind: If validation PR-AUC plateaus despite rich windowed graph features and a lightweight graph embedding or GNN demonstrably improves validation PR-AUC on ring-aware and time-split benchmarks without breaking latency budgets, I would add a fourth rung. [opinion]
- Date: 2026-12-02
```

---

## Block 3.2: ML Minimum & Honest Evaluation

### Core Reading Takeaways

- **Data leakage (scikit-learn Common Pitfalls):** Always split data into train, validation, and test sets before fitting encoders, scalers, imputers, or graph aggregations. On timestamped transaction logs, split chronologically, never randomly.
- **Imbalanced metrics (Precision, Recall, PR-AUC):**
  - **Precision:** $\frac{TP}{TP + FP}$. Share of flagged transfers that are truly laundering.
  - **Recall:** $\frac{TP}{TP + FN}$. Share of all true laundering transfers that we catch.
  - **PR-AUC (`average_precision_score`):** Summarizes precision vs. recall across all probability cutoffs. Unlike raw accuracy, it does not reward predicting "not laundering" on 99.9% of rows.
- **`HistGradientBoostingClassifier`:** Histogram-based gradient boosting in scikit-learn that bins continuous features for fast training on millions of rows and natively supports category dtypes via `categorical_features="from_dtype"`.

### Baseline Experiment Results (`HI-Small_Trans.csv`, No Graph Features)

**Setup:** Columns `["Timestamp", "Amount Paid", "Payment Format", "Is Laundering"]`, sorted ascending by `Timestamp`, split 60% train / 20% validation / 20% test by time.

**Validation metrics** (all [measured]):

- Accuracy if I always say "not laundering": `0.9989346923062533` (~99.89%). This proves raw accuracy is a severe class-imbalance trap.
- PR-AUC: `0.022925844076248474` (~0.023). Random is about 0.0011, so this is about 20 times better than random. **[amended]** It is still weak, which is fine for a two-column model with no graph or account history.
- Precision (at p >= 0.5): `0.0`
- Recall (at p >= 0.5): `0.0` (because rare positive labels keep predicted probabilities below 0.5, so zero rows cleared the default 0.5 threshold).

### Decision D10 **[amended]**

```markdown
## D10: Baseline success bar and evaluation protocol
- Question: What are the exact evaluation metric, data split, and baseline score our detector must beat?
- Choice: Use `PR-AUC` (`average_precision_score`) as the primary evaluation metric (alongside precision and recall at validation-tuned thresholds rather than raw accuracy), evaluate on `HI-Small_Trans.csv` sorted by `Timestamp` and split `60%` train / `20%` validation / `20%` test chronologically. The two-column (`Amount Paid`, `Payment Format`) `HistGradientBoostingClassifier` baseline (`PR-AUC ~0.02293`, `0.022925844076248474`; `precision = 0.0`, `recall = 0.0` at default `0.5` threshold on the validation slice) is a floor, not the bar. [measured]
- Real bar: Beat my Week 1 rules baseline. I will write the numeric target before I look at the test set. Also report recall at fixed alert rates of 0.1% and 0.5% of transfers, because analysts work with alert budgets. [opinion]
- Why: Raw accuracy (~99.89% when always predicting non-laundering) is misleading under severe class imbalance, chronological splitting prevents future leakage, and recording the exact two-column baseline gives a concrete floor to measure gains from graph features, context signals, and model upgrades. Beating a two-column model is too easy to count as success. [measured]
- What would change my mind: If an audit uncovers a bug in the timestamp sort, label mapping, or baseline pipeline—or if we add a separate ring-aware / synthetic evaluation suite alongside it—I would update the recorded baseline and log the revision explicitly. [opinion]
- Date: 2026-12-02 (amended 2026-12-03)
```

---

## Block 3.3: Decision Model & Stripe Radar Comparison

### Stripe Radar vs. money-mule-detector Comparison

**Action mapping:**

- Stripe **Request 3DS** → `step-up` (challenge user with OTP, biometric, or extra verification before completing transfer).
- Stripe **Allow** → `allow` (permit transfer normally).
- Stripe **Block + Review** → `hold` (pause high-risk transfer immediately and route to human analyst review with reason codes).

**Evaluation order:** Stripe Radar evaluates Request 3DS → Allow → Block → Review and stops on decisive matches (meaning an early Allow rule skips Block/Review). **[amended]** My first draft also listed "Reroute". I must check the Stripe docs for it. Delete it if the docs do not show it. [unverified] For money-mule risk, allowing a broad allow rule to short-circuit a hold rule is dangerous. Our engine evaluates in strict risk-priority order (`hold` → `step-up` → `allow`) and collects all matching reason codes.

**Missing attributes:** Stripe Radar rule semantics may treat missing/null fields in a special way. [unverified until I find it in the docs] In our engine, handle missingness explicitly via dedicated checks (e.g., `MISSING_CONTEXT_SIGNAL`) and never let a missing value trigger `!=` or `NOT` matches by accident.

### Decision Table

| Risk Level | Action | Triggers & Reasons Shown |
| :--- | :--- | :--- |
| Low | `allow` | `score < T_step_up` and no escalation rule matched → `LOW_RISK_NORMAL` |
| Medium / Elevated | `step-up` | `T_step_up <= score < T_hold` OR moderate rules fire → `ELEVATED_SCORE_BAND`, `NEW_ACCOUNT_BURST`, `FAN_IN_OR_OUT_SPIKE`, `PARTIAL_PASS_THROUGH`, `MISSING_CONTEXT_SIGNAL` |
| High | `hold` | `score >= T_hold` OR high-severity mule rules fire → `HIGH_RISK_SCORE_BAND`, `SHARED_DEVICE_RING`, `RAPID_PASS_THROUGH_CHAIN`, `SHORT_CYCLE_DETECTED`, `BVN_NIN_MISMATCH_OR_FLAG` |

### Decision D11 **[amended]**

```markdown
## D11: Action triggers and threshold calibration
- Question: What triggers each action (`allow`, `step-up`, `hold`), and where do score thresholds come from?
- Choice: Evaluate in risk priority order (`hold` -> `step-up` -> `allow`) and collect all matching reason codes. Trigger `hold` on high-severity mule rules or model score >= `T_hold`; trigger `step-up` (if not held) on moderate risk rules or `T_step_up <= score < T_hold`; default to `allow` otherwise. [opinion]
- How thresholds are chosen: Set `T_hold` so validation precision is at least a target I choose. Set `T_step_up` to stay within an alert-rate budget. Use the validation set only, never the test set. [opinion]
- Per scorer: Scores from different scorers are not comparable. Every threshold belongs to one scorer and one version. [opinion]
- Why: High-risk mule rings should not be overridden by low-risk defaults or stopped at the first rule before collecting full reason codes, and tuning thresholds on the validation set preserves an uncontaminated test evaluation. [opinion]
- What would change my mind: If live/simulated operational feedback shows that specific hard rules or threshold trade-offs create excessive friction on legitimate users or miss key mule patterns, I would re-tune on the validation set (and log the change). [opinion]
- Date: 2026-12-02 (amended 2026-12-03)
```

---

## Block 3.4: API Contract & Pluggable Scorer

### Core Reading Takeaways

- **FastAPI request body & response model:** Pydantic `BaseModel` validates incoming JSON schemas and `response_model` enforces clean, typed output contracts.
- **Idempotency & webhooks (ideas only):** Supporting an idempotency key ensures retries from integrating payment services return the cached decision safely without duplicate side effects.
- **Strategy pattern & ports-and-adapters:** Keep core evaluation logic independent of HTTP, SQL, and ML model internals by defining a `Scorer` strategy port and storage/graph ports.
- **`pickle` security warning & ONNX overview:** Never unpickle untrusted or tampered files (pickle can execute arbitrary code during deserialization). ONNX provides a portable intermediate representation (IR) if cross-runtime model portability is needed later.

### 1. Request (`POST /v0/risk/evaluate`) **[amended]**

The idempotency key moves to a header: `Idempotency-Key: idem_tx_987654321`. The example uses `NIP`, a Nigerian scheme.

```json
{
  "request_id": "req_01JDT9X8K2M4N6P8Q0R2S4T6U8",
  "event": {
    "transaction_id": "tx_20261203_000145",
    "timestamp": "2026-12-03T12:05:30Z",
    "amount": 250000.00,
    "currency": "NGN",
    "channel": "bank_transfer",
    "payment_format": "NIP",
    "sender_account_id": "acct_sender_1042",
    "receiver_account_id": "acct_receiver_8891",
    "sender_bank_code": "058",
    "receiver_bank_code": "033",
    "narration": "invoice settlement"
  },
  "context": {
    "device_id": "dev_f91a8c20",
    "ip_address": "102.89.44.19",
    "sender_bvn_verified": true,
    "sender_nin_verified": true,
    "receiver_bvn_verified": false,
    "account_age_days": 14
  }
}
```

### 2. Response **[amended]**

```json
{
  "request_id": "req_01JDT9X8K2M4N6P8Q0R2S4T6U8",
  "transaction_id": "tx_20261203_000145",
  "decision": "hold",
  "score": 0.91,
  "reasons": [
    {
      "code": "SHARED_DEVICE_RING",
      "severity": "high",
      "detail": "Device dev_f91a8c20 is linked to 4 accounts with flagged activity."
    },
    {
      "code": "RAPID_PASS_THROUGH_2H",
      "severity": "high",
      "detail": "84% of incoming funds in the last 2 hours were forwarded outward."
    }
  ],
  "ring_id": "ring_042",
  "scorer": {
    "name": "mule-ladder-v0",
    "version": "0.1.0",
    "feature_schema_version": "1"
  },
  "evaluated_at": "2026-12-03T12:05:31Z"
}
```

### 3. Scorer Contract (Thinking Aid) **[amended]**

```python
from typing import Protocol


class Scorer(Protocol):
    name: str
    version: str
    feature_schema_version: str  # tells an external scorer which feature layout it gets

    def score(self, event: dict, features: dict) -> dict:
        """
        Return a scoring payload:
        {
            "score": 0.91,          # float in [0.0, 1.0]
            "ring_id": "ring_042",  # str or None
            "reasons": ["SHARED_DEVICE_RING", "RAPID_PASS_THROUGH_2H"],
        }
        """
        ...
```

### Decision D12 **[amended]**

```markdown
## D12: API contract v0 and second-app integration
- Question: What is the v0 API contract for single-transaction risk evaluation, and how does a second application call it?
- Choice: Expose a synchronous HTTP JSON endpoint (`POST /v0/risk/evaluate`) over HTTPS using FastAPI/Pydantic request and response models, authenticated via API key / bearer token. The idempotency key goes in an `Idempotency-Key` header. A second application (such as a payment gateway, checkout/transfer service, or bank app) sends a `POST` request with `event` (transaction fields) and optional `context` (device, IP, account age, BVN/NIN verification flags), and receives a JSON response containing `decision` (`"allow" | "step-up" | "hold"`), `score` (`0.0`–`1.0`), `reasons`, `ring_id` (string or `null`), and `scorer` metadata (`name`, `version`, `feature_schema_version`). [opinion]
- Other endpoints: One evaluate call is not enough for graph features, because the service must learn a customer's past transfers. So v0 also has `POST /v0/events` (ingest and backfill, a CSV upload fits here), `POST /v0/decisions/{id}/outcome` (analyst feedback), and `GET /v0/rings/{id}` (ring lookup for the dashboard). [opinion]
- Why: A clean JSON request/response contract with idempotency and explicit `decision` + `reasons` + `ring_id` makes integration straightforward for external apps while keeping graph/context extraction and decision enforcement decoupled from the caller's internal schema. [opinion]
- What would change my mind: If integrating apps require batch throughput or asynchronous webhook callbacks for slow graph/external lookups, I would add a batch or async job endpoint alongside `POST /v0/risk/evaluate` rather than breaking v0. [opinion]
- Date: 2026-12-03 (amended 2026-12-03)
```

### Decision D9b **[amended]**

```markdown
## D9b: Pluggable scorer scope and boundaries
- Question: Should the detector support pluggable scorers (`yes` or `no`), and how far should that pluggability go in v0?
- Choice: **Yes.** Use the Strategy pattern behind a `Scorer` port (`name`, `version`, `feature_schema_version`, `score(event, features)`). v0 holds exactly this: the interface, two built-in scorers (rules and gradient boosting), and one external HTTP scorer in week 6 only if time allows. The external scorer gets a timeout, a fallback to the default scorer, and thresholds stored per scorer and version. Core safety and decision enforcement (`hold` -> `step-up` -> `allow` priority order, threshold calibration from the validation set, input validation, and reason-code formatting) stay inside the core decision engine. [opinion]
- Out of scope for v0: any marketplace, model uploads, and loading model files from strangers. [opinion]
- Why: Pluggable scorers let a developer swap in a stronger model without rewriting the API or the ports-and-adapters core, while keeping priority rules and validation outside untrusted plugins protects safety, consistency, and model-artifact security. [opinion]
- What would change my mind: If a second built-in scorer cannot share the same feature layout, I would version the feature schema and update the contract before adding any external scorer. [opinion]
- Date: 2026-12-03 (amended 2026-12-03)
```

---

## Block 3.5: Stack, Feature Windowing & Architecture

### Option A vs. Option B Trade-Offs

| Dimension | Option A: PostgreSQL + NetworkX (Chosen for v0) | Option B: PostgreSQL + Neo4j |
| :--- | :--- | :--- |
| Operational Overhead | Single database (PostgreSQL) + in-memory NetworkX slices; low RAM/hosting burden | Separate graph database server, Cypher queries, and dual-store sync/ETL pipeline |
| Consistency & Leakage Control | Single transactional source of truth; easy to query strict `timestamp <= t` windows | Sync lag between Postgres and Neo4j can cause stale or inconsistent risk evaluations |
| Latency Strategy | Fast when paired with batch snapshots + bounded recent rolling-window subgraphs | Fast indexed traversals on large persistent graphs once sync infrastructure is built |
| Solo-Builder Fit | High — keeps focus on feature engineering, honest validation, and clean API contracts | Low for v0 — premature infrastructure complexity before proving feature lift |

### Batch Precomputation vs. Rolling Window

Rebuilding a graph across millions of historical transfers on every request is too slow.

**Hybrid Two-Tier Strategy:**

1. **Periodic batch precomputation:** Compute heavier baseline account/device aggregates and historical profiles on a schedule and store them in PostgreSQL.
2. **Bounded rolling window:** On each request, extract only recent transfers/hops (e.g., last 1h / 2h / 24h) touching the sender, receiver, and device strictly up to `event.timestamp` and build a small local NetworkX `DiGraph` slice.

**[amended]** For training, use fast grouped time windows in pandas, not one NetworkX graph per row. Training and live scoring share one feature function.

### Architecture Diagrams (ASCII & Mermaid)

```text
+-----------------------------------------------------------------------+
|                        EXTERNAL CALLERS                               |
|        (Payment Apps, Gateways, Bank Services, Analyst UI)            |
+-----------------------------------+-----------------------------------+
                                    | POST /v0/risk/evaluate
                                    v
+-----------------------------------------------------------------------+
|                       FASTAPI / HTTP ADAPTER                          |
|         (Auth, Idempotency Check, Pydantic Validation)                |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
|                    CORE DECISION ENGINE (DOMAIN)                      |
|                                                                       |
|   [1. Feature Assembler] --(bounded rolling window + cached stats)--> |
|   [2. Pluggable Scorer Port (Strategy)] -> rules / model / custom     |
|   [3. Priority Policy] -> hold -> step-up -> allow + reason codes     |
+--------+--------------------------+--------------------------+--------+
         |                          |                          |
         v                          v                          v
+-----------------+      +---------------------+      +---------------+
|  POSTGRESQL     |      | NETWORKX ADAPTER    |      | SCORER ADAPTER|
|  ADAPTER        |      | (Bounded Ego-Graph  |      | (Default /    |
|  - Tx & Context |      |  & Window Metrics)  |      |  Pluggable)   |
|  - Batch Snap-  |      +---------------------+      +---------------+
|    shots        |
|  - Audit Logs   |
+-----------------+
```

```mermaid
flowchart TD
    Client["External App (Payment Gateway / Bank Service)"] -->|POST /v0/risk/evaluate| API["FastAPI Adapter (Auth, Idempotency, Pydantic)"]
    Client -->|POST /v0/events| API
    API --> Engine["Core Decision Engine"]
    Engine --> Features["Feature Assembler (Batch Snapshots + Bounded Rolling Window)"]
    Features --> PG["PostgreSQL Adapter (Tx History, Context, Audit Logs)"]
    Features --> NX["NetworkX Adapter (Bounded Local DiGraph)"]
    Engine --> Scorer["Pluggable Scorer Port (Strategy)"]
    Scorer --> DefaultScorer["Default Ladder / Model Scorer"]
    Scorer --> CustomScorer["Second built-in / external HTTP scorer"]
    Engine --> Policy["Priority Policy (hold -> step-up -> allow + Reason Codes)"]
    Policy -->|hold| Review["Human Analyst Review Queue (NDPA s.37(3))"]
```

### Decision D13

```markdown
## D13: Stack and architecture for v0
- Question: Which graph/storage stack and feature-computation strategy should power the v0 money-mule risk API, and how do they compare to adding Neo4j?
- Choice: Choose **Option A (PostgreSQL + NetworkX)** behind a **ports-and-adapters** architecture with a **pluggable `Scorer` strategy**, using a **hybrid feature strategy** of **periodic batch precomputed baselines** plus **bounded recent rolling-window graph slices** (never scanning the full multi-million-row graph per request), rather than **Option B (adding Neo4j)** in v0. Training uses fast grouped time windows in pandas, and one feature function serves both training and live scoring. [opinion]
- Why: Option A avoids two-database synchronization overhead, extra memory/hosting costs, and early operational complexity for a solo build, while bounded rolling windows + batch snapshots keep latency fast and capture recent pass-through and burst behavior without full-dataset recomputation on every call. [opinion]
- What would change my mind: If real-world query patterns or multi-hop traversal requirements outgrow bounded in-memory NetworkX slices and batch Postgres snapshots—or if a live shared graph database becomes operationally necessary—I would implement a Neo4j graph-store adapter behind the existing port and benchmark it against Option A. [opinion]
- Date: 2026-12-03
```

---

## Block 3.6: Privacy, Ethics & System Limits

### Legal Anchor: Nigeria Data Protection Act (NDPA) 2023 **[amended]**

Source: Official Gazette No. 119, 1 July 2023, Act No. 37. I must re-read these lines in the gazette text before I tag them [verified].

- **s.37(1):** The data subject has the right not to be subject to a decision based solely on automated processing (including profiling) that produces legal or similar significant effects, such as holding funds.
- **s.37(2):** The right does not apply where the decision is (a) necessary for a contract, (b) authorised by a written law with suitable safeguards, or (c) authorised by the consent of the data subject.
- **s.37(3):** The controller shall implement suitable measures, including the rights to (a) obtain human intervention, (b) express a point of view, and (c) contest the decision.
- **s.27(1)(g):** Before collecting data, the controller tells the person about automated decision-making, its significance and envisaged consequences, and the right to object and challenge.
- **s.34(1)(a)(viii):** The access right includes information on automated decision-making and its consequences.
- **s.65:** "Automated decision-making" means a decision based solely on automated processing, without any human involvement.
- **GAID 2025 (NDPC):** Art 18(1)(f) asks for consent before a solely automated decision with significant effect. Art 28(3) makes a DPIA mandatory for scoring and automated decisions. Art 43 covers AI. Art 3(2) says the Act prevails over the GAID. [unverified legal reading: ask a lawyer]

### Decision D14 **[amended]**

```markdown
## D14: Privacy, ethics, and system limits (NDPA 2023 alignment)
- Question: What are the ethical boundaries, privacy safeguards, and operational limits of our money-mule risk API, especially regarding automated `hold` decisions under the Nigeria Data Protection Act (NDPA) 2023?
- Choice: Treat every automated `hold` decision as an **interim preventive hold routed to mandatory human analyst review**—never a final, unappealable automated lockout—paired with human-readable reason codes (`reasons`) so integrating apps can support human intervention, customer explanation, and contestation (aligned with NDPA 2023 s.37(3) safeguards). Enforce data minimization (hash/tokenize sensitive identifiers, avoid storing unnecessary PII), exclude sensitive demographic attributes from model features, and document explicit system limits (risk scores indicate statistical/structural risk, not legal proof of crime). [opinion]
- Citations: s.37(1)-(3), s.65, s.27(1)(g), s.34(1)(a)(viii) are as listed above. [unverified until I re-read the gazette text]
- Limits of this design: The first `hold` is solely automated under s.65. Human review gives the s.37(3) safeguards after it. GAID Art 18(1)(f) asks for consent before such decisions, and this sits uneasily with s.37(2)(a)-(b). I do not know how this resolves. [unverified legal reading: ask a lawyer]
- Roles: A bank or payment app that calls my API is likely the controller. My service is likely a processor and would need a data processing agreement (GAID Art 34). A real deployment would also need a DPIA (GAID Art 28(3)). Both are out of scope for v0.
- Data: IBM data and my generator output are synthetic, so no real personal data is processed in this project.
- Option to decide: Keep `step-up` as the only fully automated action, and make `hold` a recommendation that a human confirms. [undecided]
- Why: Interim holds with mandatory human review, explainable reason codes, and strict feature/data boundaries protect legitimate users from false-positive lockouts while preserving fast fraud prevention. [opinion]
- What would change my mind: If integrating institutional partners or legal/compliance counsel require additional audit trails, retention windows, or formal contest-workflow webhooks in the API contract, I would add dedicated human-review disposition and appeal endpoints to v1. [opinion]
- Date: 2026-12-03 (amended 2026-12-03)
```

README line: **Not legal advice. Not compliance certified.**