# Program paths

Flexible programs can contain one choice between 2–5 named paths. Each path holds 1–30 workouts; the entire program has a maximum of 60 workout slots, counting all alternatives. Shared workouts can precede or follow the choice. Calendar-day and weekday schedules retain their existing behavior. Nested choices are not supported.

Example: A → B → C → choose Combined [D1] or Split [D2 → E2]. In the editor, add **Branch**, then use **Edit paths** and arrange each alternative. The editor's Cancel, Escape and backdrop discard its local changes. A shared connected route diagram shows the fork in the editor, program overview, and compact path picker. The setup heading is **Workout alternatives**; **Choose a path** is reserved for the in-week decision. New paths default to neutral Option 1/2 labels. Activation defaults to **Choose when I get there**; its optional **Already started a path?** field is only for catching up. Today and the program overview offer the picker when the sequence reaches the choice, including immediately after finishing a shared workout. Opening a preview changes nothing. Starting the first workout selects that path; discarding that first workout reopens the choice. Finishing it locks the path until the next scheduled reset or complete untimed round. The schedule editor remains available for explicit corrections and joining mid-cycle.

Program activation accepts `path_id` when joining a path already in progress. `start_index` and `completed_indices` then refer to its expanded workout sequence. Without a selection, activation is restricted to shared steps before the choice or the choice itself. Setup completion flags never generate workout logs.

The saved program structure is `steps: [{routine_id}, {paths: [{id, name, steps: [{routine_id}]}]}, ...]`. Existing linear programs need no migration. Path IDs are stable within a program. Structural edits clear the old path selection and reset a branching program's position; notes/name edits preserve it. Workout context carries path ID, period, round and position so stale sessions cannot advance a new program or cycle.

Before selection, Today shows the possible total workout range and planned volume shows the range across alternatives. After selection, totals reflect only the chosen path. Completed volume still comes from recorded sets, never from template plans or setup checkmarks. Calendar windows show the possible workout count without coloring future dates.

Offline snapshots carry the path and round. Sequential offline completions advance the local expected workout and replay in order on reconnect. Starting/discarding a path and repeating untimed rounds are supported. Old-period uploads remain history but do not select or advance a new period.

The chat agent can create/edit paths using the same program schema and resolve newly created workout references inside paths in one atomic batch. No separate history records, prospective loads or artificial completions are created.

Validation: `test_program_paths.py`, `test_program_paths_offline.cjs`, `test_program_paths_browser.cjs`, `test_program_paths_sync_browser.cjs`, chat training coverage, and `SundayUITests/testProgramPathChoice`. Existing linear program, volume and offline tests remain regression checks. All fixtures use synthetic accounts.
