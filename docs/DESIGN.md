# Sunday interface

Keep the established interface: Avenir Next with system sans fallbacks, fine typography, compact controls, and four low-profile icon tabs for chat, Today, lifting and stats. No emojis. Sunny and the moon retain their existing artwork and animation.

## Interface copy — explicit user requirement, November 20

Never add filler text. Titles, field labels, action names, values and visual structure must explain the interface. Do not add coaching captions, motivational lines, conversational questions, reassurance, or paragraphs narrating how a control works. No slogans, AI-style framing, or endings such as “Always your choice.” If an explanation seems necessary, first fix the title, label, grouping, state or affordance. Do not replace a removed caption with a different caption saying the same thing.

Use direct nouns for headings and concrete verbs for actions. Suggestions show the proposed weight/reps and explicit Apply/Dismiss controls, without a conversational pitch. Reset settings name what restarts; the next reset date is a value, not a paragraph. Omit redundant descriptions and empty hint containers so they do not leave gaps.

Keep actual content: user records, recipe instructions, requested chat answers, axis labels, units, actionable validation/errors, and save/sync status. Necessary source methodology belongs in an optional disclosure, with factual labels and concise definitions. Do not hide errors, uncertainty, or consequential action scope to reduce word count. Input placeholders may show a short example or current/default value in muted gray; they must not become entered data. Accessibility names remain descriptive even when visible controls use icons.

Apply this rule to every new or edited screen. Check the rendered result in both themes: no stock openers, helper paragraphs, redundant notes or spacing left behind. Chat remains personable through direct, relevant answers; never append canned encouragement or repeat details already visible in a card.

The desktop website aligns its header and content in a centered column and labels the navigation icons. Each browser section has a URL and supports Back and Forward. The iPhone keeps its compact icon tabs.

## Typography

Use regular 400-weight form labels, values, and placeholder text. Placeholders must use the shared muted gray in both themes, never black or the same visual weight as entered values. Bold belongs in headers: page titles, dialog titles and actual section headings use 600 weight. Content sections use 400 weight, including list/meal/workout names, values, descriptions, inline chat text, form labels, and menu choices. Do not style a row as a heading merely because its markup uses `strong` or `h3`. Program and path editors follow the same rule. Semantic emphasis may remain in markup without making the body copy bold.

## Themes

Sunday Morning uses white, black text, neutral gray rules, and restrained yellow highlights. Yellow belongs in selected surfaces and small accents, not dark ochre/brown action text. Workout actions and headings use the shared ink token. Sunday Night uses the existing dark background and pale ice blue accents. Reuse theme tokens; do not introduce per-screen palettes.

## Overlays — explicit user requirement, November 19

Never recreate the large blocky action menus or phone-wide menu sheets. Contextual actions use the shared `actionMenu()` compact rounded popover, near the tapped control, with a softly dimmed background. Keep the underlying screen in place and visible. Use simple 44px rows, small line icons, and no heavy menu borders or redundant headings/cancel sections. Tapping outside or Escape dismisses without acting on the content beneath. Preserve keyboard accessibility without touch focus boxes.

Selection tasks such as creating a superset use a small centered overlay with Cancel, title and Save in one header. Selection is a draft until Save; Cancel/backdrop must not change the workout. Show concise selectable rows, not stacks of bordered cards. Keep larger content editors separate from these contextual menus.

Workout set numbers open a small type selector: working, warm-up, drop and failure. RPE has a separate small selector one tap deeper. Exercise menus include adding a warm-up and creating/editing a superset. Superset members have matching thin side lines and a small link control; do not repeat a paragraph of peer names on each exercise. Warm-ups do not consume working-set progression or overwrite a running rest timer's set identity.

Workout tiles lift after a 400ms hold. Movement before the hold scrolls normally; lifted tiles show insertion markers and can move between folders. Preserve Arrange and Move to folder alternatives. Deleting templates preserves workout history and active snapshots.

## Validation

