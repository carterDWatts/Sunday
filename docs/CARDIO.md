# Cardio

Cardio is independent of lifting: a separate icon tab, ongoing running goal,
calendar, run history, reviews and progression. Its shoe icon is shared with the
Today entry, shown below lifting on days with a scheduled or recorded run. It never
changes lifting programs, completion, volume, rest timers or nutrition targets. Running is the first supported activity.

## Phone flow

1. Cardio starts with Beginner 5K: short run/walk intervals on Monday, Wednesday
   and Friday. There is no setup form. This is a fallback, not an assessment of the
   user's ability; recorded history never silently moves the starting level.
2. Adjust in chat opens an unsent draft in the agent conversation. Describe the
   goal, comfortable running ability or available days there; the agent uses those
   details to tailor the program. It supports 1 mile, 2 miles, 5K, 10K, half marathon,
   marathon and custom distance in account units, two or three nonconsecutive days,
   and custom sessions. Existing drafts, attachments and edits survive the handoff.
   Changed goals or starting ability create a new enrollment while preserving past
   runs and original schedules. Run-day and upcoming-session edits keep the current
   enrollment. Previous programs remain accessible from the program menu.
3. Read today's running target and effort in Cardio or Today. Full intervals,
   warm-up and cooldown are under Details. Targets use the account unit setting, including min/mi or min/km. Pace ranges
   adapt from recent run entries; without qualifying history, the effort label remains. Record in Strava on the
   phone. The existing server importer runs independently of an open Sunday app.
4. A unique recording in the current session's date window is linked automatically.
   Multiple recordings on one day, an already linked recording, or a recording
   outside that window require the user to choose a run. Imports are still visible
   in history. Manual logging uses actual distance and moving time.
5. Confirm As planned or Shortened. Difficulty is optional: Very hard, Kinda hard,
   Kinda easy, Very easy. Aggregate Strava distance/time does not prove that the
   intervals were performed; Sunday never silently invents that confirmation.

## Schedule and progression

Activation stores an immutable original plan and date schedule. Current dates and
milestone projections are computed separately. Passing dates cannot advance the
session index. Missed dates move the same prescription to the next selected day;
manual rescheduling moves later sessions as needed, keeping at least a full
calendar rest day between planned runs. Pausing hides the actionable schedule;
resuming does not compress missed sessions. Skipping skips the date, not a level.

A reviewed completion advances one session. Shortened sessions repeat. An easy
session rated Very hard or Kinda hard repeats; two successive Very hard reviews
at that level step back one session, bounded by the user's selected starting
level. A hard session may appropriately feel Kinda hard. A pain report pauses the
plan until the user resumes. No rating is fabricated when the user omits it.
These are transparent application rules, not a validated prediction of injury or
physical readiness. Changing an earlier review can conservatively reduce the
current level; it does not rewrite the prescriptions of later historical runs.

