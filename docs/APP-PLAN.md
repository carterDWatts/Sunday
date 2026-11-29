# App direction

The database is independent of Google Sheets. The three original workbooks remain preserved and unchanged. All 16 tabs have been captured; domain records have been imported with independent IDs and source provenance. No synchronization back to the Sheets is permitted.

Build one responsive web app for desktop and phone, with an optional installable web-app shell. the user's normal agent and the UI use the same backend. The ordering worker remains separate and checkout remains reviewed.

## First screens

1. Today: selected meals, whole-meal logging, leftovers, home/delivery window and reported nutrition totals.
2. Groceries: pantry counts, unknowns, shopping shortages, cart review, receipt and waste.
3. Week: Sunday-start calendar with open slots and backups.
4. Nutrition: meal history, daily metrics, sources and corrections.
5. Training: imported workouts and sets, then workout entry.
6. Body composition: imported DXA scans, then reimplemented and tested prediction logic.

## Implemented data foundation

SQLite on the deployment server stores typed recipes/components/steps, daily metrics, nutrition entries, workout sessions/sets, body scans, prediction settings/snapshots, historical grocery records, operational inventory/events/orders and immutable source snapshots.

New meal nutrition, daily totals and stock commit together. Historical Daily totals retain their original values; imported meals are detail already included in those totals. Blank fields stay unknown. Future prefilled dates have no invented measurements or intake.

All original formula text and cached results are archived. Live prediction recalculation is not yet implemented. It must be reimplemented against database records and compared with the preserved source logic; do not execute spreadsheet formulas as application code or present cached values as current predictions.

## Rollout

- Today: guided grocery run using the deployed backend and a live retailer cart after confirming when the user is home.
- Tomorrow: actual receipts, meals, leftovers and a full plan in the independent database.
- Stretch: responsive interface with authentication, phone/desktop validation, and supported agent connectivity.

No frontend is implemented yet. Off-network access requires authenticated HTTPS. A cloud Dot needs its own supported service connection; SSH-only deployment is not cloud integration.
