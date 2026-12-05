---
applyTo: "tests/**"
---

# Test conventions

## Approach: hybrid TDD
- **Test first** for deterministic logic with clear rules (splits, features, metrics, decisions, idempotency): propose the test list first, wait for approval/edits, write failing tests, then write the code.
- **Code first** for exploration, glue code, and boilerplate: write the code first, then add tests only where a bug would be costly.

## Rules
- **Naming:** Use `test_<unit>_<behavior>_<condition>` (example: `test_time_split_has_no_overlap_when_timestamps_tie`).
- **Structure:** Follow Arrange, Act, Assert. Test one behavior per test function.
- **Test data:** Use tiny hand-crafted fixtures or inline data (10 rows or fewer). Never copy rows from `data/` or the IBM dataset.
- **Determinism & speed:** No network calls, no `sleep`, and no unseeded randomness (always pass a fixed seed if using random data). The full test suite must run in seconds.
- **Real logic over mocks:** Do not mock internal pure functions. Do not write tests for pandas, NumPy, or scikit-learn behavior.
- **Behavior over internals:** Assert on outputs, return values, and raised errors rather than internal implementation details.
- **Meaningful assertions:** Every test must be capable of failing when behavior breaks; remove tests that cannot fail.
- **Edge cases:** Check empty inputs, timestamp/value ties, single-row inputs, constant/all-same values, zero positive labels, and exact boundary values.
- **Gaps:** Always call out important untested behavior or edge cases.