Use synthetic data, not the user's workout records. Review both themes at iPhone width and test the actual iOS WebView. Check overlay placement near screen edges, backdrop dismissal without click-through, selection cancel/save, stable set identity after insertions, and offline restore/sync. No redesign of the native wrapper or alternate native screens.

## Chat composer

Show the user’s own words in the composer, sent bubbles and edit history. Pass the action that opened chat as structured context. Opening chat from another screen preserves an existing draft and sends nothing until the user speaks or presses Send.

The message field stays editable while chat connects or is unavailable; gate sending, not drafting. Tapping the composer's padding focuses the field in the same user gesture, while taps inside the textarea retain native caret/selection behavior. On backgrounding, preserve the draft and release keyboard focus. Keep the input node stable during replies and uploads.

Unsent photos and PDFs have a small circular X on their top-right corner, with a 44px touch target and an accessible remove label. No Remove caption below thumbnails. Sent images remain separate from message bubbles and have no draft removal control. Clear the file input after selection so a removed file can be selected again.

Attachment picking uses the real file input over the plus icon, independent of the shared network action lock. Do not replace this with a synthetic click on a hidden file field. Navigation from a pointer requires the press to start on that same tab/control; cancelled or retargeted releases must not change pages when the keyboard or picker moves the layout.

Photo preparation uses asynchronous JPEG encoding and progressively reduces quality/resolution to fit the existing 2 MB attachment limit. Ordinary phone photos should not be rejected as “too detailed.” An offline-shell update waits for the file picker, upload, text editing, active workout and pending save to finish; it captures the current tab and draft before reloading.

Rep ranges use a compact centered overlay above the keyboard, with min reps, max reps and weight step on one row. The movement's range control has a subtle filled outline and chevron. Inputs are empty with gray current/default placeholders; typing starts fresh and untouched fields keep the shown value on Save. No explanatory caption. Show Remove only for an existing range, and preserve the underlying workout on Cancel or backdrop dismissal.

Sets and exercise headings have small grip handles in templates and active workouts. Dragging starts from the handle, with a lightweight preview, insertion line and edge scrolling. Other touches retain editing, check-off and swipe behavior. Tapping a handle offers Move up/down; set handles also expose Delete, replacing the invisible overlapping swipe-menu hit target. Arrow keys provide the same ordering without dragging. Escape, cancelled touches and backgrounding cancel the move. Reordering retains each set's identity, completed status, values, effort, set type and rest timer; active workouts remain local-first and changes to exercise order participate in the template-update offer.

Menu scroll position: use `showDialog`, `closeDialog`, and `setDialogContent` from `web/dialogs.js` for every overlay. Opening, dismissing, nesting, or saving a menu must preserve the underlying page and editor scroll positions. Use the shared content helper when rebuilding an open editor; never reset its scroll as a side effect of superset, set-type, effort, warm-up, or range changes. Focus restoration must not scroll, and delayed scroll resets must not fight the next user gesture. Intentional navigation and explicitly adding a new exercise can still reveal the requested destination.

Set row gestures: swipe left across weight, reps, previous, or completion controls to reveal Delete in both templates and active workouts. Only the reorder handle owns dragging for order. Commit to a row swipe only after horizontal movement; vertical movement scrolls normally, and swiping must never toggle completion or open a menu/keypad. A workout’s structural edits stay local to that session unless the user explicitly chooses Update template & values.

Active workout hierarchy uses the shared theme accents: a compact filled Finish action, a tinted exercise-heading strip with a fine accent underline, soft rest dividers, and a highlighted countdown with an accent progress bar. Sunday Morning uses yellow surfaces with black text, never brown text; Sunday Night uses the same structure with its ice-blue tokens. Keep set rows compact and avoid boxing in entire exercise sections.

Set state is explicit: pending sets have an empty circle, completed sets have a filled green circle/check, and the next set has a soft theme tint, a narrow accent edge, and a small Now/Next label. Next means rest is running; Now means ready. Use the same superset-aware order as the lock screen. A running countdown says Rest and keeps its progress bar; unused/rested dividers stay neutral. State changes must not move controls or edit neighboring values.

