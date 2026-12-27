import XCTest

final class ChatFlowUITests: XCTestCase {
    @MainActor func testBunnyReadAccess() {
        continueAfterFailure = false
        let app = XCUIApplication()
        let fixture = "bunny-" + UUID().uuidString.lowercased()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18799/__test/start?theme=evil-winter&test=" + fixture
        app.launch()
        XCTAssertTrue(app.webViews.textViews.firstMatch.waitForExistence(timeout: 30), app.debugDescription)
        func tap(_ label: String) {
            let button = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", label)).firstMatch
            XCTAssertTrue(button.waitForExistence(timeout: 15), label + " " + app.debugDescription)
            button.tap()
        }
        tap("Account")
        tap("Bunny Man")
        tap("Create read-only key")
        XCTAssertTrue(app.buttons["Copy key"].waitForExistence(timeout: 5))
        tap("Close")
        tap("Bunny Man")
        tap("Revoke access")
        tap("Bunny Man")
        XCTAssertTrue(app.buttons["Create read-only key"].waitForExistence(timeout: 5))
    }

    @MainActor func testConnectBodySpecAndImportLatestScan() {
        continueAfterFailure = false
        let app = XCUIApplication()
        let system = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18851/__test/start?theme=evil-winter"
        app.launch()
        let composer = app.webViews.textViews.firstMatch
        XCTAssertTrue(composer.waitForExistence(timeout: 20))
        composer.tap()
        composer.typeText("Can you import my new body scan?")
        app.buttons["Send message"].tap()
        let allow = system.buttons["Allow"]
        if allow.waitForExistence(timeout: 2) { allow.tap() }
        let connect = app.buttons["Connect BodySpec"]
        XCTAssertTrue(connect.waitForExistence(timeout: 10))
        connect.tap()
        let approve = system.buttons["Continue"]
        if approve.waitForExistence(timeout: 3) { approve.tap() }
        let link = app.links["Allow fixture scan access"]
        XCTAssertTrue(link.waitForExistence(timeout: 15), app.debugDescription)
        link.tap()
        let importScan = app.buttons["Import latest scan"]
        XCTAssertTrue(importScan.waitForExistence(timeout: 15), app.debugDescription)
        importScan.tap()
        XCTAssertTrue(app.staticTexts["Imported your 2026-11-14 BodySpec scan."].waitForExistence(timeout: 15))
        composer.tap()
        composer.typeText("What was my left leg lean mass?")
        app.buttons["Send message"].tap()
        XCTAssertTrue(app.staticTexts["Left leg lean mass was 7.12345 kg."].waitForExistence(timeout: 15))
    }

