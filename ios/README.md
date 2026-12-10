# Sunday for iPhone

The active app hosts the established Sunday web interface and adds native voice, photos, workout Live Activities and rest alerts. The inactive SwiftUI redesign and its tests are excluded from `project.yml`.

## Configuration and build

Install Xcode and XcodeGen. Copy `Signing.local.xcconfig.example` to `Signing.local.xcconfig`, then set the service origin, host and your signing team. The local file is ignored by Git. The public default connects to localhost for development; physical-device and release builds need a reachable service.

```sh
xcodegen generate --spec ios/project.yml
xcodebuild -project ios/Sunday.xcodeproj -scheme Sunday -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
```

The Xcode project is generated and ignored. Re-generate it after editing `project.yml`. The public bundle identifier is `com.carterwatts.sunday`; use identifiers registered to your own team for separately signed copies. The source version and build are defined in `project.yml`. Every TestFlight upload needs a new build number.

For tests, select an available iPhone simulator and run the Sunday scheme. UI tests use local disposable fixture servers whose URLs appear in their launch setup. Voice recording/character-audio tests skip when optional local WAV fixtures are absent. No microphone recordings are published.

## Release configuration

Set `SUNDAY_ORIGIN` and `SUNDAY_HOST` before archiving, and keep export options and signing credentials local. `Configuration.xcconfig` includes the ignored override file. The app validates login callbacks against the exact configured origin.

For distribution, run `python3 scripts/archive_ios.py` from a clean `main` matching `origin/main`. It exports committed source, builds and verifies the signed archive, and embeds `SundaySourceRevision` in the app and widget. Private signing configuration is copied separately. The archive and release record are written under `runtime/ios-releases/`. Upload that verified archive, confirm processing in App Store Connect, and record the build and commit together. Do not label a build deployed merely because archiving or tests succeeded.

Rest completion plays a bundled chime in the foreground and schedules a local notification outside the app when permission is granted. Timer changes, skip, undo and workout completion/discard update or cancel the notification. Minimizing the workout keeps its timer active.

## Chat replies — 0.4.0 (9)

The server owns the durable chat queue. Backgrounding or terminating the app does not cancel accepted messages. Optional APNs alerts display “Your reply is ready.” The iPhone reads the delivered reply using its local session cookie. Short encrypted replies fit directly in the push. For larger replies, the notification service downloads the envelope before presenting the alert. Older clients and unsuccessful deliveries can still open the turn by ID. Account → Notifications controls chat alerts; iOS notification permission also applies. Foreground alerts are suppressed. Logout revokes that session’s device registration.

Release the isolated adapter with `SUNDAY_DEPLOY_ROOT=/path/to/repository python3 deploy_chat.py`, then the web service with `deploy.py`, both from the same clean published main commit. Configure the APNs key path, key ID and team in the private runtime environment. Keep the `.p8` outside Git. Archive with `scripts/archive_ios.py`; distribution signing must include the production `aps-environment` entitlement.

Synthetic chat UI fixture: `python3 tests/chat_flow_server.py --port 18800`. `ChatFlowUITests` exercises stop/edit/queue, background/terminated reply recovery, and notification opening. The notification test requires APNs credentials in the fixture environment and an APNs-capable simulator with permission granted. No production account records are used. Browser flows use port 18799 and run via `node tests/test_chat_queue_browser.cjs` with Playwright installed.

The terminated-notification test also sets `SUNDAY_TEST_PERSIST_URL=1`. Debug
simulator builds retain that loopback fixture URL for two minutes because a
SpringBoard launch does not receive XCTest's environment. Other fixture launches
clear the override. This path is excluded from device and Release builds. Run the
fixture with its Python environment's HTTP/2 and cryptography dependencies intact;
do not resolve the virtual environment's Python symlink to the system interpreter.

## Strava imports — 0.5.0 (11)

Account → Strava shows the personal connection, imported runs and manual catch-up. The server imports new and updated runs while the app is closed, with deletion reconciliation and rate-limit recovery. See [connection setup](../docs/STRAVA.md). The established web interface and native wrapper remain in use.

## Paired Apple Watch check

Boot a paired iPhone and Apple Watch simulator. Run `python3 tests/serve_native_preview.py` from the repository root. Generate the project with `xcodegen generate --spec ios/project.yml`, then build the Sunday scheme for the iPhone. Install Sunday.app on the iPhone and its embedded Watch/SundayWatch.app on the Watch.

Launch the iPhone app with the following environment. Use a fresh case name for each run to start with three untouched sets.

```sh
SIMCTL_CHILD_SUNDAY_TEST_URL="http://127.0.0.1:18769/__test/start?case=$(uuidgen)&watch=1&active=1&theme=sunday" xcrun simctl launch --terminate-running-process "$PHONE_UDID" com.carterwatts.sunday
xcodebuild -project ios/Sunday.xcodeproj -scheme SundayWatch -destination "id=$WATCH_UDID" -parallel-testing-enabled NO -only-testing:SundayWatchUITests/PairedWatchTests/testPairedWorkoutAndToday test
```

Use `theme=evil-winter` to check Sunday Night. The paired test completes a set, adjusts and skips rest, and opens food entry from Today. The iPhone SundayTests suite checks stale actions, sign-out, and repeat delivery of a reviewed food entry. Keep the same local fixture running for the food delivery test.

For the disconnected flow, launch the phone with a fresh case and `watch=library`. Open the Watch app and wait for the three templates to appear in Lifting. Run `testStartAndFinishAwayFromPhone` on the Watch scheme. It disables the simulated connection, starts and logs a workout, checks recovery after a relaunch, finishes, and reconnects. The account’s history should gain one workout with one completed set. Use `watch=alert` with `testRestNotificationAfterLeavingWatchWorkout` to exercise the short rest notification on the Watch face. Allow notifications when prompted.

The simulator verifies notification delivery. Physical haptic feel requires an Apple Watch. Saved templates, active lifting, set edits and timers work away from the phone after the initial account and template sync. Today and food delivery continue to use the paired phone. If each device starts a different workout while apart, the Watch retains its changes until the active phone workout ends.

Use `watch=layout` for the long template and movement names in `testLongNamesAndSetLayout`. Sync the fixture to the Watch before running the test. The flow opens a template preview, starts a workout, edits its current set and adjusts its rest timer. Check it on a 40 mm Watch as well as a larger size.

The Watch face and Smart Stack offer **Today’s nutrition**. Each size shows logged calories and protein alongside the effective targets for that date. Rectangular and circular faces include thin progress bars. The paired phone sends changes immediately. The widget also requests a periodic refresh directly from Sunday with a read-only key stored in the shared Watch Keychain. That key expires with the phone login. Offline, the widget keeps the last available totals for the same day. Opening the widget selects Today. The timeline expires at midnight in the account’s time zone.
