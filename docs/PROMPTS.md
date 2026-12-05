# Prompts (copy, fill in the {braces}, paste)

## 1. Start a task (Gate 1)
Read the agent rules and {week_doc} (default: docs/WEEK1.md), task {T#} only. Read only these files: {files} (plus directly imported shared schemas/helpers only if needed to avoid duplicates). Never open data/.
Follow Gate 1: propose the test list and the crucial cases I might be missing. Write no code yet. Ask me about every decision using `Decision needed: A) ... B) ...`.

## 2. Approve and build
Tests approved with these edits: {edits}. My answers to your decisions: {answers}.
Follow the build mode for this task (tests then code for standard logic; code then tests for exploration/glue/boilerplate, stating which mode you used), run `pytest` and `ruff`, and reply in the Gate 2 format.

## 3. Review round (anti-nitpick)
Review only this diff against "Done when" for task {T#}. Report at most 3 findings, and only these kinds:
(a) a wrong result for a concrete input (give the input and the expected output),
(b) a feature that uses future data (`timestamp >= t` or later rows),
(c) a secret or security problem,
(d) a miss against "Done when".
Each finding needs a concrete example or failing test. No style comments. No "consider". If none: `no blocking findings`.

## 4. Explain (when I am lost)
Explain `{function}` in 6 plain lines, then as pseudocode. Do not change any code.

## 5. Over-engineering check
List anything in this diff that "Done when" does not need (and was not approved). Do not remove or edit anything—only list it.

## 6. Commit and PR text (the agent suggests, I run git)
Read `docs/GIT-WORKFLOW.md` and suggest a Conventional Commit message and a PR description for this diff. Do not run git commands.

## 7. Session reset
Write a 5-line summary for a fresh session: what is done, what is next, and open problems.