Finish asks for a template choice only when the workout structure changed. Weight and rep changes carry forward from completed sets. The choice must happen before the workout is saved. Back to workout returns to editing. A backdrop tap or Escape cannot choose an outcome. Finishing opens a compact Workout complete overlay with time, completed set count and working volume. Personal records use small rounded badges per movement: Weight, Volume and Est. 1RM; reps-only movements can show Reps. Use a fine medal SVG, pale theme fill and regular text, without celebration copy or emojis. Volume compares the movement's total working-set load × reps in one session; estimated 1RM uses the chart's Epley calculation for 1–12 reps. Only strict improvements over existing records qualify. Exclude warm-ups, unfinished sets, unsupported tracking types and future sessions; normalize units and resolve catalogue aliases without mixing equipment. Ties and first logs get no PR badge. Compute before queuing the finish so online/offline results agree. Done and backdrop taps close the summary with no follow-up prompt.

Set swipe motion follows horizontal movement continuously, with gentle resistance beyond the revealed Delete action and a short eased settle on release. Short flicks can open/close the tray; cancelling never deletes. Keep the inset, rounded Delete action visible throughout closing, but inert until fully revealed. Preserve the normal vertical scroll and reduced-motion paths.

Workout-start previews use a compact 360px overlay with 24px corners, light 15px movement names, muted set details, and faint separators only between movements. Show the working-set count and configured rep range together, with the starting weights and reps directly below. Exclude warm-ups from both lines and the library card totals. Omit exercises that have only warm-ups. Show a shared weight once and keep each distinct weight with its reps in set order. Use a 44px-high rounded Start workout button aligned right, rather than a large full-width rectangular footer. Preserve outside-tap dismissal and the existing workout-start behavior.

Program branches use the shared `programRouteMap` renderer: a thin accent fork, connected workout nodes, quiet rounded route surfaces, and explicit “or” labels. Keep shared workouts on the main sequence. Use “Workout alternatives” and “Edit paths” during setup; reserve “Choose a path” for the decision reached while training. Avoid assumed Combined/Split meanings in new defaults. Opening or dismissing the picker must never choose a route.

## Full interface audit — November 20

Use the existing shared corner tokens: `--radius-control` (10px), `--radius-action` (22px), and `--radius-surface` (16px). Form fields use a quiet fill and regular text; selects share a chevron and a 44px control height. Avoid introducing another per-screen radius or native-looking outlined select.

Size menus and pickers to their content and the space between the safe areas and keyboard. Keep a visible margin for backdrop taps. Only scroll when the content exceeds that space, with one scrolling region per overlay. The calendar and exercise browser keep their headers accessible as the list scrolls. Generic details use a 360px width and 22px corners. Long recipe, goal and program editors can use 420px. Active workouts and template editing retain their dedicated work surfaces. Context menus use `actionMenu()` near the tapped control.

Recipe details share `recipeDetails()` across Today, saved variations and recipe logging. Show nutrition first; Ingredients and Make it start collapsed and expand in place. Keep servings, units, optional ingredients, instructions, and the meal action intact. A long recipe must not force a nearly full-screen initial popup.

See `UI_AUDIT_2026-11-20.md` for the reviewed surfaces and regression checks.

## Numeric precision

Use the shared `num()`/`weightText()` formatters for measurements, weights, distances, records, chart readouts and prices: up to two decimal places, with no unnecessary trailing zeroes. A 31.25 lb load must display as 31.25 lb in Previous, history, suggestions and lock-screen details. Keep full-precision source values for calculations, comparisons and saves; inputs must not silently reduce existing precision. Nutrition uses its separate formatter: calories to the nearest five and protein to whole grams. Practical kitchen fractions stay exact.

Weight and rep fields use shared replacement entry in templates and active workouts. A tap highlights the entire existing value; the first digit or Delete replaces it, and subsequent digits continue that entry. Retapping the focused field selects it again. Keep numeric/decimal keyboards and full stored precision. Only a stationary tap opens editing; swipes and scrolling must not focus a field or change its value.

