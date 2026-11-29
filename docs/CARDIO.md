# Cardio

Cardio is independent of lifting: a separate icon tab, plan library, active plan,
calendar, run history, reviews and progression. Its shoe icon is shared with the
Today entry, shown below lifting on days with a scheduled or recorded run. It never
changes lifting programs, completion, volume, rest timers or nutrition targets. Running is the first supported activity.

## Phone flow

1. Choose Run 30 minutes, Run a 5K, Run a 10K, or Custom.
2. Select two or three nonconsecutive run days, a start date and an optional
   starting session. Distance plans require the user's current continuous-distance
   baseline. Custom plans have explicit run/walk intervals and a time milestone.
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
extend the calendar duration. Distance plans use two shorter easy sessions and a
longer easy session per progression block; the longer session increases by 8%,
clamped to 100–500 m, with a reduced fourth block. This distance progression is
Sunday's configurable heuristic, not an NHS prescription or an injury guarantee.

Milestones use confirmed prescribed intervals. An explicit no-walking report can
qualify the actual recording's continuous duration/distance. A GPS summary alone
cannot establish a continuous-running milestone. Projection dates depend on future
completion. No VO2 max, HR zones or missing physiology is inferred.

## Storage and sync

Plans, enrollment snapshots, attempts and activities have independent document
kinds. Writes use account-bound requests, stable retry IDs and optimistic revisions.
Activating another plan cannot redirect a queued schedule edit to the new plan.
Deleting a plan keeps run history and past enrollment snapshots. Offline saves stay
in a per-account local outbox, replay with the original request ID, and show conflicts
without silently applying them. Cached Cardio screens use the shared offline shell.

The chat agent uses the same validated plan operations, including custom interval
plans, scheduling, activation, pauses and manual run logs. Its context includes
plans, account-owned run summaries and user-confirmed reviews. Credentials and
route geometry never enter model context. Chat does not fabricate completed runs from planned sessions.

## Verification

`tests/test_endurance.py`, `tests/test_endurance_web.py`, the Strava background
matching test, and `tests/test_chat_endurance.py` cover schedules, original snapshots,
complete-plan progression, regressions, missing feedback, imports, account isolation,
atomic edits and retries. `tests/test_endurance_browser.cjs` and
`EnduranceFlowUITests` use `tests/endurance_flow_server.py` with disposable accounts.

## Personal pace targets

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
