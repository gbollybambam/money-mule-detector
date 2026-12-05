# Git workflow

Model: trunk-based. `main` always works. All work goes through short-lived branches and pull requests.

## Branches
- One branch per task. Name: `<type>/<short-description>`, lowercase with hyphens (example: `feat/time-split`).
- Allowed types: `feat`, `fix`, `test`, `docs`, `chore`, `refactor`.
- Keep branches short-lived (days, not weeks) and start each branch from the latest `main`.

## Commits (Conventional Commits)
Format: `<type>(<scope>): <subject>`
- **Subject:** imperative, lowercase, no period, 72 characters or fewer (example: `add time split`, not `added time split`).
- **Scope:** optional; use the module name when helpful (examples: `split`, `metrics`, `ci`, `api`).
- **Body (optional):** explain *why*, not *what*, wrapped at 72 characters.
- **Footer:** include `Closes #<number>` when completing an issue.
- **Types:** `feat` (new behavior), `fix` (bug fix), `test` (tests only), `docs` (documentation), `chore` (tooling or config), `refactor` (internal cleanup with no behavior change).
- **Breaking change:** add `!` after the type or scope (example: `feat(api)!: rename step-up to step_up`).
- Small intermediate commits on a branch are fine; keep tests passing.

## Pull requests
- Open one PR per task once the branch is ready for review.
- Use Conventional Commits format for the PR title and fill out the review/PR template.
- Ensure CI (and local `ruff` + `pytest` checks) are green before merging. Never force-push to or commit directly to `main`.
- Squash-merge into `main` using the PR title so `main` has one clean commit per task, then delete the merged branch.

## Who does what
- You run all `git` commands; the agent never runs `git commit`, `git push`, or `git merge`, and never touches `main`.
- The agent can draft a commit message or PR description when you ask.

## Releases
- Tag major milestones using semantic versions (`v0.1.0` for Week 1 baseline, `v0.2.0` for first model, and so on).
- Maintain `CHANGELOG.md` from Week 7 using the Keep a Changelog format.

## Secrets and data
- Never commit `data/`, `.env`, secrets/keys, or any IBM dataset rows. Keep secrets in environment variables.