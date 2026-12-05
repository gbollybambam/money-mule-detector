# How I review (two gates, about 15 minutes per task)

Goal: Understand and defend every part of a change without reading every line of code.

## Gate 1: the test list (before code, about 2 minutes)
The agent proposes tests as `"name: behavior"`. Check:
- Does each test cover a real behavior that matters? Cross out the rest.
- Is a crucial case missing? Add it (check: empty input, timestamp/value tie, single row, boundary value, zero positive labels).
- Does a test check the library instead of our code? Remove it.

## Gate 2: the walkthrough (after tests and code pass)
Read the pseudocode walkthrough first, then check the code against it:
- **T1 tasks:** Check every walkthrough step against the code and be able to redraw the flow on paper.
- **T2 tasks:** Check the walkthrough, inputs/outputs, and tests; skim the internal implementation.
- **T3 tasks:** Run the code/workflow yourself and verify it works end to end.

Then check the tests:
- Does each assertion test something that can actually fail?
- Is there a test for every observable requirement in "Done when"?
- Are the "Not tested" gaps acceptable?

## Is it over-engineered? (4 questions)
1. Does "Done when" need this? If not, remove it.
2. Is there an abstraction, flag, or config with only one use? If yes, remove it.
3. Would the code be shorter with the same behavior? If yes, remove it.
4. Is it an unrequested extra the agent should have proposed instead? Remove it and put it in `docs/LATER.md`.

## Is it under-engineered? (3 questions)
1. Can it silently produce a wrong result (future leakage, bad time split, wrong units/scale)? Add a test.
2. Are bad inputs rejected with a clear error where "Done when" requires it?
3. Can it run from a clean checkout using the documented commands?

## Stop rules (prevent endless review loops)
- Cap review at 2 rounds per task; after round 2, merge or cut/shrink the task.
- Only these are blocking findings:
  (a) a wrong result for a concrete input,
  (b) a feature using future data (`timestamp >= t` or later rows),
  (c) a secret or security problem,
  (d) a miss against "Done when".
- Put everything else in `docs/LATER.md` and do not let it block the merge.
- If a function cannot be explained in 30 seconds, run Prompt 4 (`Explain`) from `docs/PROMPTS.md`; if it is still unclear, the task was too big.

## After the merge
- Write 2–3 lines in your own words on the PR, then share the task report if needed.