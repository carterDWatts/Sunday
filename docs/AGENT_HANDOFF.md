# Sunday development handoff

Updated for source version 0.9.46 (72), web shell v262.
Read `AGENTS.md` and `docs/DESIGN.md` before making changes. This describes the
source; deployment and Apple processing must be verified separately from the
private release receipts under `runtime/`.

## Product and architecture

Start optional read-only sharing from Bunny Man → Connections → Sunday. Sunday hosts sign-in and approval separately from the app shell. Sunday's Account → Connections → Bunny Man retains revocation. See [Bunny Man setup](bunny-man.md) for the PKCE flow, data boundaries and revocation. Test with disposable accounts only.

Chat discovers account tables, columns, and JSON record kinds at runtime. Named actions handle common workflows. For other operations the agent can query with `account_query` and propose arbitrary SQLite DML with `account_sql`. Model SQL runs only on a disposable account copy in `account_workspace.py`. Keep authentication, service state, journals and other accounts outside this boundary. Source archives are immutable. Use `tests/evaluate_account_data.py` for the synthetic missing-history, correction and unknown-table checks.

`account_changes.py` previews the exact rows, applies an approved change and retains the before and after values for Undo. Direct SQL edits always require review, even with auto-save. Verify both the journal and unchanged records before committing. Keep pending and applied journals private. A stale save or undo must leave the account untouched. The dashboard read is also exercised before and during commit. Use `tests/test_chat_account_changes_browser.cjs` with `tests/chat_flow_server.py` and the corresponding iOS test on port 18869.

For nutrition, compare cumulative totals and itemized entries using `nutrition_reconciliation`. `nutrition_audit.py` independently calculates any original difference from the frozen import. Distinguish legacy optional meal detail from later drift. Preserve unitemized amounts when editing food and do not manufacture an entry or overwrite a user total to eliminate a difference.

Chat availability is included in the signed-in dashboard. The composer and account-specific outbox can work while chat history loads or retries. Chat polls use a private, account-specific ETag and return 304 when unchanged. Run the chat connection browser test against `tests/chat_flow_server.py` on port 18799 and the iOS history outage test on port 18869.

The Mac is the integration/release owner. Server work must be committed and pushed
on branches, brought into main, and tested in the iOS WebView here before the
coordinated server/iPhone release. See the cross-machine rules in `AGENTS.md`.

At workout finish, Update template & values saves the edited structure with completed set values. Update values only copies completed matching sets into the existing structure. A layout change requires a choice before Finish commits the workout. Back to workout keeps it active. Completed weights and reps carry forward automatically from history. An approved template change is stored with the finish and sent after the server acknowledges the workout. The Watch receives the eligible set IDs when the phone changes the layout and sends the choice back with its finish event. Offline retries never create prompts. Session-only exercise replacements stay in history. A one-day program swap credits the scheduled slot and records the workout actually performed. Both workout saves and approved template changes can sync after reconnecting.

Workout history preserves physical set numbers and derives separate warm-up and working-set positions. Carry-forward uses the latest completed values for the template. Previous compares the same working-set position across sessions. Zero added weight counts as a recorded load. When two sets have zero added weight, Previous shows the one with more reps. Blank weights stay unset. Estimated one-rep max requires positive weight. Older live runs recover skipped warm-ups from the saved workout layout.

The subscription chat adapter uses GPT-6.3 Astra with medium reasoning effort. Chat derives its advertised actions from the same set used in proposal validation. Run `tests/evaluate_chat_reasoning.py` for a synthetic comparison, a corrected premise, a simple save, a workout template that requires clarification, and observations that invite useful advice without a save. A separate disposable conversation checks that alcohol logs and dinner budgets stay factual, requested advice is useful and immediate danger gets a direct response.

Optional HTTPS hostnames go in the space-separated `SUNDAY_BROWSER_ORIGINS` setting. Each hostname uses its own host-only cookie and checks the origin on writes. When Google sign-in is enabled, register the callback for each hostname.

BodySpec registers a confidential OAuth client using `scripts/register_bodyspec.py` with the public origin. The default private configuration is `runtime/bodyspec-client.json`. For a second hostname, register its callback using the same script with a separate `--output` and point `SUNDAY_BODYSPEC_WEB_CONFIG_FILE` at that file inside the container. Each user links their own account in chat or Account. Explicit imports use the MCP scan ID and the usual chat review or auto-save setting. Imported scans retain the complete MCP result and personal API sections. Chat reads full saved records on demand. Re-importing matches older summaries by the exact BodySpec report reference and preserves the scan ID, attached reports and manual corrections.

