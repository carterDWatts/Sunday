# Native port acceptance map — 0.2.0 (5)

**Reverted at the user's request on November 19, 2026.** The visual redesign was rejected. Version 0.2.1 (6) restores the established web interface and prior voice container. Native sources and their tests are excluded from the active project; this document is historical evidence only, not the current app specification. Do not resume this port without a new user request.

The release root is SwiftUI. No WKWebView renders application screens. The previous controller, WebView, and browser voice bridge are excluded from the app target. WebKit remains only for one-time session-cookie recovery. Existing server APIs and account records remain canonical; no historical-data migration is performed.

## Surface coverage

| Surface | Native implementation |
| --- | --- |
| Chat | Durable sends and drafts, photos/camera/PDF attachments, inline recipe/variation references, workout receipts, reviewed changes, shopping sharing, voice and animated characters |
| Today | Planned food swipes, recipe variants, leftovers, scheduled workout, daily targets and selectable progress charts |
| Train | Folder ordering and drag/drop, template lifecycle and drafts, searchable movement catalogue, custom keypad, live sets/rest/progression, finish/discard and resume |
| Programs | Flexible sequences, arbitrary reset periods and anchors, joining mid-period, day cycles, weekly schedules, activation and calendar windows |
| Stats | Nutrition/body/strength charts, unit labels, point selection, measurements, workout history and calendar |
| Account | Food log, recipes/pantry, body goals, global units and theme, profile, targets, agent connection and native authentication |

## Shared rules

Account-isolated protected caches; idempotent mutation IDs; revision conflicts preserved for review; no retry with a fresh mutation ID. Only explicit Finish creates completed workout history. Set checks cannot change adjacent fields. Pending chat stays visible. Rest timers use absolute deadlines and stable row IDs. Native sheets share styling and outside-tap dismissal. Button labels use their full layout as the hit area. Imperial/metric is account-wide.

## Verification, November 19, 2026

- 220 Python backend tests passed using disposable databases.
- 24 native unit/HTTP/audio tests passed, including actual recorded speech recognition, generated audio decoding, and fractional server timestamps for the elapsed workout clock. Simulated voice UI controls are tested separately.
- All 18 native UI flows passed across the full regression run and focused verification. The full run passed 17/18; the daily-totals test was then corrected to select existing text before replacement. The focused run passed that flow, set-check permutations/elapsed time, and workout relaunch recovery, plus all 24 unit tests.
- Visually reviewed captured screens in both themes, including chat, movement selection, charts, daily totals, and inline workout rest timers. Fixed shared button hit areas, movement-picker labels, form/list theme consistency, program activation access, and the elapsed-clock timestamp parser during verification.
- Device archive built successfully for iOS 17+, version 0.2.0 (5), passed local signature verification, and completed App Store Connect validation. Apple reported only the future April 2027 SDK requirement; no blocking validation errors.
- Xcode Organizer confirmed upload of 0.2.0 (5) to App Store Connect at 10:42 AM on November 19. The only upload warning was the same future SDK requirement. TestFlight processing/availability has not been independently verified; the App Store Connect browser session requires sign-in.
- Read-only SHA-256 comparison confirmed deployed `web.py`, `chat.py`, `training.py`, `programs.py`, `grocery.py`, and `voice.py` match the contract tested locally.
- No production account or workout records were modified. UI tests use unique synthetic accounts on localhost:18769.

Native tests: `SundayTests/NativeDomainTests.swift`, `SundayTests/NativeAPITests.swift`, and `SundayUITests/NativeUITests.swift`. Fixture: `../tests/serve_native_preview.py`. Xcode result bundles: `/tmp/sunday-native-final.xcresult` and `/tmp/sunday-native-verification.xcresult`; prior complete pass: `/tmp/sunday-native-full.xcresult`. Backend log: `/tmp/sunday-native-backend-tests.log`. Final screenshot attachments: `/tmp/native-verification-attachments`.

## Practical limits

The service still requires its existing network/Tailscale connection. Unfinished workout state survives app relaunch and can be edited locally; saves retry once connected. Browser-only unsynced drafts are not migrated. Background rest notifications and a share extension are not implemented. Physical microphone/Bluetooth behavior remains an iPhone check; connected physical devices were unavailable during this run. Automated passes reduce regression risk and do not guarantee every device interaction.
