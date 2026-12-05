# Final conclusion memo: money-mule-detector

## 1. The problem
Money mules move stolen money through many accounts, fast. Most tools check one transfer at a time, so they miss the network.

## 2. Why now
Nigerian institutions lost ₦52.26 billion to fraud in 2024 and ₦25.85 billion in 2025 (Vanguard, Jan 2026). The CBN wants fraud response in under 30 minutes (Vanguard). It now requires liveness checks, BVN/NIN checks and device binding (TechCabal, Mar 2026).

AI can fool people. In the 2026 $129M case, criminals used AI voices and fake lawyers, and the money still moved through accounts and into crypto (US DOJ, CBS News). Meanwhile, users report higher willingness to accept extra verification steps when fraud risk rises (Fourthline 2026).

## 3. What exists and my gap
Mule-Hunt (MIT) has honest benchmarks, tests, an API and a dashboard. Sentinel has no tests or time split. mm-backend has no metrics and only a placeholder test. None of the three has Nigerian identity and device signals, or an allow / step-up / hold contract that other apps can call. That is my gap.

## 4. My approach
Rules first, then graph features, then gradient boosting. Experiment A uses IBM data only, split by time. Experiment B uses my own generator, with Nigerian signals, honest cases and noise. A FastAPI and Postgres service exposes the endpoints, and the scoring model is swappable behind one interface.

## 5. How I will measure success
PR-AUC, precision, and recall at 0.1% and 0.5% alert rates, on a time split. I must beat my own rules baseline. Targets are locked in TARGETS.md before I touch the test set. My two-column floor is PR-AUC 0.0229 (about 20 times random, but weak).

## 6. Risks and limits
Synthetic data can flatter my results. Honest users can look like mules (payroll, markets, ajo). A hold can hurt a real person, so holds go to human review. The API advises and the calling app enforces. This is not legal advice. I make no real-world accuracy claim.

## 7. Scope
In: rules and gradient boosting scorers, features, generator, API, ring dashboard (members table first), one PayMesh integration plus curl/Postman demo. Out: deepfake detection, GNNs, Neo4j, real customer data, model uploads, external HTTP scorer in v0.

## 8. Go or no-go
GO. Plan: 7 weeks at 10–15 hours a week (Option B in D15, with a Week 2 checkpoint). Week 1 starts with the scorer interface, the rules baseline and TARGETS.md.