iOS reads notified replies locally. The server encrypts a display snapshot for the registered phone session. SundayReplyService prefetches oversized snapshots before the banner. Chat history later hydrates cards and saved actions. The notification tests exercise warm, terminated, and unreachable-web-shell opens using disposable accounts.

Chat records each delivery attempt in the account database. On a failed message, Details shows its reference. Run `python3 chat_trace.py PATH_TO_ACCOUNT_DB --turn REFERENCE` for the attempts and stages, `--recent-failures` for recent incidents or `--summary` for the past 24 hours. The commands open SQLite read-only. Structured `chat_attempt_failed` service logs carry the same reference. Traces include the release revision, times, action names, validation locations and outcome. Earlier releases recorded only the exception type. Retrying a failed save reuses the request ID. The synthetic model evaluation in `tests/evaluate_prepared_food.py` covers ambiguous batches, removals and explicit waste.

Chat keeps account-specific reply instructions across conversations. The in-app agent can recover agreements from older completed exchanges, revise them, set an end date, or withdraw them. The opt-in synthetic evaluation in `tests/evaluate_reply_instructions.py` exercises this through the configured model.

Chat can save, edit or remove dated calorie and protein limits. Today → Calories and Account → Daily targets open the same week view. Each date resolves to its temporary limit or the account’s usual target. Today, weekly comparisons, meal planning and Watch all use that dated limit.

The Today progress graph aligns the usual calorie and protein goals on a shared horizontal line. Daily summaries use the dated limits. Stats uses the usual calorie and protein targets as horizontal reference lines. Today’s partial intake appears in a lighter bar. Averages and weekly differences include dated logs through yesterday, plus today if its rolling calorie log was explicitly finished. The difference versus day targets uses the dated plan before rollover to avoid counting the same calories twice.

Chat can create a seven-day rolling calorie budget using a daily average or a signed offset from maintenance. The server reserves unlogged days, uses actual intake from past logged days or an explicitly finished today, and allocates the balance equally or to a priority day. The week view shows logged calories for past dates and targets for remaining days. Finishing today's log switches its row to logged calories. Reopening it restores the target. Fixed protein targets still apply.

The Watch face shows calories and protein against the effective targets for the account’s current day. Phone updates and periodic WidgetKit reads use the same daily records. The widget’s read-only key is bound to the originating login and becomes invalid on sign-out.

The Apple Watch caches workout templates after the first iPhone sync. It can start, edit and finish a workout offline. The Watch keeps unacknowledged edits on disk and the phone merges them by workout and set when it next runs. Rest alerts run on the Watch. The Watch workout library opens a movement preview. Active lifting shows the current set and its editable values, with a countdown below the last completed set. Today and the nutrition complication use the same phone totals. The rectangular complication also works in the Smart Stack. Reviewed food entries go to the account’s chat using the paired phone’s session. See the paired simulator check in `ios/README.md`.

The 0.7.6 release incorporated server commits `0a8f109` and `6d27ffa`, which were clean
but unpublished in a separate Linux worktree. Chat history is account-bound with
fewer repeated database reads. A tapped notification can reveal its authenticated
reply before the dashboard finishes loading, preserving drafts and account
isolation. Warm taps reuse visible replies or join an existing history request.
The original commits are retained intact; no live records were modified.

The automatic-coaching implementation and verification below describe 0.7.5.
Consult private release receipts for the latest reconciliation test and upload
results; the presence of this source document does not establish availability.

Sunday has four tabs for Chat, Today, Train and Stats. Account contains
secondary tools. Today presents remaining food, the lifting workout and progress
charts. Cardio is hidden while development continues. Its separate test server
enables the running interface. Keep existing run data and Strava sync intact.

The active iPhone app is a Swift WKWebView container around the established web
interface. It adds keyboard/photo/voice integration, push notifications, workout
Live Activities and rest alerts. A native redesign was explicitly rejected and
reverted; `ios/Sunday/Native` is inactive source, excluded from the build. Do not
reactivate it or replace the existing design.

