# Sunday product backlog

Updated November 29, 2026. Keep the current Sunday design and four primary tabs.

## Chat delivery — implemented in 0.4.0 (9)

- Stop queued or running replies; fence cancelled work from record saves.
- Edit/resend messages with correction context and preserved drafts/attachments.
- Ordered account-scoped queue, duplicate protection and server restart recovery.
- Reply processing independent of the iPhone app; refresh persisted results on return.
- Optional APNs reply alerts with account-bound registration and conversation links.

## Offline saving still outstanding

- Add durable offline saving for food logs, body measurements and other edits. Workouts and chat drafts/outgoing retries are covered; general offline writes are not.

## Development follow-up

- Make older browser regression scripts portable; remove dependencies on local `/tmp` fixtures.
- Update the set-deletion regression for the workout completion summary's Done step.
- Add visual regression comparisons alongside the existing behavior checks.

## Implemented — 0.3.0 (7), web shell v173

1. Offline workouts: cached account/workout library, start/resume/edit/finish/discard without reception, durable account-scoped queue, safe reconnect and duplicate protection.
2. Set tools: warm-up and drop sets, supersets, optional effort rating. Use existing small controls; no extra default columns.
3. Lock-screen workout controls: current/next exercise, rest countdown and progress, ±10 seconds, complete set. Preserve the existing web interface.
4. Simple program volume: planned working sets per main muscle group for the whole program cycle, plus completed volume in the active period. Respect custom reset lengths. Exclude warm-ups; no elaborate scores.

## To do — user selected for later

- **High priority: broader nutrition.** Fiber first; optional carbs, fats, sodium, water and other nutrients. Keep Today simple and details expandable. Preserve known versus unknown label values.
- Apple Health: weight, sleep, steps and workout exchange with permission and duplicate prevention.
- Barcode scanning and remembered packaged products, including label-photo fallback.
- Weekly chat review and optional suggested target adjustments. Distinguish incomplete logs from low intake; user accepts or dismisses changes.
- Private progress photos and tape measurements alongside existing body stats.

## Not selected

- Smoothed weight trend (proposal 3): not authorized in this selection.
