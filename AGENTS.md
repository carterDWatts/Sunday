# Development and releases

- `main` is the source of truth. Develop on branches; merge tested changes before releasing.
- Commit tested, cohesive changes during development. Keep independent backend, interface and release changes in separate reviewable commits; do not accumulate an entire feature and unrelated fixes into one release-sized commit.
- Never deploy loose working files or use ad hoc rsync as a release. Server and iPhone releases must come from the same identified commit on `origin/main`.
- Use `deploy.py` and `scripts/archive_ios.py`. They reject dirty, unpublished or non-main source, export committed files, and record the revision.
- Verify served web files and container source hashes after deployment. Verify the iPhone archive's `SundaySourceRevision`, version and build number, then confirm upload and Apple processing before claiming it is available.
- An upload, archive, successful test, and deployed release are distinct states. Report any mismatch or blocked release explicitly. Never call synchronization complete while either release is unverified.
- Keep credentials, account records, imports, recordings, signing settings and private deployment metadata outside Git. Preserve them during releases and keep a rollback copy before changing production.
- Preserve the established web UI and character design. Read `docs/DESIGN.md` before interface changes. The inactive native redesign stays excluded.

# Cross-machine development

- The Mac coordinates integration and releases because it owns Xcode, iOS testing, signing and uploads. Linux can develop and test server/web changes, but those changes also need the applicable Mac/iOS checks before a coordinated release.
- Keep server work on named branches, commit cohesive changes and push branches to origin for handoff. Include the base revision, changed behavior and tests; do not leave the only copy of completed work in an unpublished server worktree.
- Before integration, compare all participating worktrees and preserve uncommitted or unpublished work. Never reset, overwrite or delete another checkout to make its revision match.
- Bring tested work into main, then release both server and iPhone from the same published revision. Retained feature branches are historical work, not independent deployment sources.

# Health data access

- Fix missing agent context by retrieving existing records. Keep daily measurements and DXA scans as independent source records; never create implicit scan/day pairings, calibrations or combined measurements. Do not invent relationships to compensate for inaccessible history.

# In-app agent ownership

- Fix the agent's context, actions and verification when an in-app conversation fails. Turn failed conversations into tests with synthetic records in disposable stores.
- Do not repair or personalize the user's live programs, records or chat as part of a code fix. The in-app agent owns those changes through the user's conversation. Direct intervention requires an explicit request.
- Live-model evaluations may use the configured model connection, but must send only synthetic context and apply responses only to disposable test stores. Never point an evaluation at a live account database.
