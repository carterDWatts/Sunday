# Sunday for iPhone

The active app hosts the established Sunday web interface and adds native voice, photos, workout Live Activities and rest alerts. The inactive SwiftUI redesign and its tests are excluded from `project.yml`.

## Configuration and build

Install Xcode and XcodeGen. Copy `Signing.local.xcconfig.example` to `Signing.local.xcconfig`, then set the service origin, host and your signing team. The local file is ignored by Git. The public default connects to localhost for development; physical-device and release builds need a reachable service.

```sh
xcodegen generate --spec ios/project.yml
xcodebuild -project ios/Sunday.xcodeproj -scheme Sunday -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
```

The Xcode project is generated and ignored. Re-generate it after editing `project.yml`. The public bundle identifier is `com.carterwatts.sunday`; use identifiers registered to your own team for separately signed copies. Source version: 0.3.1 (8). Every TestFlight upload needs a new build number.

For tests, select an available iPhone simulator and run the Sunday scheme. UI tests use local disposable fixture servers whose URLs appear in their launch setup. Voice recording/character-audio tests skip when optional local WAV fixtures are absent. No microphone recordings are published.

## Release configuration

Set `SUNDAY_ORIGIN` and `SUNDAY_HOST` before archiving, and keep export options and signing credentials local. `Configuration.xcconfig` includes the ignored override file. The app validates login callbacks against the exact configured origin.

For distribution, run `python3 scripts/archive_ios.py` from a clean `main` matching `origin/main`. It exports committed source, builds and verifies the signed archive, and embeds `SundaySourceRevision` in the app and widget. Private signing configuration is copied separately. The archive and release record are written under `runtime/ios-releases/`. Upload that verified archive, confirm processing in App Store Connect, and record the build and commit together. Do not label a build deployed merely because archiving or tests succeeded.

Rest completion plays a bundled chime in the foreground and schedules a local notification outside the app when permission is granted. Timer changes, skip, undo and workout completion/discard update or cancel the notification. Minimizing the workout keeps its timer active.
