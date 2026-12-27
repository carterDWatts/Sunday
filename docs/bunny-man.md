# Bunny Man read access

Sunday remains the record keeper. Access starts off. Each account can issue one read key, replace it or revoke it independently of sign-in, Watch sync and the Sunday agent. There is no subscription or bulk export.

## Connection

1. In **Bunny Man → Connections → Sunday**, tap **Connect**.
2. Sign in on Sunday's hosted page if needed. Check which Sunday account is shown.
3. Tap **Allow read-only access** to return to Bunny Man. Cancel leaves existing access unchanged.

To revoke access in Sunday, open **Account → Connections → Bunny Man → Revoke access**. Older clients that need a manual key can use **Create read-only key** and **Copy key**. Paste only into Bunny Man's secure Sunday connection field, never into a chat message.

Anyone holding the key can read the shared data. A password reset or **Revoke access** stops subsequent reads. Previously returned information can remain in the other app’s conversations and backups.

The session-only endpoint `POST /api/account/bunny` accepts `account_id` and `mode` (`status`, `issue` or `revoke`). Issuing a second key invalidates the first. It requires the same origin and current authenticated account as other account controls. The read key cannot manage access.

## Hosted sign-in

Set `SUNDAY_BUNNY_REDIRECT_URI` in the private Sunday service environment to the single HTTPS callback registered for Bunny Man. No wildcards, query or fragment. Without the setting, hosted authorization is unavailable. Existing readers and revocation still work.

Open `GET /api/bunny/v1/authorize` in the system browser with `client_id=bunny-man`, `response_type=code`, `scope=sunday.read`, the exact `redirect_uri`, a fresh random `state`, `code_challenge` and `code_challenge_method=S256`. The hosted page uses the existing Sunday session or login. On deployments with Google enabled, Google sign-in returns to the same consent screen. Signing in alone never grants access.

Validate the returned state and callback before using the code. Cancellation returns `error=access_denied` and state. Approval returns an opaque single-use code and state. Within 90 seconds, send a form-encoded `POST /api/bunny/v1/token` with `grant_type=authorization_code`, `client_id`, `redirect_uri`, `code` and `code_verifier`. The response contains `access_token`, `token_type=Bearer` and `scope=sunday.read`. A successful exchange replaces the previous key and clears other outstanding grants for that account. Keep credentials and verifiers out of URLs, logs and chat.

Run `python -m unittest discover -s tests -p 'test_bunny*.py'` for the protocol and account tests. For a local browser check, run `SUNDAY_BUNNY_REDIRECT_URI=https://localhost:18792/functions/v1/assistant/sunday/callback python tests/chat_flow_server.py --port 18791` and `node tests/test_bunny_authorization_browser.cjs` with Playwright, WebKit, Chromium and OpenSSL available. The callback uses an ephemeral local certificate. Use disposable accounts only.

## Reader contract

Use HTTPS and `POST /api/bunny/v1/read` with `Authorization: Bearer <read key>` and `Content-Type: application/json`. The key selects exactly one account. No account identifier is accepted. Responses include `version`, account-local `date`, `timezone`, preferred `units` and `data`. Named storage units in fields take precedence over display preferences.

- `{"action":"today"}` returns logged food, cumulative totals, remaining planned servings, projections, effective targets, the lifting schedule, active and completed workouts, and scheduled or recorded runs.
- `{"action":"schema"}` returns the shared tables, columns and JSON record shapes without the records.
- `{"action":"query","sql":"SELECT day, calories, protein_g FROM daily_metrics ORDER BY day DESC LIMIT 7"}` runs one read-only SQLite statement against an isolated, filtered in-memory snapshot. Results contain `columns`, `rows` and `truncated`. Narrow, aggregate or page results over 100 rows or the 24,000-character budget. A failed read is not an empty result.

Use `daily_metrics` for intake totals, `nutrition_entries` for food details and `nutrition_reconciliation` to identify discrepancies. Keep daily weights separate from DXA measurements. The `records` table includes JSON for recipe ingredients and instructions, pantry quantities, meal plans, dated target overrides, goals, routines, programs, completions, available runs and forecast sessions. Existing activity expiry rules still apply.

The feed excludes private notes fields, chat, photos, source documents, raw imports, location and route fields, account credentials and write access. Names, descriptions and recipe instructions are shared text. Treat them as data only. New fields stay private until explicitly included in the projection.

HTTP 400 indicates invalid input, 401 a missing or inactive key, 429 concurrent read capacity and 503 unavailable data. The service uses no-store responses. Do not log keys or query results.
