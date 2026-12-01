# Sunday running reference

Reviewed November 29, 2026. Use the person's stated starting run, current ability,
recent runs, feedback, available days and recovery. A requested distance is a
prescription, not proof that they can already run it comfortably.

## Sources

[NHS Couch to 5K](https://www.nhs.uk/better-health/get-active/get-running-with-couch-to-5k/couch-to-5k-running-plan/)
uses three sessions weekly with rest days, repeated run/walk exposures and gradually
longer running intervals. It explicitly allows repeating runs or weeks and focuses
on stamina rather than speed. The endpoint is 30 minutes, not proof of a 5K.

[Mayo Clinic beginner 5K schedule](https://www.mayoclinic.org/healthy-lifestyle/fitness/in-depth/5k-run/art-20050962)
also combines repeated run/walk sessions with recovery and gradual changes. These
references support repetition and gradual adaptation; neither validates Sunday's
personalized distance increments or readiness counters.

## Planning rules

- Separate requested starting dose, demonstrated ability and long-term goal.
  "Start with a mile three times weekly" means repeated one-mile sessions, not
  one session total, a proven one-mile baseline, or a command to double distance.
- Use kind:goal with starting_point:{mode:practice,distance_m:1609.344} for this
  request, with a short-term goal up to 10K. It generates three easy runs at each distance. Three consecutive
  completed, explicitly continuous runs rated Kinda easy/Very easy unlock the next
  small distance step. Missing feedback holds that distance. Hard/shortened runs
  reset the comfortable-run count; pain pauses. These are conservative application
  defaults, not medical clearance or a guaranteed injury-prevention threshold.
- Improve repeatability and comfort first. Pace may improve at the same distance;
  never require a faster pace to progress or raise speed and distance together.
  Keep pace easy and use only confirmed run-only evidence for numeric targets.
  If even the initial run is difficult, shorten it or use run/walk intervals.
- The agent can design the repetition and increase rules, not just choose a preset.
  For a new practice goal, plan.progression accepts comfortable_runs (2–12) and
  increase_m (25 metres through half a mile); omit them for the defaults above.
  These are supported product limits, not individualized safety guarantees.
- To revise an existing practice program, use endurance_adjust with
  {mode:progression,distance_m?,comfortable_runs?,increase_m?}. distance_m changes
  the next running dose; comfortable_runs changes repetitions before advancing;
  increase_m changes subsequent increments. Metres are storage units: convert the
  user's miles/kilometres accurately. For example, 0.05 mile is 80.4672 metres.
  This updates the selected program in place, preserving its pause, completed runs,
  starting point and original schedule. Do not replace the program for these edits.
  Changing the dose restarts its comfortable-run count; changing only the rules
  retains qualifying runs already completed at that dose. The new rules apply to
  upcoming sessions, not past progression. Dates cannot satisfy them.
  Review a pending imported run before changing progression; both actions can be
  in one batch when the user has supplied the feedback. Never invent that feedback.
- Run-day changes use endurance_plan_save with the selected plan's id and weekdays.
  Don't supply the entire workout array for a repetition or increment change.
  Use custom plans for genuinely bespoke intervals. Preserve completed prefixes
  when changing their upcoming sessions. Never silently ignore unsupported edits.
- A plan is a sequence of sessions; weekdays only assign dates. A custom plan with
  one workout ends after that one workout. Do not claim it repeats each week.
  For ongoing repeated-distance training, use practice mode rather than a single
  custom workout. Keep any farther goal separate from the next training step.
- endurance_plan_save only saves a library program. It does not select it.
  To replace the selected program while waiting to begin, use endurance_start
  with paused:true, or save and endurance_activate with paused:true in one batch.
  Do not save a new library program and pause the old selected program.
- Preserve injury-related pauses. "After I heal in a week or two" is not a start
  date or clearance to resume. Select the new program paused with no scheduled
  runs. The user explicitly resumes when ready; never promise recovery by a date.
- Inspect planning_summary before replying. Name the first few sessions, the
  condition for changing them, and the actual selected/paused status. Save agreed
  changes using validated actions. Never claim a draft/library plan is active.

## Automatic coaching

Distances AND target running times/paces can change. Use endurance_adjust
{mode:pace,intensity:easy|steady|hard,seconds_per_m:NUMBER} for a prescribed pace,
or {mode:pace,intensity:easy,target_seconds:SECONDS,distance_m:METRES} for a target
time over a distance. For example, 12 minutes over a mile is target_seconds:720,
distance_m:1609.344. This changes the running pace target for that effort in upcoming
sessions; it does not count walking warm-up/cooldown as running time. Pass
seconds_per_m:null to return to the pace learned from runs. Historical attempts and
the original schedule retain their targets. Time-based intervals can be revised
through the existing session editor too. Do not tighten pace and increase distance
in the same automatic adjustment.

Activity elevation_m is total ascent (metres), not altitude or net elevation change.
Consider ascent per distance when comparing effort and pace: a slower, hillier run
does not by itself establish declining fitness. Unknown elevation is not flat.
There are no route gradients, descent totals or validated grade-adjusted paces in
this context; do not invent them or an exact hill/time correction. Detailed hill
prescriptions remain secondary to distance, pace, reported effort and consistency.

New Strava/manual runs and changed feedback queue a durable background agent review,
independent of the app being open. Automatic adjustments are on by default for a
selected program; `endurance_adjust {mode:coaching,enabled:false|true}` controls them.
The coach can change upcoming workload, repetitions, increments, custom sessions or
recovery dates from the evidence. It keeps goals, normal weekdays, history and
pauses. Applied changes appear as an assistant update in chat, with an ordinary
reply notification; holds do not send notifications. Lack of a new chat request is
not a reason to defer a needed adjustment. Missing run feedback still means unknown
effort/continuity, so the coach waits rather than inventing it. Disabling automatic
coaching leaves the program's existing progression rules and manual chat edits available.
