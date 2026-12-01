# Teardown

## Repo 1: Sentinel (dev-avneeshk/sentinel)
- Link / License / Last commit: https://github.com/dev-avneeshk/sentinel | No LICENSE file found in repo | Last commit around Aug 31 (3 months ago)
- Data: Self-generated synthetic bank data (customers, accounts, devices, transactions) with planted is_fraud labels; not a public real-world or IBM AML dataset
- Metrics (honest?): Prints ROC-AUC against planted is_fraud labels as a sanity check; README notes it is a learning/portfolio project, though ROC-AUC alone can look optimistic on imbalanced fraud data and self-planted labels have limits
- Split type: No train/test split in 03_score.py (IsolationForest fits on the full features table; 02_features.py also computes customer mean/std across the loaded dataset)
- Tests: No test suite or test files found in the repo
- API / dashboard: No API; batch Python scripts + PostgreSQL + Neo4j -> views/CSVs -> Power BI dashboards
- Missing: Real-time risk API with allow/step-up/hold decisions, explicit graph-pattern features (fan-in, fan-out, cycle, scatter-gather), automated tests, LICENSE file, and external/public dataset validation
- What I would do differently: Build a clean risk API returning allow/step-up/hold decisions and reason codes, combine graph/velocity/device/ID signals, validate with time-aware checks on public data plus synthetic enrichment, and include tests and a LICENSE file early

## Repo 2: mm-backend (RIFT)
- Link / License / Last commit: https://github.com/Sagar-S-R/mm-backend | No LICENSE file found in repo | Last commit 9 months ago (commit 728273e; Feb 2026 submission)
- Data: CSV upload (transaction_id, sender_id, receiver_id, amount, timestamp) plus optional 500-row sample generator (generate_sample.py); README notes testing up to 10,000 transactions
- Metrics (honest?): No fraud detection metrics (precision, recall, F1, PR-AUC) reported despite "production-grade" framing; only an example output with sample counts and 2.30s processing time
- Split type: No train/test split (zero ML; uses deterministic DFS cycle detection [3-5 hops], 72h sliding-window smurfing [>=10 counterparties], shell chains [<=3 txns], weighted score, and merchant dampening)
- Tests: Only a placeholder Vitest example test (expect(true).toBe(true)) and test setup/matchMedia mock; GitHub Actions workflow only deploys to Azure Web App without running tests—red flag for a claimed "production-grade" engine
- API / dashboard: Yes—FastAPI backend (/health, /analyze, /graph-data, /explain-fraud-rings with Groq) and React + TypeScript + Cytoscape.js dashboard with JSON export
- Missing: Real automated tests, persistent storage across sessions, shared device/BVN-style identity signals, explicit allow/step-up/hold decision logic, and honest precision/recall evaluation on public/realistic data
- What I would do differently: Combine transaction graph patterns with device and identity linkage signals, return explicit allow/step-up/hold decisions with clear reason codes, write real tests for detection/scoring/API logic, and measure precision/recall rather than claiming production-grade without metrics

## Repo 3: Mule-Hunt
- Link / License / Last commit: https://github.com/sohamvjadhav/Mule-Hunt | MIT License (LICENSE file in repo; gen-fraud-graph noted as Apache-2.0) | Last commit 3 months ago (afd3284)
- Data: Synthetic UPI-style transaction graphs from gen-fraud-graph or built-in --toy generator (accounts as nodes, transfers as directed edges, planted fraud rings); synthetic only
- Metrics (honest?): Very transparent—reports AUC, Average Precision, mean ring recall, edge AUC, Brier calibration, and PSI, and explicitly highlights negative results (e.g., AP dropping to 0.009 at 50k accounts, 3 layers hurting medium/high hardness, --cycle-counts not helping, and ₹9,999 amount making edge AUC ~1.0)
- Split type: Ring-aware train/val/test split by default (holds out full rings to test unseen rings; --split random available for comparison; cumulative snapshots used in temporal runs)
- Tests: Yes—tests/ folder present and README instructs running pytest with dev dependencies
- API / dashboard: Yes—FastAPI backend (upifraud serve) with bundled investigation dashboard, plus CLI (query, case, benchmark, temporal, attack) and MCP server (upifraud mcp)
- Missing: No Nigerian/CBN regulatory context (BVN/NIN linkage, device binding/24h cap signals), no inline allow/step-up/hold transfer-gating API contract, and heavier GNN/PyG scope than needed for a lean solo service
- What I would do differently: Keep the honest benchmark habits, held-out ring evaluation, and explainable outputs, but focus on lean graph + velocity + shared device/ID signals returning allow/step-up/hold decisions with reason codes

## Top gaps across all three
1. Missing shared device/identity signals and local Nigerian/CBN fraud context: All three rely on synthetic/sample data and focus on transaction or graph structure without modeling shared devices, BVN/NIN-style identity linkage, or local fraud rules/patterns.
2. No inline transfer-gating decisions (allow / step-up / hold): None of the three centers on a lightweight risk API that returns actionable allow, step-up, or hold decisions with clear reason codes for an integrating app.
3. Uneven verification, testing, and benchmark rigor: Sentinel lacks a license file, tests, and a train/test split; mm-backend claims "production-grade" with no metrics, no license file, and only a dummy test/deploy workflow; Mule-Hunt has strong tests and honest reporting of negative results, but relies on synthetic generator mechanics that can inflate certain metrics and slow down at larger scales.