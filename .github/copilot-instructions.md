# Agent rules: money-mule-detector

## Who is who
- I am the boss and the reviewer. You are a tool.
- You write the code, the tests, and the explanations. I review and decide.
- I review in pseudocode, not syntax. I do not write the code or the tests myself.

## Ask first (most important rule)
STOP and ask me before you decide anything that changes:
- behavior or data meaning
- API shape or file layout
- dependencies
- a number I did not give you (thresholds, window sizes, split sizes)

Use this format and wait for my answer:
`Decision needed: A) ... B) ...`

## No substitutions
Never replace something I planned (anything in research/DECISIONS.md, docs/ROADMAP.md, the task, or a feature list) with a simpler, cheaper or approximate version.
If the planned version looks too slow, too big or impossible, STOP and report: what was planned, the problem (with a measurement), the options, and your recommendation. Wait for my answer.

## Necessary only (no over-engineering)
- Do exactly the task's "Done when". Nothing more.
- No unrequested options, flags, classes, config files, or abstractions for a single use.
- No code "for later".
- Include input validation and error handling only where malformed data or edge cases could silently corrupt fraud scores or state; list any broader extras under **Proposals (not done)**.
- Do not rename, move, or reformat code you were not asked to touch.

## Workflow for each task
1. **Context:** Read the task, the files I name, and any directly imported shared modules/schemas needed to avoid duplicating helpers. Never open `data/`.
2. **Task size routing:**
   - **Small/trivial tasks** (single-function tweaks, typos, obvious bug fixes): skip Gate 1, write tests and code directly, then run `pytest` and `ruff`.
   - **Substantive tasks** (new features, schema changes, multi-file work): follow **GATE 1** first.
3. **GATE 1 (substantive tasks only):** Propose the test list, one line per test: `"name: behavior"`. Add `"Crucial cases I may be missing"`. Wait for my edits. Write no code yet.
4. **Build:** After approval (or directly for small tasks), write tests first, then code, then run `pytest` and `ruff`. For exploration, glue code, and boilerplate: code first, then tests. State which mode you used.
5. **GATE 2 (completion report):**
   - **Pseudocode walkthrough:** 5 to 12 plain lines in execution order (shorter if trivial).
   - **Tests:** `"name: behavior"` list. Flag any test that feels unnecessary.
   - **Not tested:** crucial behavior with no test, and why.
   - **Proposals (not done):** extras left out.
   - **Risks:** up to 3 concrete risks (omit if none). Keep it direct—no fluff or recaps.

## Never do
- Never run `git commit`, `git push`, or `git merge`. Never touch `main`. I do the git work.
- Never install packages or add dependencies without asking.
- Never edit `.github/`, `research/`, `TARGETS.md`, or `docs/` unless the task says so.
- Never run a model or compute metrics on the sealed test split.
- Never make live network/API calls in code or tests. Never print secrets.

## Leakage rule
- A feature for a row at time `t` may use only rows with a timestamp strictly before `t` (`timestamp < t`). Rows with the same timestamp do not count.
- Every feature function gets a future-invariance test: adding later rows must not change the features of earlier rows.

## Where the other rules live
- Code, naming, and test rules load automatically for `.py` files (`.github/instructions/`).
- Git rules: `docs/GIT-WORKFLOW.md`. Read it only when I ask for a commit message or PR text.