## Conversation controls

Opening or returning to Chat shows the end of the latest reply. Scrolling up keeps the same passage in view while Chat stays open. An older notification opens its specific reply.

Sending a message clears only that submitted draft. Keep the composer and file picker enabled while replies run. Each message has quiet 44px Stop/Edit touch targets with small line icons; queue state and stopped state are concise labels. Keep the original bubble and attachment nodes mounted when status changes. One character follows the active reply, or the latest completed reply when idle.

Editing stops unfinished work before loading that message into the composer. Preserve an existing draft and restore it after sending or cancelling the edit. Edits to a completed message are explicit corrections with the original saved result in context. Stopping never claims to undo an already committed record. Notification permission is requested from sending or the Account notification control, never as a launch popup. Reply notifications contain no health details.

Chat photos open in a compact image overlay over the unchanged conversation, with soft corners and an always-visible circular X. Use the shared dialog backdrop/Escape dismissal and preserve the reading position and unsent draft. Photo taps must never navigate the WebView to the attachment URL.

## Cardio (development only)

Keep Cardio out of the public tabs and Today, including Watch snapshots. Old Cardio links open Today. The disposable running fixture enables the page with `data-cardio-page` on the HTML root. The following design applies when enabled.

Automatic running reviews use a quiet status row opening the shared compact overlay.
The explanation is an actual saved decision, not generic coaching copy. Applied
changes also appear as assistant-only chat updates: no invented user message or Edit
message control. Keep the composer, reading position, character and draft intact.
The program menu can pause automatic adjustments separately from pausing the program.

Running has its own main navigation icon, plans, schedule, history and progression. Keep it out of Train and out of lifting program calculations. Today shows a run below the lifting entry on days with a scheduled or recorded run. Both use the same light row layout; Cardio uses a shoe outline. Rest days do not add a running row. A running plan never changes lifting completion, volume, rest timers or schedule. Reuse shared theme tokens, compact overlays and input behavior.

Cardio prescriptions lead with the actual running target and effort, such as “Run 2 mi” with “9:45–10:15 min/mi,” shared by Today, the Cardio home, schedule and preview. Repeated run/walk sessions show the run target, repeat count and walking break. Full intervals, warm-up and cooldown stay under Details. Never present total time including walks as continuous running, collapse mixed intervals into a continuous target, or invent a numeric pace from an aggregate run/walk recording.

Cardio distance and pace use the existing account unit setting: mi/min/mi or km/min/km. One shared pace formatter serves Today, Cardio, schedules and details. Learning requires explicit run-only feedback; pace evidence stays under Details. No fixed starting pace or extra onboarding is required.

Cardio starts with a beginner 5K run/walk program, three days a week, only for an account with no running-program history. Existing, paused, inactive and deleted programs must not be overwritten or resurrected. Goals, starting ability, run days and custom sessions are changed through the agent conversation; no goal wizard or setup forms. Adjust in chat focuses the composer with the running program in context, preserving any existing draft, attachments or edit. Keep manual logs, reviews, scheduling, pause/resume and previews available. The home screen connects the requested starting run or confirmed ability to the current stage and next few actual prescriptions. Keep the long-term goal separate below the route so milestones cannot be mistaken for consecutive runs. Repeat-and-build programs show the comfortable-run count and next small increase; the rule opens a compact factual overlay. A paused program still previews its next runs, with one Paused label and Resume action. Keep the full program visible above the quieter weekly calendar and recent runs. A next-run surface has a visible View run action; milestone nodes open the shared compact overlay. Show measured growth only from completed, explicitly continuous, pain-free recordings in the current program. Its thin bar compares the best recorded continuous distance/time to the goal; a starting ability is never marked as an achieved milestone. Do not use scheduled session counts as growth. Existing programs use the same route, retaining their original sessions. Shared overlays, dismissal and history remain intact.
