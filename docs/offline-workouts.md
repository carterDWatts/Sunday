# Workout durability and sync

The active workout and pending save are stored under account-specific localStorage keys. Starts get a client UUID before rendering; saves use stable request IDs. Finishes/discards enter an immutable account-specific outbox before the editor closes. A lost response is replayed with the same request ID; the server applies the complete snapshot transactionally. A pending save is replayed before an end operation so the server can validate its acknowledged revision. Cross-device revision conflicts preserve the device copy and show a retry message, rather than overwriting another session.

The installed service worker caches only the application shell. API responses are never in the shared HTTP cache. An account snapshot and exercise catalogue are held in app storage for offline reads. Offline recovery prefers the locally saved active workout, including sessions whose initial online save was already acknowledged. API 401/403 never fall back to cached login. Signing out clears the account snapshot. Workout outboxes remain scoped to their original account.

A reconnect event, app reopen, manual retry or a backoff retry flushes terminal operations. Retries stop when the account changes. Workouts from an old program period keep their association for reporting but do not advance the new period. Only actual finished sets count as completed volume; setup completion marks do not invent sets.

Native LiveActivityIntent runs in the main app process. It stores stable set IDs and pending actions in UserDefaults; the WebView acknowledges those actions only after applying them to its local workout. A copied new set gets a new ID, so insertions/deletions cannot redirect a lock-screen action. The native activity never finishes an entire workout implicitly.

Offline writing currently covers workouts. Chat and food changes still need a connection. Offline launch requires a previous online load of the account and cached app shell. Sync resumes when the app can run and connect; it is not a background network service after force-quitting iOS.

## Optional template changes after finishing

Workouts snapshot their starting template revision and structure. Update template & values saves the new structure and completed set values together. Update values only keeps the original structure and saves values for matching sets. Keep template as is leaves the saved template unchanged. Dismissing the sheet leaves a review entry in Train. Effort is labeled RPE and stays with actual completed sets; it never becomes a template default.

The account-scoped template choice persists separately from the immutable workout outbox. Accepted updates wait until the workout has synced, then replay with a stable request ID. Reopening also retries a template choice when its workout has already left the outbox. Both updates use completed workout history, including corrections. Skipped sets keep their template defaults. New unfinished sets have no saved weights or reps. A one-off exercise swap stays in history and preserves the original exercise in the template. The starting template revision must still match; deletion or edits elsewhere keep the workout and leave a review notice instead of overwriting or recreating the template.

Validated in Chromium and WebKit (accept/decline, RPE-only finish, dismissed choice recovery, offline acceptance, cross-device conflict, lost update acknowledgement), 243 backend tests, and iPhone 17 Pro Simulator cold offline finish/update/reopen/reconnect.
