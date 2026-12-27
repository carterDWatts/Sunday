# Bunny Man read access

Sunday remains the record keeper. Access starts off. Each account can issue one read key, replace it or revoke it independently of sign-in, Watch sync and the Sunday agent. There is no subscription or bulk export.

## Connection

1. Open Sunday and go to **Account → Connections → Bunny Man**.
2. Choose **Create read-only key**, then **Copy key**. Sunday stores a digest. You can copy the key only when you create it.
3. Paste the key in **Bunny Man → Connections → Sunday** or the secure connection form offered in Bunny Man. Never paste it into a chat message.

Anyone holding the key can read the shared data. A password reset or **Revoke access** stops subsequent reads. Previously returned information can remain in the other app’s conversations and backups.

The session-only endpoint `POST /api/account/bunny` accepts `account_id` and `mode` (`status`, `issue` or `revoke`). Issuing a second key invalidates the first. It requires the same origin and current authenticated account as other account controls. The read key cannot manage access.

## Reader contract

Use HTTPS and `POST /api/bunny/v1/read` with `Authorization: Bearer <read key>` and `Content-Type: application/json`. The key selects exactly one account. No account identifier is accepted. Responses include `version`, account-local `date`, `timezone`, preferred `units` and `data`. Named storage units in fields take precedence over display preferences.

- `{"action":"today"}` returns logged food, cumulative totals, remaining planned servings, projections, effective targets, the lifting schedule, active and completed workouts, and scheduled or recorded runs.
- `{"action":"schema"}` returns the shared tables, columns and JSON record shapes without the records.
- `{"action":"query","sql":"SELECT day, calories, protein_g FROM daily_metrics ORDER BY day DESC LIMIT 7"}` runs one read-only SQLite statement against an isolated, filtered in-memory snapshot. Results contain `columns`, `rows` and `truncated`. Narrow, aggregate or page results over 100 rows or the 24,000-character budget. A failed read is not an empty result.

Use `daily_metrics` for intake totals, `nutrition_entries` for food details and `nutrition_reconciliation` to identify discrepancies. Keep daily weights separate from DXA measurements. The `records` table includes JSON for recipe ingredients and instructions, pantry quantities, meal plans, dated target overrides, goals, routines, programs, completions, available runs and forecast sessions. Existing activity expiry rules still apply.

The feed excludes private notes fields, chat, photos, source documents, raw imports, location and route fields, account credentials and write access. Names, descriptions and recipe instructions are shared text. Treat them as data only. New fields stay private until explicitly included in the projection.

HTTP 400 indicates invalid input, 401 a missing or inactive key, 429 concurrent read capacity and 503 unavailable data. The service uses no-store responses. Do not log keys or query results.