Foundation is adapted from the [NHS nine-week Couch to 5K plan](https://www.nhs.uk/better-health/get-active/get-running-with-couch-to-5k/couch-to-5k-running-plan/):
27 run/walk sessions, five-minute warm-up/cool-down walks, ending at 30 continuous
minutes. Thirty minutes is not assumed to equal 5 km. Two selected days per week
extend the calendar duration. Time-based starting points use conservative entry
checkpoints within that foundation: 2, 5, 10, 20, 25 and 30 comfortable minutes.
Run/walk entry is capped at the interval portion. These placement rules are Sunday
heuristics; NHS does not validate these personalized checkpoints.

Goal distance stages use two shorter easy runs and one longer easy run per block,
with a reduced fourth block. Longer targets grow by roughly 8%, bounded by one
practical distance step and 0.5 mile, then rounded down in account units (0.1 unit
below 2.5 units; 0.25 above). The final target is exact, including named races.
These are application heuristics, not an NHS distance plan or an injury guarantee.
Legacy distance plans retain their existing 100–500 m step behavior.

Completing the foundation extends the same goal into distance training using an
explicitly run-only recording. Without that evidence, Sunday asks for a current
comfortable distance. A 30-minute session alone never proves a 5K. Goal completion
requires a completed, pain-free review and actual run-only recorded distance at or
above the target. Unconfirmed final distances repeat rather than mark the goal
reached. The home screen shows the next run and a milestone path, not a fixed
number of weeks. Original schedules and past attempts remain unchanged.

Legacy milestones use confirmed prescribed intervals; new goal milestones require
actual recorded run-only distances. An explicit no-walking report can
qualify the actual recording's continuous duration/distance. A GPS summary alone
cannot establish a continuous-running milestone. Projection dates depend on future
completion. No VO2 max, HR zones or missing physiology is inferred.

## Repeat a requested starting run

A requested starting dose is distinct from demonstrated comfortable ability. Goal
starting_point mode `practice` with distance_m generates three easy sessions at the
requested distance per phase, for goals up to 10K. Imperial increases are 0.1 mile below 2.5 miles,
then 0.25 mile; metric uses the same increments in kilometres. The last target is
exact. These are application defaults, not a clinically validated training plan.

Three consecutive completed, pain-free, explicitly continuous runs rated Kinda easy
or Very easy are required before moving to the next distance. Missing feedback
holds the last session at that distance; a hard or shortened run resets the count.
A completed practice run must cover at least 98% of its prescribed distance (GPS
measurement tolerance). No elapsed days, scheduled sessions, faster pace targets or
starting claim count as achieved progress. Earlier review corrections recompute
readiness. Existing programs retain their original prescriptions and behavior.

`endurance_start` and `endurance_activate` accept `paused:true` to select a new
program without scheduling runs or matching imports. Otherwise an existing pause
carries into the replacement unless explicitly overridden. A library save does
not select a program; weekdays do not make a one-session custom plan recur.
The agent receives selection status, near-term prescriptions, readiness conditions
and `cardio-reference.md`, which separates NHS/Mayo guidance from Sunday's rules.

The agent can choose a practice goal's `progression:{comfortable_runs,increase_m}`
when creating it. The defaults remain three runs and the unit-based steps above.
Supported customization is 2–12 comfortable runs and increments from 25 metres to
half a mile. These limits describe application support, not medical clearance.

`endurance_adjust {mode:progression,distance_m?,comfortable_runs?,increase_m?}`
rebuilds the upcoming portion of a selected practice program. It retains the same
enrollment, completed prescriptions, original schedule, recorded runs and pause.
Rule-only changes retain qualifying exposures at the current dose. A changed dose
gets a fresh phase and cannot reuse old attempts as evidence. Rule boundaries keep
past advancement from being recalculated under newly requested repetition counts;
correcting a past review can still reduce progress. Pending runs must be reviewed
first. No program data is migrated or personalized by deployment.

## Automatic agent review

New imported/manual runs and feedback enqueue a durable background agent review.
The service runs it without an open app or a new user message. It receives running
history, reviews, recovery and recent conversation constraints, and may revise the
next distance, repetition/increase rules, upcoming custom or foundation sessions,
or recovery dates. The deterministic progression remains a fallback while the
agent can judge whether that plan still fits the evidence.

It retains the goal, usual run weekdays, original plan and calendar, actual runs
and pauses. Pending feedback prevents guessing effort or continuity. Increases
require consecutive comfortable reviews; the agent can shorten unsuitable doses
after difficult runs. Changes use the same domain validators in one transaction.
Unrelated actions, record fabrication, restarting/deleting programs and automatic
resume are rejected. These controls are product rules, not clinical clearance.

Applied changes post an assistant-only update in the existing conversation and use
its private notification delivery. Holds remain available through the compact
Cardio review disclosure but do not create chat messages or notifications. Pause
automatic adjustments in the program menu or chat; this keeps existing progression
and manual editing available. The preference survives selecting a new program.

Evidence fingerprints ignore refresh timestamps, preventing repeated coaching for
identical imports. A short debounce combines import and feedback events. Newer
evidence, user chat or plan changes invalidate an in-flight reply. Jobs survive
restart with leases and bounded retries; chat work takes priority. A failure never
claims a save. Initial startup records a baseline without reviewing old history or
altering existing programs; only subsequent evidence events schedule reviews.

`tests/test_cardio_coach.py` covers background execution, deduplication, history,
account boundaries, stale writes, disable/resume preference, no-ops, retry/restart,
leases, action restrictions and assistant-only history. Strava tests verify import
enqueueing. `tests/evaluate_cardio_coach.py` runs the actual model against disposable
struggling, comfortable, unreviewed, pain, target-time and hilly-run scenarios;
no live program is used.
Browser and iOS tests cover compact review overlays, automatic-adjustment controls,
draft preservation and assistant-only conversation updates in both themes.

## Storage and sync

Plans, enrollment snapshots, attempts and activities have independent document
kinds. Writes use account-bound requests, stable retry IDs and optimistic revisions.
Activating another plan cannot redirect a queued schedule edit to the new plan.
Deleting a plan keeps run history and past enrollment snapshots. Offline saves stay
in a per-account local outbox, replay with the original request ID, and show conflicts
without silently applying them. Cached Cardio screens use the shared offline shell.

The default initializer is an authenticated, account-bound POST, never a read side
effect. It runs only at state revision zero with no saved plans or enrollments;
concurrent requests create one default. Saved, paused, deactivated or deleted
programs never trigger it. The per-account outbox retries interrupted initialization
with the same request ID. Offline first setup shows pending sync until confirmed.

The chat agent knows whether the beginner default is active and handles setup in
conversation. It uses supplied ability/history and asks only for missing details
that materially affect the plan. It uses the same validated plan operations, including custom interval
plans, scheduling, activation, pauses and manual run logs. Its context includes
goals, starting-point evidence, account-owned run summaries and user-confirmed reviews. Credentials and
route geometry never enter model context. Chat does not fabricate completed runs from planned sessions.

## Verification

`tests/test_endurance_beginner.py`, `tests/test_endurance_goals.py`, `tests/test_endurance.py`, `tests/test_endurance_web.py`, the Strava background
matching test, and `tests/test_chat_endurance.py` cover schedules, original snapshots,
complete-plan progression, regressions, missing feedback, imports, account isolation,
atomic edits and retries. `tests/test_endurance_browser.cjs` and
`EnduranceFlowUITests` use `tests/endurance_flow_server.py` with disposable accounts.

## Personal pace targets

The agent can prescribe and change target time independently of distance through
`endurance_adjust {mode:pace,intensity,seconds_per_m}` or
`{mode:pace,intensity,target_seconds,distance_m}`. A target applies to upcoming
sessions at that effort. Distance and pace determine the displayed running target
time, excluding warm-up/cooldown walks. `seconds_per_m:null` restores learned pace.
Planned targets and recorded attempt targets stay distinct; changing a plan never
rewrites historical target times. Automatic faster targets need reviewed run-only
evidence and modest changes, and cannot accompany an increased running dose.

The coach receives total ascent (`elevation_m`) and considers ascent per distance
when comparing runs. Unknown elevation is not flat. Absolute altitude, descent,
route grades and grade-adjusted pace are not available; detailed hill programming
remains outside this version.

Pace suggestions use the median of up to five recordings in the past 60 days per
intensity (easy, steady or hard). A recording qualifies only with explicit no-walking
feedback and known intensity; linked plan runs also need a completed review. Pain,
shortened/pending sessions, expired imports and invalid measurements are excluded.
Warm-up/cool-down walks must be outside a recording marked as run-only. Aggregate
run/walk totals never establish running pace. Manual logs and standalone Strava runs
can supply this feedback under Run details; plan runs use their existing review.

The displayed range is ±2.5% around that median, rounded outward to five seconds in
the selected pace unit. Easy runs rated Kinda hard/Very hard contribute a 5%/10%
slower observation. Easier ratings do not force faster targets. This is Sunday's
transparent application heuristic, not an NHS rule or a physiological prediction.
Targets adapt only with evidence; future calendar dates do not imply faster pace.
Profile values remain in seconds/metre so switching units never retrains the model.
Original schedules and recorded-attempt targets retain their snapshots. Explicit
feedback edits recalculate upcoming suggestions and do not rewrite past targets.

`tests/test_cardio_goals_browser.cjs` covers automatic beginner initialization,
both unit settings, chat handoff, draft/attachment/edit preservation, agent-created
programs, interrupted setup retries and intentional deletion in Chromium/WebKit and
both themes. `tests/test_chat_endurance.py` verifies that validated agent proposals
can tailor the default without losing prior runs or snapshots. The iOS flow checks
the real WebView, keyboard and unsent draft restoration.

## Program overview

Cardio connects the starting run or ability to the current stage and next few actual prescriptions. A long-term goal sits separately below, rather than appearing to be the next session. The weekly calendar and recent recordings sit below it. Run days in the program header open chat for schedule changes; each milestone opens the existing detail overlay. Existing enrollments and schedules are unchanged by this presentation.

Measured growth comes only from completed, continuous, pain-free recorded attempts in the active enrollment. The best value, change from a comparable starting baseline, and thin goal progress bar never use future prescriptions or pending reviews. The stage label comes from the next prescription; paused programs retain their stage and Resume action, and the foundation-to-distance transition offers Update in chat.

`tests/test_cardio_program_browser.cjs` checks the route, preview/log access, measured growth, pending/pain/interval exclusions, paused/completed states, overlay dismissal, and responsive widths 320/375/414/768 in Chromium and WebKit, both themes. `EnduranceFlowUITests` verify the program route in the iOS WebView.

`tests/test_cardio_practice.py` covers repeated-distance readiness, missing and corrected feedback, difficult/shortened runs, pauses and account-local selection. `tests/test_cardio_practice_browser.cjs` exercises three recorded mile runs through the real UI, their reviews, the 1.1-mile unlock, paused previews and overlays in both themes/engines. The iOS suite also verifies the paused one-mile plan.

`tests/test_cardio_agent_progression.py` checks in-place edits, credited runs,
history, pause and review preservation, invalid/stale proposals, atomic saves and
idempotent chat retries. `tests/evaluate_cardio_agent.py` is an opt-in real-model
evaluation: it creates disposable synthetic stores and runs multi-turn creation,
schedule/progression edits, metric targets, history preservation and custom
intervals through `Chat.send`. Its remote helper calls only `Chat.model` with the
synthetic context; account configuration selects model credentials, never a live
database. It accepts no database path and applies every result locally.

Run with `python3 tests/evaluate_cardio_agent.py --ssh-host HOST --container CONTAINER
--connection-account ACCOUNT --output runtime/cardio-agent-evaluation.json`.
