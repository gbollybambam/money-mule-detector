# Later (parking lot)

Ideas, nitpicks, and nice-to-haves go here. Nothing here is work or in scope until you promote it into a task (`T?`).

- Marketplace scorer guardrails for later tasks:
  - Prevent external scorers from mutating the input DataFrame (e.g., passing a copy at the boundary so models can modify their working copy freely without altering the caller's original DataFrame).
  - Enforce determinism across external scorers.
  - Keep `context` payloads bounded and serializable.
  - Define error and timeout boundaries around external `score()` calls.