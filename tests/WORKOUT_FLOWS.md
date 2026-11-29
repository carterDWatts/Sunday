# Workout interaction checks

All UI tests use synthetic local data. They never write to the production account or workout history.

Start the current-asset fixture server:

```sh
python3 tests/serve_native_preview.py
```

With Playwright available, run:

```sh
node tests/test_workout_flow_matrix.cjs
```

The matrix covers 88 flows across Chromium and WebKit:

- Light/winter themes, 320/393px widths, fast/delayed saves, and checks from idle, weight entry, rep entry, or an open rest keypad (64 combinations).
- Every ordering of three set completions, undoing an earlier set, offline saves, and lost acknowledgements (12 combinations).
- Invalid then corrected entries for weighted, assisted, reps-only, timed, and distance exercises (10 combinations).
- Finger drift, cancelled presses, double taps, and a keypad at the bottom of a long workout (2 sequences).

Assertions include no unintended finish/discard calls or history writes, stable check/input elements and row positions, correct timer ownership, saved set values, and navigation/resume behavior. The six completion orders also use different weights/reps per row and compare neighboring input values, colors, and backgrounds before and after each check. `FLOW_ENGINE=chromium` or `FLOW_ENGINE=webkit` runs one engine. `FLOW_EDGES_ONLY=1` runs the validation and gesture edge cases.

Native iOS Simulator checks are in `SundayUITests.swift`:

- `testWorkoutCheckInteractionPermutations`: real system keyboard weight/rep edits and the custom rest keypad, single/double checks, minimize, navigation, resume, and explicit Finish.
- `testCheckingSetLeavesNeighborFieldsUnchanged`: pixel comparisons of neighboring weight/reps fields, unchanged values and positions, and checks above/below completed sets plus undo.
- `testCheckAtBottomOfLongWorkout`: a keypad open at set 12, checking that set without activating the row underneath after the keypad closes.
- `testWorkoutSheetTimerAndDiscard`: rest entry/deletion, ±10-second changes, progress placement, swipe-down, chat draft retention, skip, cancel discard, and discard.

The native tests launch the debug app with `SUNDAY_TEST_URL=http://127.0.0.1:18766`. Release builds always use the production origin.

Additional regression suites: `test_live_workout_browser.cjs`, `test_templates_browser.cjs`, and `test_swipe_rows_browser.cjs` (these use the existing preview fixture on port 18765).

Library and shared menu regressions:

- `test_library_interactions.cjs` uses the current fixture at port 18766, testing hold/scroll separation, insertion before/after another tile, cross-folder moves, both themes, delete/cancel, keyboard focus, and nested exercise menus in Chromium and WebKit.
- Native `testTemplateHoldDragMenusAndDelete` performs real iOS long presses, same-folder and cross-folder drags, screenshots the action sheet, and cancels/confirms template deletion.
- `test_training_library.py` verifies revision checks, request replay, folder membership cleanup, and preservation of active/completed workouts when deleting a template.