    @MainActor func testBodyChartsAndOriginalReport() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18851/__test/start?body=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Stats"].waitForExistence(timeout: 20))
        app.buttons["Stats"].tap()
        app.buttons["Body"].tap()
        let records = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Scan records")).firstMatch
        XCTAssertTrue(records.waitForExistence(timeout: 10), app.debugDescription)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Compact body trends"
        shot.lifetime = .keepAlways
        add(shot)
        let edit = app.buttons["Edit charts"]
        XCTAssertTrue(edit.waitForExistence(timeout: 12), app.debugDescription)
        edit.tap()
        let choices = ["Left arm lean mass", "Torso lean mass", "Torso fat mass", "Torso body fat %"]
        for label in choices {
            let choice = app.switches[label]
            XCTAssertTrue(choice.waitForExistence(timeout: 5), app.debugDescription)
            XCTAssertTrue(choice.isHittable, label)
            choice.tap()
        }
        let pickerShot = XCTAttachment(screenshot: app.screenshot())
        pickerShot.name = "Body chart picker"
        pickerShot.lifetime = .keepAlways
        add(pickerShot)
        app.buttons["Done"].tap()
        for label in choices {
            let selected = app.images.matching(NSPredicate(format: "label BEGINSWITH %@", label)).firstMatch
            XCTAssertTrue(selected.waitForExistence(timeout: 5), label)
        }
        XCTAssertFalse(app.images.matching(NSPredicate(format: "label BEGINSWITH %@", "Right arm lean mass")).firstMatch.exists)
        records.tap()
        let scan = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Sat, Nov 14, 2026")).firstMatch
        XCTAssertTrue(scan.waitForExistence(timeout: 5), app.debugDescription)
        scan.tap()
        let report = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Original report")).firstMatch
        report.tap()
        XCTAssertTrue(app.buttons["Next page"].waitForExistence(timeout: 5))
        app.buttons["Next page"].tap()
        XCTAssertTrue(app.images["Scan report, page 2"].waitForExistence(timeout: 5))
        app.buttons["Close"].tap()
        XCTAssertTrue(report.isHittable)
    }

    @MainActor func testChatLayoutOnLaunchAndResume() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18768/__test/start?theme=\(theme)&history=long"
            app.launch()
            let input = app.webViews.textViews.firstMatch
            let tabs = app.buttons["Today"]
            let header = app.links["Sunday"]
            XCTAssertTrue(input.waitForExistence(timeout: 20))
            XCTAssertTrue(header.isHittable)
            XCTAssertGreaterThan(tabs.frame.midY, app.frame.maxY - 110)
            let tabY = tabs.frame.midY
            let inputY = input.frame.midY
            input.tap()
            XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
            input.typeText("Keep this draft")
            XCUIDevice.shared.press(.home)
            app.activate()
            XCTAssertTrue(tabs.waitForExistence(timeout: 5))
            XCTAssertTrue(header.isHittable)
            XCTAssertEqual(tabs.frame.midY, tabY, accuracy: 2)
            XCTAssertEqual(input.frame.midY, inputY, accuracy: 2)
            XCTAssertEqual(input.value as? String, "Keep this draft")
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Resumed chat \(theme)"
            shot.lifetime = .keepAlways
            add(shot)
            app.terminate()
        }
    }

    @MainActor func testChatOpensAtEndOfLatestReply() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18768/__test/start?history=scroll"
        app.launch()
        let end = app.staticTexts["End of the latest reply."]
        let jump = app.buttons["Scroll to latest message"]
        let composer = app.webViews.textViews.firstMatch
        XCTAssertTrue(composer.waitForExistence(timeout: 20))
        func verifyEnd() {
            XCTAssertTrue(end.waitForExistence(timeout: 5))
            XCTAssertTrue(end.isHittable)
            XCTAssertLessThan(end.frame.maxY, composer.frame.minY)
            XCTAssertFalse(jump.isHittable)
        }
        func readOlderText() {
            let web = app.webViews.firstMatch
            let start = web.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.3))
            let finish = web.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.7))
            start.press(forDuration: 0.1, thenDragTo: finish)
            XCTAssertTrue(jump.waitForExistence(timeout: 5))
            XCTAssertTrue(jump.isHittable)
        }
        verifyEnd()
        readOlderText()
        app.buttons["Today"].tap()
        app.buttons["Chat"].tap()
        verifyEnd()
        readOlderText()
        XCUIDevice.shared.press(.home)
        app.activate()
        verifyEnd()
    }

    @MainActor func testPhotoOverlayDismissal() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18800/__test/start?theme=\(theme)&test=native-photos-\(theme)"
            app.launch()
            let input = app.webViews.textViews.firstMatch
            XCTAssertTrue(input.waitForExistence(timeout: 20))
            input.tap(); XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5)); input.typeText("Keep my draft")
            app.buttons["Hide keyboard"].tap()
            let photo = app.buttons["Open attached photo"].firstMatch
            XCTAssertTrue(photo.waitForExistence(timeout: 5))
            photo.tap()
            let close = app.buttons["Close photo"]
            XCTAssertTrue(close.waitForExistence(timeout: 5))
            let shot = XCTAttachment(screenshot: app.screenshot()); shot.name = "Photo overlay \(theme)"; shot.lifetime = .keepAlways; add(shot)
            close.tap()
            XCTAssertTrue(close.waitForNonExistence(timeout: 5))
            XCTAssertEqual(input.value as? String, "Keep my draft")
            XCTAssertTrue(photo.isHittable)
            photo.tap(); XCTAssertTrue(close.waitForExistence(timeout: 5))
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.5)).tap()
            XCTAssertTrue(close.waitForNonExistence(timeout: 5))
            XCTAssertTrue(photo.isHittable)
            XCTAssertEqual(input.value as? String, "Keep my draft")
            app.terminate()
        }
    }

    @MainActor func testQueueStopEditAndBackgroundReply() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18800/__test/start?theme=evil-winter&test=native-queue"
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        let suffix = UUID().uuidString.prefix(6)
        func send(_ text: String) {
            input.tap(); XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5)); input.typeText(text)
            app.buttons["Send message"].tap()
            let allow = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow"]
            if allow.waitForExistence(timeout: 2) { allow.tap() }
        }
        send("Hold native \(suffix)")
        XCTAssertTrue(app.buttons["Stop reply"].firstMatch.waitForExistence(timeout: 5))
        XCTAssertFalse(app.staticTexts["Queued"].exists)
        XCTAssertTrue(app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH %@", "Sunday is thinking")).firstMatch.waitForExistence(timeout: 5), app.debugDescription)
        XCTAssertTrue(app.buttons["Send message"].isEnabled)
        send("Hold queued \(suffix)")
        XCTAssertTrue(app.staticTexts["Queued"].waitForExistence(timeout: 5))
        app.buttons.matching(identifier: "Edit message").allElementsBoundByIndex.last!.tap()
        XCTAssertTrue(app.staticTexts["Editing message"].waitForExistence(timeout: 5))
        XCTAssertEqual(input.value as? String, "Hold queued \(suffix)")
        // Tap/Edit selects the message for replacement, then resends independently.
        input.typeText("Background edited \(suffix)")
        app.buttons["Send message"].tap()
        app.buttons["Stop reply"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Stopped"].firstMatch.waitForExistence(timeout: 5))
        XCUIDevice.shared.press(.home)
        Thread.sleep(forTimeInterval: 7)
        app.activate()
        XCTAssertTrue(app.staticTexts["Reply: Background edited \(suffix)"].waitForExistence(timeout: 15), app.debugDescription)
        input.tap(); input.typeText("Unsent draft")
        XCUIDevice.shared.press(.home); app.activate()
        XCTAssertEqual(input.value as? String, "Unsent draft")
        let shot = XCTAttachment(screenshot: app.screenshot()); shot.name = "Chat queue and background reply"; shot.lifetime = .keepAlways; add(shot)
    }

    @MainActor func testFailedMessageShowsReasonAndCanRetry() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18800/__test/start?theme=sunday&test=native-trace"
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        let message = "Timeout once " + UUID().uuidString.prefix(6)
        input.tap()
        input.typeText(String(message))
        app.buttons["Send message"].tap()
        let allow = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow"]
        if allow.waitForExistence(timeout: 2) { allow.tap() }
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", "Sunday timed out")).firstMatch.waitForExistence(timeout: 15))
        app.descendants(matching: .any).matching(identifier: "Details").firstMatch.tap()
        XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", "Attempt 1")).firstMatch.waitForExistence(timeout: 5))
        app.buttons["Retry"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Reply: " + message].waitForExistence(timeout: 15))
        XCTAssertFalse(app.buttons["Retry"].exists)
    }

    @MainActor func testReplySurvivesAppTermination() async throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18800/__test/start?theme=sunday&test=native-terminated"
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        let message = "Hold until closed \(UUID().uuidString.prefix(6))"
        input.tap(); XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5)); input.typeText(message); app.buttons["Send message"].tap()
        let allow = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow"]
        if allow.waitForExistence(timeout: 2) { allow.tap() }
        XCTAssertTrue(app.buttons["Stop reply"].firstMatch.waitForExistence(timeout: 5))
        XCTAssertTrue(app.staticTexts["Sending…"].waitForNonExistence(timeout: 10))
        app.terminate()
        var release = URLComponents(string: "http://127.0.0.1:18800/__test/release")!
        release.queryItems = [
            URLQueryItem(name: "fixture", value: "native-terminated"),
            URLQueryItem(name: "message", value: message)
        ]
        let (_, response) = try await URLSession.shared.data(from: XCTUnwrap(release.url))
        XCTAssertEqual((response as? HTTPURLResponse)?.statusCode, 200)
        app.launch()
        XCTAssertTrue(app.staticTexts["Reply: \(message)"].waitForExistence(timeout: 20),app.debugDescription)
        let shot = XCTAttachment(screenshot: app.screenshot()); shot.name = "Reply persisted while app terminated"; shot.lifetime = .keepAlways; add(shot)
    }
    @MainActor func testPushNotificationOpensItsReply() {
        verifyNotificationOpen(terminateBeforeReply: false)
    }

    @MainActor func testPushNotificationOpensItsReplyAfterTermination() {
        verifyNotificationOpen(terminateBeforeReply: true)
    }

    @MainActor func testDeliveredReplyWhenWebViewCannotOpen() {
        verifyNotificationOpen(terminateBeforeReply: true, blockPage: true)
    }

    @MainActor private func verifyNotificationOpen(terminateBeforeReply: Bool, blockPage: Bool = false) {
        continueAfterFailure = false
        let app = XCUIApplication()
        let fixture = (blockPage ? "shell-offline-" : "push-") + UUID().uuidString.prefix(8)
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18800/__test/start?theme=evil-winter&test=\(fixture)"
        if terminateBeforeReply { app.launchEnvironment["SUNDAY_TEST_PERSIST_URL"] = "1" }
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        let prefix = terminateBeforeReply ? "Background terminated push offline" : "Background push offline"
        let tabs = app.buttons["Today"]
        let restingTabY = tabs.frame.midY
        XCTAssertGreaterThan(restingTabY, app.frame.maxY - 110)
        let message = "\(prefix) \(UUID().uuidString.prefix(6))"
        input.tap(); XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5)); input.typeText(message)
        app.buttons["Send message"].tap()
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let allow = springboard.buttons["Allow"]
        if allow.waitForExistence(timeout: 2) { allow.tap() }
        XCTAssertTrue(app.staticTexts["Sending…"].waitForNonExistence(timeout: 10))
        XCUIDevice.shared.press(.home)
        if terminateBeforeReply { app.terminate() }
        let notification = springboard.staticTexts["Your reply is ready."].firstMatch
        XCTAssertTrue(notification.waitForExistence(timeout: 20), springboard.debugDescription)
        let shot = XCTAttachment(screenshot: springboard.screenshot()); shot.name = "APNs reply notification outside Sunday"; shot.lifetime = .keepAlways; add(shot)
        notification.tap()
        XCTAssertTrue(app.wait(for: .runningForeground, timeout: 10))
        if blockPage {
            let close = app.buttons["Close reply"]
            XCTAssertTrue(close.waitForExistence(timeout: 8), app.debugDescription)
            let text = app.textViews.firstMatch.value as? String
            XCTAssertTrue(text?.contains("Reply: \(message)") == true)
            XCTAssertTrue(text?.hasSuffix("End of the cached reply.") == true)
            close.tap()
            XCTAssertFalse(close.exists)
            return
        }
        XCTAssertTrue(app.staticTexts["Reply: \(message)"].waitForExistence(timeout: 10), app.debugDescription)
        if terminateBeforeReply {
            XCTAssertTrue(app.staticTexts["End of the cached reply."].exists, app.debugDescription)
        }
        XCTAssertTrue(tabs.waitForExistence(timeout: 5))
        XCTAssertEqual(tabs.frame.midY, restingTabY, accuracy: 2)
        XCTAssertTrue(app.links["Sunday"].isHittable)
        let layout = XCTAttachment(screenshot: app.screenshot())
        layout.name = "Opened reply in full-height chat"
        layout.lifetime = .keepAlways
        add(layout)
    }

}
