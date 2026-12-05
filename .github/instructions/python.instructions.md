---
applyTo: "**/*.py"
---

# Python conventions

Standard: PEP 8, enforced by `ruff`. Stripe publishes its API conventions, not its internal code standards, so internal code follows normal industry norms. Stripe-style rules apply to the API surface only (see `api.instructions.md`).

## Naming
- Modules and functions: `snake_case`. Classes: `PascalCase`. Constants: `UPPER_SNAKE_CASE`. Private helpers: `_leading_underscore`.
- Names say what the thing is. No single-letter variables, except `i` and `j` in tiny loops, and `t` for time in feature math.
- Allowed abbreviations: `df`, `id`, `tx`.
- Booleans start with `is_`, `has_`, or `should_`. Counts end in `_count`. Rates end in `_rate`.
- Put time windows at the end of the name: `out_count_24h`.
- Name DataFrames with a plain noun describing their contents: `transactions`, `train`, `val` (never `df2`, `tmp`, or `data`).
- DataFrame columns use `snake_case`, with one consistent meaning per name.
- Function names are verb phrases: `load_transactions`, `split_by_time`, `recall_at_alert_rate`.

## Structure
- One idea per function, under about 40 lines. Prefer pure functions (same input gives same output, no hidden state or side effects).
- No global mutable state (module-level lists, dicts, or counters that change at runtime; immutable constants and compiled regexes are fine).
- No magic numbers: define them as named `UPPER_SNAKE_CASE` constants at the top of the module.
- Type hints on every public function. A one-line docstring on every public function; add more only when behavior is not obvious.
- Raise specific exceptions (`ValueError` for bad input) with a message stating what was wrong and what was expected. Never use a bare `except:`.
- Use `logging`, not `print`, in library code (`src/`). Standalone scripts may use `print` for output.
- No wildcard imports (`from x import *`). Let `ruff` sort imports.
- Use vectorized pandas operations on large datasets; avoid row-by-row Python loops over large DataFrames.
- Keep it boring: no metaclasses, no custom metaprogramming decorators (standard framework/test decorators like `@pytest.fixture` are fine), no dynamic imports, and no clever one-liners.