| Area | Entry points |
| --- | --- |
| HTTP, authentication and account routing | `web.py`, `auth.py` |
| Account-local SQLite document stores and validated actions | `grocery.py` and domain modules |
| Agent context, actions and durable background conversations | `chat.py`, `chat_jobs.py`, `chat_endurance.py` |
| Optional APNs reply notifications | `push.py` |
| Plain JavaScript interface and shared overlays | `web/app.js`, `web/style.css`, `web/dialogs.js` |
| Lifting templates, programs, branches and progression | `web/templates.js`, `web/programs.js`, `web/program-paths.js`, `web/progression.js` |
| Offline workout storage and native workout bridge | `web/offline.js`, `web/workout-native.js`, `ios/Shared`, `ios/SundayWorkoutWidget` |
| Running domain, goals, scheduling and learned pace | `endurance.py`, `endurance_goals.py`, `endurance_plans.py`, `endurance_pace.py` |
| Running interface and agent reference | `web/endurance.js`, `cardio-reference.md`, `docs/CARDIO.md` |
| Automatic running agent review | `cardio_coach.py` |
| Server-side Strava import | `strava_sync.py`, `docs/STRAVA.md` |
| Source verification, server deploy and iPhone archive | `release.py`, `deploy.py`, `deploy_chat.py`, `scripts/archive_ios.py` |

Account data, credentials, imported catalogues, photos, recordings, signing
settings and release receipts are private and excluded from Git. This is one
repository for server, web and iPhone source. Core Python uses the standard
library; browser tests use Playwright; iOS projects are generated with XcodeGen.

## User requirements that must survive future development

- `main` is the source of truth. Keep cohesive backend, interface and release
  commits separate. Release server and iPhone from the same published commit.
- Fix the in-app agent's data access, context, actions and verification. Do not
  personally repair live programs, records or chat as part of a code fix. Use
  synthetic disposable stores for evaluations, including real-model tests.
- Keep Avenir Next, fine regular-weight content, compact controls, gray empty
  placeholders, rounded small overlays and exposed dimmed backdrops. Bold belongs
  in headers. Menus preserve scroll position and dismiss on outside tap. Reuse
  shared components. No emojis, brown accents, stock helper paragraphs or filler.
- Sunday Morning is white with restrained yellow; Sunday Night is dark with pale
  blue. Preserve Sunny, the moon, the small pet star and existing animations.
  Chat personas should sound natural and supportive, without canned AI phrasing.
- Respect account units. Keep source precision; display measurements up to two
  decimals, calories to the nearest five and protein to whole grams.
- Daily body measurements and DXA scans are independent sources. Never invent
  same-day pairing or calibration to compensate for missing context.
- Strava records runs on the phone. Sunday owns planning and progression. Watch
  or Apple Health is not required. Goal setup belongs in chat, not a new wizard.

## What this release adds

The running agent now reviews new imports, manual runs and feedback automatically
on the server. The app may be closed. It can revise future distances, repetitions,
distance increments, target time/pace, custom or foundation sessions and recovery
dates. Existing deterministic progression remains a fallback. The selected goal,
usual weekdays, recorded runs, original schedule and pauses are preserved.

`endurance_adjust mode:pace` accepts an intensity and either `seconds_per_m` or
`target_seconds` with `distance_m`; `seconds_per_m:null` returns to learned pace.
Distance and time are independently adjustable. Upcoming runs show the resulting
pace and target running time. Past attempts retain their target snapshots.

New evidence queues the account's `endurance_coach_state/current` document, with
a 15-second debounce. A server worker checks every ten seconds, giving queued chat
priority. Fingerprints exclude refresh timestamps. Tokens, unique lease claims,
plan/chat revision fences and a final evidence check reject stale results. Jobs
survive restarts and retry with bounded backoff. Three failures wait for new data.

Model output is a short explanation, recorded evidence IDs and at most three
allowed actions. The server validates the complete group in one transaction.
Pending feedback normally holds changes; explicit pain can pause. Increases
require three consecutive comfortable, continuous, pain-free easy reviews.
Automatic dose and speed increases are bounded and cannot be combined. All
rewritten future sessions are checked, not only the next one. No automatic
resume, fabricated feedback, goal replacement, nutrition or lifting edits.

