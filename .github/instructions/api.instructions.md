---
applyTo: "src/**/api/**,tests/**/test_api*.py"
---

# API rules (Stripe-style conventions)

Follow the conventions of Stripe's public API docs. Do not build Stripe's full feature set. Build only what the task asks for.

- **Naming:** Use `snake_case` for JSON field names. Use underscore enum values: `allow`, `step_up`, `hold`.
- **Resource envelope:** Every resource object includes `id` (prefixed: `dec_`, `evt_`, `ring_`), `object` (the resource name), and `created` (integer Unix seconds).
- **Money:** Represent amounts as an integer in minor units (kobo) plus a lowercase ISO 4217 `currency` string. Never use floats for money.
- **Error shape:** Return errors matching `{"error": {"type": "...", "code": "...", "message": "...", "param": "...", "doc_url": "..."}}` with the matching HTTP status. Allowed `type` values: `invalid_request_error`, `idempotency_error`, `api_error`. `code` is machine-readable, `message` is human-readable, `param` names the invalid field (or is `null` if none), and `doc_url` is a docs link or `null`.
- **Status codes:** Use `400` (bad input), `401` (bad key), `404` (not found), `409` (conflict), `429` (too many requests), and `5xx` (server error).
- **Idempotency:** `POST` endpoints support an optional `Idempotency-Key` header (up to 255 characters). Do not store a result when request validation fails. Once past validation, save the status and body (including error responses) for 24 hours. Replaying the same key with the same payload returns the saved response with header `Idempotent-Replayed: true`. Reusing the same key with different parameters returns `409` (`idempotency_error`). If an identical key is already in flight, return `409` (`idempotency_error`).
- **Versioning:** Accept a `Mule-Version: YYYY-MM-DD` request header. Never change a response shape within an existing version. If omitted, use the default version; if invalid or unsupported, return `400` (`invalid_request_error`).
- **Tracing:** Include a `Request-Id` header on every response and include that same `request_id` on every log line for the request.
- **Auth:** Authenticate with `Authorization: Bearer <key>`. Read keys from environment variables and never log keys or secrets.
- **External scorer:** Enforce a timeout on external scorer calls and fall back to the default scorer on timeout or error; record the fallback in logs/metadata rather than failing the request outright.