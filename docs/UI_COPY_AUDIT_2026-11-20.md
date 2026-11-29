# Interface copy audit — November 20, 2026

User requirement: no filler. Titles, labels, actions and visual structure carry the meaning. No coaching captions, slogans, conversational pitches or redundant instructions.

Reviewed all active web modules, startup/sign-in screens and the chat persona prompt. Removed redundant copy from rep ranges, progression offers, program creation/activation, branch editing/selection, supersets, template updates/deletion, calendar, meal planning, pantry counts, delivery, daily totals, account-key setup and empty chat. Removed obsolete hint styles/containers where applicable.

Replaced meaningful information with labels rather than paragraphs:

- Progression: direction, affected sets, proposed weight/reps, Apply/Dismiss.
- RPE: score and reps left on each option.
- Programs: Restart at workout 1, reset weekday/interval, next reset date, cycle target.
- Volume: completed/planned values; counting rules in a closed disclosure.
- Meals: Meals, Pantry quantities, Delivery availability, Review meal plan, Approve meal plan.
- Daily intake: Edit today's totals and Replace totals.

Preserved user content, recipe instructions, chart units, accessible labels, actionable errors, sync status and actual source methodology. Dataset population/limitations remain in the strength-comparison disclosure; controls do not claim unsupported standards. The new no-filler rule is in `DESIGN.md` and the in-app conversation prompt. No account records were changed.

Verification: Chromium/WebKit progression, reset scheduling, branching, set tools, volume, strength comparison and calendar flows. Both themes and 320/393px layouts reviewed. Native iPhone 17 Pro rep-range keyboard/save/reopen test passed (`/tmp/sunday-copy-native.xcresult`). Twelve chat tests passed. Existing assertions were updated for the revised labels and the nested counting-rules disclosure.

Release: web shell v196. This update uses the existing iPhone app; it does not require another native build. Update, November 29: native rest notifications shipped in verified TestFlight 0.3.1 (8) and remain included in 0.4.0 (9).