Actual saved changes create `endurance_coach_review` plus an assistant-only chat
turn and a notification job. Holds create only a review, avoiding chat noise.
Cardio has a compact review disclosure and an automatic-adjustment toggle.
Disabling coaching does not pause running. Initial deployment baselines existing
evidence without reviewing history or modifying the live program.

## Verification completed for this change

- 434 Python tests passed, including background execution, retries, stale writes,
  account boundaries, unchanged history, pace/time, elevation and action guards.
- Six real-model scenarios passed using synthetic temporary stores: struggling,
  comfortable, awaiting feedback, pain, target-time adjustment and hilly runs.
  Only the configured model connection was borrowed; no live database was used.
- Automatic coaching, repeated-mile progression and pace browser flows passed
  in Chromium and WebKit, both themes, at phone width.
- Four `EnduranceFlowUITests` passed in the iOS simulator, each exercising both
  themes, including target time, chat handoff, review overlay and history.
- No physical-device notification delivery was newly verified in this release;
  the feature uses the existing APNs delivery path and user permissions.

Run backend tests with `python3 -m unittest discover -s tests -p 'test_*.py'`.
For these browser/native flows, start `python3 tests/endurance_flow_server.py 18803`;
it creates disposable accounts. Run `tests/test_cardio_coach_browser.cjs`,
`tests/test_cardio_practice_browser.cjs` and `tests/test_cardio_pace_browser.cjs`
with Node and Playwright available. Native flows use the Sunday scheme and
`-only-testing:SundayUITests/EnduranceFlowUITests` on an installed iPhone simulator.

The opt-in `tests/evaluate_cardio_coach.py` accepts SSH host, container and model
connection account, plus an ignored output path. It never accepts a live database
path. See `tests/evaluate_cardio_agent.py` for the underlying isolated model call.

## Known limits and follow-up

- Strava summaries do not prove interval completion, pain, effort or no walking.
  The existing run review or conversation supplies that feedback. Imports are
  automatic; readiness is not silently invented.
- Elevation currently means total ascent. The agent receives it and can account
  for hillier runs qualitatively. No absolute altitude, descent, detailed route
  grades or grade-adjusted pace is implemented.
- Numeric pace learning requires qualifying run-only history. Automatic reviews
  cannot invent pace evidence. Coaching bounds are application rules, not a
  clinically validated training model.
- Automatic coaching receives the last twelve complete conversation turns, plus
  persisted program/history. Long-lived free-text constraints do not yet have a
  separate durable memory record. Worker processing is sequential across accounts.
- General offline saving for food/body edits remains outstanding; workout queues
  and chat drafts/retries exist. See `docs/TODO.md` for the selected backlog.
- Some older browser tests still rely on local fixtures. Comprehensive visual
  regression baselines and offsite backup/restore drills remain follow-up work.
- Older `docs/AGENT.md` describes the original grocery integration and contains
  historical assumptions. Prefer current code, account settings, `AGENTS.md`, this
  handoff and current domain documentation for the app's present behavior.

## Release procedure

1. Test on a branch. Review staged source, scan for secrets, and make cohesive
   commits. Fast-forward tested changes to `main` and push. Public source must be
   sanitized; never add private runtime or signing files.
2. On the configured server checkout, fast-forward `origin/main`, then run
   `deploy_chat.py` and `deploy.py` with `SUNDAY_DEPLOY_ROOT` set to that checkout.
   Scripts export committed source, preserve runtime data and retain rollback
   containers. They reject dirty/unpublished/non-main releases.
3. Verify `/health` revision, container source hashes and publicly served web
   bytes. Never deploy loose files or repair production data to make a test pass.
4. Bump version/build in `ios/project.yml`, web cache in `web/sw.js`, and release
   notes in a committed release change before deploying/archiving that revision.
   Use `scripts/archive_ios.py` from clean published main with private signing
   configured. Verify app and widget version/build and `SundaySourceRevision`.
5. Export/upload the verified archive and confirm Apple processing separately.
   Archive success, upload success and TestFlight availability are different
   states. Store exact revision, source checks and distribution status in ignored
   receipts. Do not claim the installed app updated merely because upload passed.

The private companion handoff at `runtime/AGENT_HANDOFF.md` records this machine's
actual repository/server locations, final release revision and evidence paths.
