import XCTest
import UIKit
final class SundayUITests: XCTestCase {
    @MainActor
    func testNavigationWithoutCardio() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18768/__test/start?test=tabs-" + UUID().uuidString.lowercased()
        app.launch()
        XCTAssertTrue(app.webViews.textViews.firstMatch.waitForExistence(timeout: 30))
        for label in ["Today", "Train", "Stats", "Chat"] {
            XCTAssertTrue(app.buttons[label].waitForExistence(timeout: 5))
            XCTAssertFalse(app.buttons["Cardio"].exists)
            app.buttons[label].tap()
        }
        XCTAssertTrue(app.webViews.textViews.firstMatch.waitForExistence(timeout: 5))
    }

    @MainActor
    func testVoicePanelAndStop() {
        continueAfterFailure = false
        let app=XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"]="http://127.0.0.1:18768/__test/start?theme=evil-winter"
        app.launchEnvironment["SUNDAY_VOICE_UI_TEST"]="1"
        app.launch()
        let start=app.buttons["Start voice conversation"]
        XCTAssertTrue(start.waitForExistence(timeout:20))
        start.tap()
        XCTAssertTrue(app.staticTexts["Listening"].waitForExistence(timeout:15),app.debugDescription)
        XCTAssertFalse(app.keyboards.firstMatch.exists)
        app.descendants(matching:.any).matching(identifier:"Mute microphone").firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Microphone muted"].waitForExistence(timeout:3))
        app.descendants(matching:.any).matching(identifier:"Unmute microphone").firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Listening"].waitForExistence(timeout:3))
        let shot=XCTAttachment(screenshot:app.screenshot());shot.name="Native voice conversation";shot.lifetime = .keepAlways;add(shot)
        app.buttons["End voice conversation"].tap()
        XCTAssertTrue(start.waitForExistence(timeout:3))
        start.tap()
        XCTAssertTrue(app.staticTexts["Listening"].waitForExistence(timeout:5))
        app.buttons["Today"].tap()
        app.buttons["Chat"].tap()
        XCTAssertTrue(start.waitForExistence(timeout:5))
        XCTAssertFalse(app.buttons["End voice conversation"].exists)
    }

    @MainActor func testGetWebsiteResetCodeFromSignedInPhone() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18768/__test/start?theme=evil-winter"
        app.launch()
        let account = app.buttons["Account"]
        XCTAssertTrue(account.waitForExistence(timeout: 20))
        account.tap()
        let issue = app.buttons["Password reset code"]
        XCTAssertTrue(issue.waitForExistence(timeout: 5))
        issue.tap()
        let code = app.textFields["One-time code"]
        XCTAssertTrue(code.waitForExistence(timeout: 5))
        let value = code.value as? String ?? ""
        XCTAssertNotNil(value.range(of: #"^[A-Z2-9]{4}(-[A-Z2-9]{4}){2}$"#, options: .regularExpression))
        app.buttons["Close"].tap()
        XCTAssertFalse(code.exists)
    }

    func testLaunchAndSignInScreen() {
        let app = XCUIApplication()
        app.launch()
        XCTAssertTrue(app.webViews.buttons["Sign in"].waitForExistence(timeout: 35))
        XCTAssertFalse(app.staticTexts["Couldn’t connect to Sunday"].exists)
    }

    @MainActor
    func testComposerKeyboardAndDraft() {
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18768/__test/start?theme=evil-winter"
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
        XCTAssertEqual(app.toolbars.count, 0, "WebKit form navigation toolbar must be absent")
        input.typeText("Keyboard draft survives")
        let draft = input.value as? String
        XCTAssertTrue(draft?.contains("Keyboard draft survives") == true)
        app.buttons["Hide keyboard"].tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5))
        app.buttons["Today"].tap()
        app.buttons["Chat"].tap()
        XCTAssertTrue(input.waitForExistence(timeout: 5))
        XCTAssertEqual(input.value as? String, draft)
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
        XCTAssertEqual(app.toolbars.count, 0)
        input.typeText(" again")
        XCTAssertTrue((input.value as? String)?.contains(" again") == true)
        // A backgrounded web responder must not keep focus with no software keyboard.
        XCUIDevice.shared.press(.home)
        app.activate()
        XCTAssertTrue(input.waitForExistence(timeout: 5))
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
        XCTAssertTrue((input.value as? String)?.contains(" again") == true)
        // Tapping the composer's padding is also a tap to write.
        app.buttons["Hide keyboard"].tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5))
        input.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0)).withOffset(CGVector(dx: 0, dy: -3)).tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
        input.typeText(" from edge")
        XCTAssertTrue((input.value as? String)?.contains(" from edge") == true)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Composer with keyboard and no toolbar"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testComposerWithHistoryAndAttachmentPicker() {
        continueAfterFailure = false
        let app=XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"]="http://127.0.0.1:18768/__test/start?theme=evil-winter&history=long"
        app.launch()
        let input=app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout:20))
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout:5))
        input.typeText("Draft with history")
        app.buttons["Attach a file"].tap()
        if app.buttons["Photo Library"].waitForExistence(timeout:3) {
            app.buttons["Photo Library"].tap()
        }
        let cancel=app.buttons["Cancel"].firstMatch
        XCTAssertTrue(cancel.waitForExistence(timeout:5),app.debugDescription)
        cancel.tap()
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout:5))
        XCTAssertTrue((input.value as? String)?.contains("Draft with history")==true)
        input.typeText(" after picker")
        app.buttons["Hide keyboard"].tap()
        app.buttons["Today"].tap()
        app.buttons["Chat"].tap()
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout:5))
        XCTAssertTrue((input.value as? String)?.contains(" after picker")==true)
    }

    @MainActor
    func testAttachPhotoThenNavigateAndReattach() {
        continueAfterFailure = false
        let app=XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"]="http://127.0.0.1:18768/__test/start?theme=evil-winter&history=long"
        app.launch()
        let input=app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout:20))
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout:5))
        input.typeText("Photo caption")
        for attempt in 0..<2 {
            app.buttons["Attach a file"].tap()
            let library=app.buttons["Photo Library"]
            XCTAssertTrue(library.waitForExistence(timeout:5))
            library.tap()
            let photo=app.images.matching(NSPredicate(format:"label BEGINSWITH %@","Photo, March 30, 2018")).firstMatch
            XCTAssertTrue(photo.waitForExistence(timeout:8),app.debugDescription)
            photo.tap()
            let add=app.buttons["Done"].firstMatch
            XCTAssertTrue(add.waitForExistence(timeout:5),app.debugDescription)
            add.tap()
            let remove=app.buttons["Remove attached photo"]
            XCTAssertTrue(remove.waitForExistence(timeout:15),app.debugDescription)
            XCTAssertTrue(input.exists,"Uploading must stay on Chat")
            input.tap()
            XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout:5))
            XCTAssertTrue((input.value as? String)?.contains("Photo caption")==true)
            app.buttons["Hide keyboard"].tap()
            remove.tap()
            XCTAssertTrue(remove.waitForNonExistence(timeout:5))
            if attempt==0 {app.buttons["Train"].tap();app.buttons["Chat"].tap()}
        }
    }

    @MainActor
    func testChatReviewAndUndoAccountChange() {
        continueAfterFailure = false
        let app = XCUIApplication()
        let fixture = "sql-review-" + UUID().uuidString.prefix(8).lowercased()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18869/__test/start?test=\(fixture)&theme=evil-winter"
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        input.tap()
        input.typeText("Fix my split")
        app.buttons["Send message"].tap()
        func tap(_ label: String) {
            let button = app.buttons[label].firstMatch
            XCTAssertTrue(button.waitForExistence(timeout: 12))
            button.tap()
        }
        tap("Review 1 change")
        tap("Apply changes")
        tap("Undo changes")
        tap("Undo changes")
        XCTAssertTrue(app.staticTexts["Undone"].waitForExistence(timeout: 10))
    }

    @MainActor
    func testChatSendDuringHistoryOutage() {
        continueAfterFailure = false
        let app = XCUIApplication()
        let fixture = "history-outage-" + UUID().uuidString.prefix(8).lowercased()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18869/__test/start?test=\(fixture)&theme=evil-winter"
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        XCTAssertFalse(app.staticTexts["Assistant not connected."].exists)
        input.tap()
        input.typeText("Connection check")
        let send = app.buttons["Send message"]
        XCTAssertTrue(send.isEnabled)
        send.tap()
        let reply = app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "Reply: Connection check"))
        XCTAssertTrue(reply.firstMatch.waitForExistence(timeout: 12))
        XCTAssertEqual(reply.count, 1)
    }

    @MainActor
    func testComposerWhileChatUnavailable() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18768/__test/start?chat=unavailable"
        app.launch()
        let input = app.webViews.textViews.firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: 20))
        XCTAssertTrue(input.isEnabled)
        input.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
        input.typeText("Draft while connecting")
        XCTAssertTrue((input.value as? String)?.contains("Draft while connecting") == true)
        XCTAssertFalse(app.buttons["Send message"].isEnabled)
        XCTAssertEqual(app.toolbars.count, 0)
    }

    @MainActor
    func testWorkoutSheetTimerAndDiscard() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18766"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 20))
        app.buttons["Train"].tap()
        let template = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push day")).firstMatch
        XCTAssertTrue(template.waitForExistence(timeout: 5))
        template.tap()
        app.buttons["Start workout"].tap()
        let complete = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch
        XCTAssertTrue(complete.waitForExistence(timeout: 5), app.debugDescription)
        let opened = XCTAttachment(screenshot: app.screenshot())
        opened.name = "Workout sheet opened without focus border"
        opened.lifetime = .keepAlways
        add(opened)
        let rest = app.buttons["Bench Press set 1 rest time"]
        rest.tap()
        XCTAssertTrue(app.buttons["Delete digit"].waitForExistence(timeout: 5))
        XCTAssertEqual(app.keyboards.count, 0)
        app.buttons["1"].tap()
        app.buttons["3"].tap()
        app.buttons["0"].tap()
        app.buttons["Delete digit"].tap()
        app.buttons["5"].tap()
        let keypad = XCTAttachment(screenshot: app.screenshot())
        keypad.name = "Custom rest keypad without native keyboard or zoom"
        keypad.lifetime = .keepAlways
        add(keypad)
        app.buttons["Hide keyboard"].tap()
        XCTAssertTrue(app.buttons["Delete digit"].waitForNonExistence(timeout: 5))
        complete.tap()
        let progress = app.descendants(matching: .any).matching(identifier: "Rest time remaining").firstMatch
        XCTAssertTrue(progress.waitForExistence(timeout: 5), app.debugDescription)
        let secondSet = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 2").firstMatch
        XCTAssertGreaterThan(progress.frame.minY, complete.frame.maxY)
        XCTAssertLessThan(progress.frame.maxY, secondSet.frame.minY)
        app.buttons["Add 10 seconds"].tap()
        app.buttons["Subtract 10 seconds"].tap()
        let initialProgress = progress.value as? String
        let decreases = XCTNSPredicateExpectation(predicate: NSPredicate { _, _ in
            progress.value as? String != initialProgress
        }, object: nil)
        XCTAssertEqual(XCTWaiter.wait(for: [decreases], timeout: 6), .completed)
        let running = XCTAttachment(screenshot: app.screenshot())
        running.name = "Workout sheet with automatic rest progress"
        running.lifetime = .keepAlways
        add(running)

        let grip = app.buttons["Minimize workout"].firstMatch
        let start = grip.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        start.press(forDuration: 0.08, thenDragTo: start.withOffset(CGVector(dx: 0, dy: 180)))
        let resume = app.buttons["Resume workout"]
        XCTAssertTrue(resume.waitForExistence(timeout: 5))
        XCTAssertTrue(resume.isHittable)
        app.buttons["Today"].tap()
        XCTAssertTrue(resume.isHittable)
        app.buttons["Chat"].tap()
        let input = app.webViews.textViews.firstMatch
        input.tap()
        input.typeText("Keep my workout draft")
        app.buttons["Hide keyboard"].tap()
        let minimized = XCTAttachment(screenshot: app.screenshot())
        minimized.name = "Chat with minimized running workout"
        minimized.lifetime = .keepAlways
        add(minimized)
        resume.tap()
        XCTAssertTrue(progress.waitForExistence(timeout: 5))
        XCTAssertTrue(complete.exists)
        app.buttons["Skip"].tap()
        XCTAssertTrue(progress.waitForNonExistence(timeout: 5))

        let discard = app.buttons["Discard workout"]
        if !discard.isHittable { app.swipeUp() }
        discard.tap()
        app.buttons["Keep workout"].tap()
        XCTAssertTrue(complete.exists)
        discard.tap()
        app.buttons["Discard"].tap()
        XCTAssertTrue(resume.waitForNonExistence(timeout: 8))
        XCTAssertTrue(app.buttons["Finish"].waitForNonExistence(timeout: 5))
        XCTAssertTrue(input.waitForExistence(timeout: 5))
        XCTAssertEqual(input.value as? String, "Keep my workout draft")
        let done = XCTAttachment(screenshot: app.screenshot())
        done.name = "Discard returned to chat and kept draft"
        done.lifetime = .keepAlways
        add(done)
    }
    @MainActor
    func testWorkoutCheckInteractionPermutations() {
        continueAfterFailure = false
        for entry in ["weight", "reps", "rest"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18766"
            app.launch()
            XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 20))
            app.buttons["Train"].tap()
            app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push day")).firstMatch.tap()
            app.buttons["Start workout"].tap()
            let first = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch
            let second = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 2").firstMatch
            XCTAssertTrue(first.waitForExistence(timeout: 5))
            if entry == "rest" {
                app.buttons["Bench Press set 1 rest time"].tap()
                app.buttons["1"].tap()
                app.buttons["0"].tap()
                app.buttons["0"].tap()
                // Check directly with the custom keypad still open.
            } else {
                let label = "Bench Press set 1 " + (entry == "weight" ? "weight in lb" : "reps")
                let input = app.descendants(matching: .textField).matching(identifier: label).firstMatch
                XCTAssertTrue(input.exists, app.debugDescription)
                input.tap()
                XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
                input.typeText("1")
                // Check directly with the native keyboard still open.
            }
            first.tap()
            XCTAssertEqual(first.value as? String, "1", "One check must complete one set: " + entry)
            XCTAssertTrue(app.buttons["Finish"].exists)
            XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5))
            second.tap()
            XCTAssertEqual(second.value as? String, "1")
            // A double tap is a single deliberate toggle, not two changes or text selection.
            first.doubleTap()
            XCTAssertEqual(first.value as? String, "0")
            first.tap()
            XCTAssertEqual(first.value as? String, "1")
            app.buttons["Minimize workout"].firstMatch.tap()
            app.buttons["Today"].tap()
            app.buttons["Chat"].tap()
            app.buttons["Resume workout"].tap()
            XCTAssertEqual(first.value as? String, "1")
            XCTAssertEqual(second.value as? String, "1")
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Set check after " + entry + " editing, double tap, and resume"
            shot.lifetime = .keepAlways
            add(shot)
            app.buttons["Finish"].tap()
            XCTAssertTrue(app.buttons["Finish"].waitForNonExistence(timeout: 8))
            XCTAssertFalse(app.buttons["Resume workout"].exists)
            app.terminate()
        }
    }

    @MainActor
    func testCheckAtBottomOfLongWorkout() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18766/?sets=12"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 20))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push day")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        let rest = app.buttons["Bench Press set 12 rest time"]
        XCTAssertTrue(rest.waitForExistence(timeout: 5))
        for _ in 0..<8 { if rest.isHittable { break }; app.swipeUp() }
        XCTAssertTrue(rest.isHittable)
        rest.tap()
        app.buttons["3"].tap()
        let last = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 12").firstMatch
        let previous = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 11").firstMatch
        last.tap()
        XCTAssertEqual(last.value as? String, "1")
        XCTAssertEqual(previous.value as? String, "0", "Closing the keypad must not send the same tap to another set")
        XCTAssertTrue(app.buttons["Finish"].exists)
        XCTAssertTrue(app.buttons["Delete digit"].waitForNonExistence(timeout: 5))
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Only the last set checked after closing the keypad"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testCheckingSetLeavesNeighborFieldsUnchanged() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18766"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 20))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push day")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        let checks = (1...3).map { n in app.descendants(matching: .any).matching(identifier: "Complete Bench Press set \(n)").firstMatch }
        XCTAssertTrue(checks[0].waitForExistence(timeout: 5))
        let fields = (1...3).map { n in ["weight in lb", "reps"].map { key in app.textFields["Bench Press set \(n) \(key)"] } }
        func pixels(_ fields: [XCUIElement]) -> Data? {
            let rect = fields[0].frame.union(fields[1].frame)
            let image = app.screenshot().image
            let crop = CGRect(x: rect.minX * image.scale, y: rect.minY * image.scale, width: rect.width * image.scale, height: rect.height * image.scale)
            return image.cgImage?.cropping(to: crop).flatMap { UIImage(cgImage: $0).pngData() }
        }
        func samePixels(_ a: Data?, _ b: Data?) -> Bool {
            guard let a, let b, let first = UIImage(data: a)?.cgImage, let second = UIImage(data: b)?.cgImage,
                  first.width == second.width, first.height == second.height else { return false }
            func rgba(_ image: CGImage) -> [UInt8] {
                var bytes = [UInt8](repeating: 0, count: image.width * image.height * 4)
                bytes.withUnsafeMutableBytes { buffer in
                    let context = CGContext(data: buffer.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width * 4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
                    context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
                }
                return bytes
            }
            // Core Animation can dither a rounded edge by one channel level.
            // Any visible box, text, color or placement change still fails.
            return zip(rgba(first), rgba(second)).allSatisfy { abs(Int($0.0) - Int($0.1)) <= 1 }
        }
        // Include checking below and above a completed set, then undoing only one.
        for index in [1, 2, 0, 1] {
            let before = fields.map { pixels($0) }
            let values = fields.map { $0.map { $0.value as? String } }
            let positions = fields.map { $0.map { $0.frame } }
            let checked = checks.map { $0.value as? String }
            XCTAssertFalse(before.contains { $0 == nil })
            checks[index].tap()
            for neighbor in 0..<3 where neighbor != index {
                XCTAssertEqual(checks[neighbor].value as? String, checked[neighbor], "A neighboring check changed")
                XCTAssertEqual(fields[neighbor].map { $0.frame }, positions[neighbor], "Neighboring fields moved")
                let after = pixels(fields[neighbor])
                if !samePixels(after, before[neighbor]) {
                    for (name, bytes) in [("Before", before[neighbor]), ("After", after)] {
                        if let bytes, let image = UIImage(data: bytes) {
                            let crop = XCTAttachment(image: image)
                            crop.name = "\(name) neighbor \(neighbor + 1) while checking \(index + 1)"
                            crop.lifetime = .keepAlways
                            add(crop)
                        }
                    }
                }
                XCTAssertTrue(samePixels(after, before[neighbor]), "Neighboring weight/reps boxes visibly changed")
            }
            XCTAssertEqual(fields.map { $0.map { $0.value as? String } }, values, "Checking changed a weight or rep value")
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Neighbor fields after checking set \(index + 1)"
            shot.lifetime = .keepAlways
            add(shot)
        }
    }

    @MainActor
    func testSetStatesAndBackgroundRestNotification() {
        continueAfterFailure = false
        let app=XCUIApplication(),system=XCUIApplication(bundleIdentifier:"com.apple.springboard")
        app.launchArguments.append("-observeRestBell")
        app.launchEnvironment["SUNDAY_TEST_URL"]="http://127.0.0.1:18788/__test/start?rest=1&backgroundBell=1&theme=sunday"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout:25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format:"label BEGINSWITH %@","Push")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        let first=app.descendants(matching:.any).matching(identifier:"Complete Bench Press set 1").firstMatch
        XCTAssertTrue(first.waitForExistence(timeout:5))
        first.tap()
        let allow=system.buttons["Allow"]
        if allow.waitForExistence(timeout:3) { allow.tap() }
        XCTAssertTrue(app.buttons["Subtract 10 seconds"].waitForExistence(timeout:5))
        XCTAssertEqual(first.value as? String,"1")
        let running=XCTAttachment(screenshot:app.screenshot());running.name="Completed set, running rest, and next set";running.lifetime = .keepAlways;add(running)
        let backgroundBell = XCTDarwinNotificationExpectation(notificationName: "com.carterwatts.sunday.test.rest-bell-finished")
        XCUIDevice.shared.press(.home)
        let notice=system.staticTexts.matching(NSPredicate(format:"label CONTAINS %@","Rest complete")).firstMatch
        XCTAssertTrue(notice.waitForExistence(timeout:45),system.debugDescription)
        let notification=XCTAttachment(screenshot:system.screenshot());notification.name="Rest notification outside Sunday";notification.lifetime = .keepAlways;add(notification)
        XCTAssertEqual(XCTWaiter.wait(for: [backgroundBell], timeout: 5), .completed)
        XCTAssertNotEqual(app.state, .runningForeground)
        notice.tap()
        XCTAssertTrue(first.waitForExistence(timeout:10))
        XCTAssertFalse(app.buttons["Subtract 10 seconds"].exists)
        XCTAssertEqual(first.value as? String,"1")
        let second=app.descendants(matching:.any).matching(identifier:"Complete Bench Press set 2").firstMatch
        XCTAssertEqual(second.value as? String,"0")
        // A second rest expires in the foreground; only the next-state label changes.
        let foregroundBell = XCTDarwinNotificationExpectation(notificationName: "com.carterwatts.sunday.test.rest-bell-finished")
        second.tap()
        XCTAssertTrue(app.buttons["Subtract 10 seconds"].waitForExistence(timeout:5))
        let expired=XCTNSPredicateExpectation(predicate:NSPredicate(format:"exists == false"),object:app.buttons["Subtract 10 seconds"])
        XCTAssertEqual(XCTWaiter.wait(for:[expired],timeout:18),.completed)
        XCTAssertEqual(second.value as? String,"1")
        XCTAssertEqual(app.descendants(matching:.any).matching(identifier:"Complete Bench Press set 3").firstMatch.value as? String,"0")
        XCTAssertEqual(XCTWaiter.wait(for: [foregroundBell], timeout: 5), .completed)
        let ready=XCTAttachment(screenshot:app.screenshot());ready.name="Rest finished and next set ready";ready.lifetime = .keepAlways;add(ready)
    }

    @MainActor
    func testWeightAndRepsTapReplacesValue() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18797/__test/start?precision=1&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
            app.buttons["Train"].tap()
            let keyboard = app.keyboards.firstMatch
            func tapOnce(_ field: XCUIElement) {
                field.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
                XCTAssertTrue(keyboard.waitForExistence(timeout: 5), "A single tap must present the number pad")
            }
            func dismiss() {
                app.buttons["Hide keyboard"].tap()
                XCTAssertTrue(keyboard.waitForNonExistence(timeout: 5))
            }
            app.buttons["Options for Push"].tap()
            app.buttons["Edit template"].tap()
            let templateReps = app.textFields["Bench Press set 1 reps"]
            tapOnce(templateReps)
            app.typeText("9")
            XCTAssertEqual(templateReps.value as? String, "9")
            dismiss()
            app.buttons["Close template"].tap()
            app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
            app.buttons["Start workout"].tap()
            let weight = app.textFields["Bench Press set 1 weight in lb"]
            let reps = app.textFields["Bench Press set 1 reps"]
            XCTAssertTrue(weight.waitForExistence(timeout: 5))
            tapOnce(weight)
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Selected weight ready for replacement in \(theme)"
            shot.lifetime = .keepAlways
            add(shot)
            weight.typeText("32.75")
            XCTAssertEqual(weight.value as? String, "32.75")
            dismiss()
            tapOnce(weight)
            weight.typeText("40.25")
            XCTAssertEqual(weight.value as? String, "40.25")
            dismiss()
            tapOnce(reps)
            app.typeText("8")
            XCTAssertEqual(reps.value as? String, "8")
            reps.tap()
            reps.typeText(XCUIKeyboardKey.delete.rawValue)
            XCTAssertEqual(reps.value as? String, "")
            reps.typeText("10")
            XCTAssertEqual(reps.value as? String, "10")
            XCTAssertEqual(app.textFields["Bench Press set 2 weight in lb"].value as? String, "28.75")
            XCTAssertEqual(app.textFields["Bench Press set 2 reps"].value as? String, "12")
            XCTAssertEqual(app.toolbars.count, 0)
            app.terminate()
        }
    }

    @MainActor
    func testLogServingFromPreparedBatch() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18769/__test/start?batch=1&theme=\(theme)&case=\(UUID().uuidString)"
            app.launch()
            XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 20))
            app.buttons["Today"].tap()
            let batch = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "5 of 6 servings left")).firstMatch
            XCTAssertTrue(batch.waitForExistence(timeout: 5))
            batch.tap()
            let save = app.buttons["Log serving"]
            XCTAssertTrue(save.waitForExistence(timeout: 5))
            XCTAssertTrue(app.descendants(matching: .any).matching(NSPredicate(format: "label == %@", "Batch recipe")).firstMatch.exists)
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Prepared batch "+theme
            shot.lifetime = .keepAlways
            add(shot)
            save.tap()
            let remaining = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "4 of 6 servings left")).firstMatch
            XCTAssertTrue(remaining.waitForExistence(timeout: 10))
            app.terminate()
        }
    }

    @MainActor
    func testCloseAndReopenRollingCalorieLog() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18769/__test/start?rolling=1&theme=\(theme)&case=\(UUID().uuidString)"
            app.launch()
            let today = app.buttons["Today"]
            XCTAssertTrue(today.waitForExistence(timeout: 15))
            today.tap()
            let calories = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH[c] %@ AND label CONTAINS[c] %@", "Calories", "weekly targets")).firstMatch
            XCTAssertTrue(calories.waitForExistence(timeout: 5))
            calories.tap()
            let finish = app.buttons["Finish calorie log"]
            let reopen = app.buttons["Reopen calorie log"]
            XCTAssertTrue(finish.waitForExistence(timeout: 5))
            var calendar = Calendar(identifier: .gregorian)
            calendar.timeZone = TimeZone(identifier: "America/Los_Angeles")!
            let isSunday = calendar.component(.weekday, from: Date()) == 1
            if isSunday { app.buttons["Previous week"].tap() }
            XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", "1,860")).firstMatch.waitForExistence(timeout: 5))
            if isSunday { app.buttons["Next week"].tap() }
            finish.tap()
            XCTAssertTrue(reopen.waitForExistence(timeout: 5))
            XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", "1,890")).firstMatch.exists)
            let image = XCTAttachment(screenshot: app.screenshot())
            image.name = "Rolling weekly targets " + theme
            image.lifetime = .keepAlways
            add(image)
            reopen.tap()
            XCTAssertTrue(finish.waitForExistence(timeout: 5))
            app.terminate()
        }
    }

    @MainActor
    func testWeeklyNutritionChartUsesUsualTarget() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18769/__test/start?targets=1&theme=\(theme)&case=\(UUID().uuidString)"
            app.launch()
            let stats = app.buttons["Stats"]
            XCTAssertTrue(stats.waitForExistence(timeout: 20))
            stats.tap()
            let target = app.staticTexts["Usual target 2,000 cal"].firstMatch
            XCTAssertTrue(target.waitForExistence(timeout: 6), app.debugDescription)
            XCTAssertFalse(app.staticTexts["Usual target 1,725 cal"].exists)
            let image = XCTAttachment(screenshot: app.screenshot())
            image.name = "Weekly nutrition " + theme
            image.lifetime = .keepAlways
            add(image)
            app.terminate()
        }
    }

    @MainActor
    func testTemporaryNutritionTargetsOnToday() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18769/__test/start?targets=1&theme=\(theme)&case=\(UUID().uuidString)"
            app.launch()
            let today = app.buttons["Today"]
            XCTAssertTrue(today.waitForExistence(timeout: 20))
            today.tap()
            let targets = app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH[c] %@ AND label CONTAINS[c] %@", "Calories", "weekly targets")).firstMatch
            XCTAssertTrue(targets.waitForExistence(timeout: 5))
            XCTAssertTrue(targets.label.contains("1,725"))
            let progress = app.descendants(matching: .any).matching(NSPredicate(format: "label == %@", "Daily weight, calories and protein. Targets: 2,000 cal and 120 g protein.")).firstMatch
            if !progress.exists { app.swipeUp() }
            XCTAssertTrue(progress.waitForExistence(timeout: 5), app.debugDescription)
            let stats = XCTAttachment(screenshot: app.screenshot())
            stats.name = "Calories section "+theme
            stats.lifetime = .keepAlways
            add(stats)
            if !targets.isHittable { app.swipeDown() }
            targets.tap()
            XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", "1,725")).firstMatch.waitForExistence(timeout: 5))
            let attachment = XCTAttachment(screenshot: app.screenshot())
            attachment.name = "Temporary targets "+theme
            attachment.lifetime = .keepAlways
            add(attachment)
            let next = app.buttons["Next week"]
            let previous = app.buttons["Previous week"]
            XCTAssertTrue(next.isHittable)
            next.tap()
            next.tap()
            XCTAssertTrue(app.buttons["Set dates in chat"].exists)
            previous.tap()
            previous.tap()
            XCTAssertTrue(app.staticTexts.containing(NSPredicate(format: "label CONTAINS %@", "1,725")).firstMatch.exists)
            app.buttons["Adjust in chat"].tap()
            XCTAssertTrue(app.textViews.firstMatch.waitForExistence(timeout: 5))
            app.terminate()
        }
    }

    @MainActor
    func testHundredthsInWorkoutAndToday() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18793/__test/start?precision=1&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 25))
            app.buttons["Today"].tap()
            XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "152.25")).firstMatch.waitForExistence(timeout: 5), app.debugDescription)
            app.buttons["Train"].tap()
            app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
            app.buttons["Start workout"].tap()
            for (index, weight) in ["31.25", "28.75", "26.25"].enumerated() {
                let previous = app.buttons["Apply \(weight) lb × 12 to Bench Press set \(index + 1)"]
                XCTAssertTrue(previous.waitForExistence(timeout: 5), app.debugDescription)
                previous.tap()
                XCTAssertEqual(app.textFields["Bench Press set \(index + 1) weight in lb"].value as? String, weight)
                XCTAssertEqual(app.textFields["Bench Press set \(index + 1) reps"].value as? String, "12")
            }
            let reps = app.textFields["Bench Press set 2 reps"]
            reps.tap()
            let keyboard = app.keyboards.firstMatch
            XCTAssertTrue(keyboard.waitForExistence(timeout: 5))
            reps.typeText("9")
            let dismiss = app.buttons["Hide keyboard"]
            XCTAssertTrue(dismiss.waitForExistence(timeout: 5))
            XCTAssertTrue(dismiss.isHittable)
            XCTAssertLessThanOrEqual(dismiss.frame.maxY, keyboard.frame.minY + 2)
            XCTAssertGreaterThan(dismiss.frame.maxY, keyboard.frame.minY - 35)
            let editing = XCTAttachment(screenshot: app.screenshot())
            editing.name = "Workout keyboard dismiss in \(theme)"
            editing.lifetime = .keepAlways
            add(editing)
            dismiss.tap()
            XCTAssertTrue(keyboard.waitForNonExistence(timeout: 5))
            XCTAssertEqual(reps.value as? String, "9")
            XCTAssertEqual(app.textFields["Bench Press set 2 weight in lb"].value as? String, "28.75")
            XCTAssertEqual(app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 2").firstMatch.value as? String, "0")
            let rest = app.buttons["Bench Press set 1 rest time"]
            rest.tap()
            XCTAssertTrue(app.buttons["Delete digit"].waitForExistence(timeout: 5))
            app.buttons["3"].tap()
            app.buttons["0"].tap()
            app.buttons["Hide keyboard"].tap()
            XCTAssertTrue(app.buttons["Delete digit"].waitForNonExistence(timeout: 5))
            XCTAssertTrue(reps.exists)
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Hundredths retained in \(theme)"
            shot.lifetime = .keepAlways
            add(shot)
            app.terminate()
        }
    }

    @MainActor
    func testZeroWeightPersistsIntoNextWorkout() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18786/__test/start?zero=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        let weight = app.textFields["Decline Crunch set 1 weight in lb"]
        let reps = app.textFields["Decline Crunch set 1 reps"]
        func startCore() {
            let core = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@ AND label CONTAINS %@", "Core", "exercises")).firstMatch
            XCTAssertTrue(core.waitForExistence(timeout: 10))
            core.tap()
            app.buttons["Start workout"].tap()
            XCTAssertTrue(weight.waitForExistence(timeout: 5))
        }
        startCore()
        for (field, value) in [(weight, "0"), (reps, "12")] {
            field.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
            XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
            app.typeText(value)
            XCTAssertEqual(field.value as? String, value)
            app.buttons["Hide keyboard"].tap()
            XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5))
        }
        app.descendants(matching: .any).matching(identifier: "Complete Decline Crunch set 1").firstMatch.tap()
        app.buttons["Finish"].tap()
        XCTAssertTrue(app.staticTexts["Workout complete"].waitForExistence(timeout: 5))
        app.buttons["Done"].tap()
        XCTAssertFalse(app.buttons["Update values only"].exists)
        let history = app.buttons.matching(NSPredicate(format: "label CONTAINS %@ AND label CONTAINS %@", "Decline Crunch", "0 lb × 12")).firstMatch
        XCTAssertTrue(history.waitForExistence(timeout: 5))
        app.buttons["Train"].tap()
        startCore()
        XCTAssertEqual(weight.value as? String, "0")
        XCTAssertEqual(reps.value as? String, "12")
        XCTAssertTrue(app.buttons["Apply 0 lb × 12 to Decline Crunch set 1"].waitForExistence(timeout: 5))
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Zero added weight in Previous and the next workout"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testCompactWorkoutPreview() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18867/__test/start?preview=1&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
            app.buttons["Train"].tap()
            let card = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch
            XCTAssertTrue(card.waitForExistence(timeout: 5))
            XCTAssertTrue(card.label.contains("4 exercises · 10 sets"))
            card.tap()
            XCTAssertTrue(app.buttons["Start workout"].waitForExistence(timeout: 5))
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Compact workout preview in \(theme)"
            shot.lifetime = .keepAlways
            add(shot)
            for text in ["3 working sets · 8–12 reps", "135 lb × 10 / 9 / 8", "110 lb × 11", "16.25 lb × 10", "0 lb × 12"] {
                XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", text)).firstMatch.exists, text)
            }
            XCTAssertFalse(app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "45 lb")).firstMatch.exists)
            XCTAssertFalse(app.staticTexts["Band Pull Apart"].exists)
            app.buttons["Start workout"].tap()
            let warmup = app.textFields["Bench Press set 1 weight in lb"]
            XCTAssertTrue(warmup.waitForExistence(timeout: 5))
            XCTAssertEqual(warmup.value as? String, "45")
            XCTAssertEqual(app.textFields["Bench Press set 2 weight in lb"].value as? String, "135")
            XCTAssertEqual(app.textFields["Bench Press set 2 reps"].value as? String, "10")
            app.terminate()
        }
    }

    @MainActor
    func testPreviousRecordsAreIndependentForEachSet() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18786/__test/start?previous=1&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
            app.buttons["Train"].tap()
            app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
            app.buttons["Start workout"].tap()
            let fields = (1...3).map { n in ["weight in lb", "reps"].map { key in app.textFields["Bench Press set \(n) \(key)"] } }
            XCTAssertTrue(fields[0][0].waitForExistence(timeout: 5))
            var expected = [["120", "12"], ["110", "11"], ["100", "10"]]
            XCTAssertEqual(fields.map { $0.map { $0.value as? String } }, expected)
            let records = [["200", "8"], ["180", "9"], ["160", "10"]]
            for index in [1, 2, 0] {
                let label = "Apply \(records[index][0]) lb × \(records[index][1]) to Bench Press set \(index + 1)"
                let previous = app.buttons[label]
                XCTAssertTrue(previous.waitForExistence(timeout: 5), app.debugDescription)
                previous.tap()
                expected[index] = records[index]
                XCTAssertEqual(fields.map { $0.map { $0.value as? String } }, expected, "Only the tapped set receives its own record")
                for n in 1...3 {
                    let check = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set \(n)").firstMatch
                    XCTAssertEqual(check.value as? String, "0", "Applying Previous must not complete any set")
                }
            }
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Independent Previous records in \(theme)"
            shot.lifetime = .keepAlways
            add(shot)
            app.terminate()
        }
    }

    @MainActor
    func testTemplateHoldDragMenusAndDelete() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18766/?library=1"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 20))
        app.buttons["Train"].tap()
        func tile(_ name: String) -> XCUIElement {
            app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", name)).firstMatch
        }
        let push = tile("Push day"), pull = tile("Pull day"), legs = tile("Leg day")
        XCTAssertTrue(push.waitForExistence(timeout: 5))
        let origin = pull.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5))
        let destination = push.coordinate(withNormalizedOffset: CGVector(dx: 0.1, dy: 0.5))
        origin.press(forDuration: 0.65, thenDragTo: destination)
        let reordered = XCTNSPredicateExpectation(predicate: NSPredicate { _, _ in pull.frame.minX < push.frame.minX }, object: nil)
        XCTAssertEqual(XCTWaiter.wait(for: [reordered], timeout: 5), .completed)
        XCTAssertFalse(app.buttons["Start workout"].exists, "Dragging must not open the preview")
        pull.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5)).press(forDuration: 0.65, thenDragTo: legs.coordinate(withNormalizedOffset: CGVector(dx: 0.1, dy: 0.5)))
        let moved = XCTNSPredicateExpectation(predicate: NSPredicate { _, _ in pull.frame.minY > push.frame.maxY }, object: nil)
        XCTAssertEqual(XCTWaiter.wait(for: [moved], timeout: 5), .completed)
        app.buttons["Options for Push day"].tap()
        XCTAssertTrue(app.buttons["Delete template"].waitForExistence(timeout: 5))
        let menu = XCTAttachment(screenshot: app.screenshot())
        menu.name = "Shared template actions without touch focus border"
        menu.lifetime = .keepAlways
        add(menu)
        app.buttons["Delete template"].tap()
        app.buttons["Cancel"].tap()
        XCTAssertTrue(push.exists)
        app.buttons["Options for Push day"].tap()
        app.buttons["Delete template"].tap()
        app.buttons["Delete template"].tap()
        XCTAssertTrue(push.waitForNonExistence(timeout: 5))
        XCTAssertTrue(pull.exists)
        XCTAssertTrue(legs.exists)
    }


    @MainActor
    func testWorkoutProgramAndTodayFlow() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18767/__test/start?theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons["Manage"].tap()
        let flexible = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Flexible training")).firstMatch
        XCTAssertTrue(flexible.waitForExistence(timeout: 5))
        flexible.tap()
        app.buttons["Use program"].tap()
        app.buttons["Make active"].tap()
        XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 10))
        app.buttons["Today"].tap()
        let options = app.buttons["Workout schedule options"]
        if !options.isHittable { app.swipeUp() }
        XCTAssertTrue(options.waitForExistence(timeout: 5))
        options.tap()
        app.buttons["Rest today"].tap()
        XCTAssertTrue(app.staticTexts["Rest day"].waitForExistence(timeout: 8))
        let rest = XCTAttachment(screenshot: app.screenshot())
        rest.name = "Flexible program rest day below planned food"
        rest.lifetime = .keepAlways
        add(rest)
        options.tap()
        app.buttons["Train today"].tap()
        let start = app.buttons["Start"]
        XCTAssertTrue(start.waitForExistence(timeout: 8))
        start.tap()
        app.buttons["Start workout"].tap()
        let check = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch
        XCTAssertTrue(check.waitForExistence(timeout: 8))
        check.tap()
        app.buttons["Finish"].tap()
        XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 12))
        app.buttons["Today"].tap()
        if !options.isHittable { app.swipeUp() }
        XCTAssertTrue(app.staticTexts["Next: Pull"].waitForExistence(timeout: 10))
        XCTAssertTrue(app.staticTexts["1 of 4 workouts this week"].exists)
        let done = XCTAttachment(screenshot: app.screenshot())
        done.name = "Completed workout advances flexible program"
        done.lifetime = .keepAlways
        add(done)
    }

    @MainActor
    func testFlexibleProgramPeriodAndCalendar() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18782/__test/start?timed=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 25))
        app.buttons["Today"].tap()
        let progress = app.staticTexts["0 of 3 workouts · 7 days left"]
        XCTAssertTrue(progress.waitForExistence(timeout: 8))
        if !progress.isHittable { app.swipeUp() }
        let start = app.buttons["Start"]
        if !start.isHittable { app.swipeUp() }
        start.tap()
        app.buttons["Start workout"].tap()
        let check = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch
        XCTAssertTrue(check.waitForExistence(timeout: 8))
        check.tap()
        app.buttons["Finish"].tap()
        XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 12))
        app.buttons["Today"].tap()
        XCTAssertTrue(app.staticTexts["1 of 3 workouts · 7 days left"].waitForExistence(timeout: 8))
        app.buttons["Stats"].tap()
        app.buttons["Weights"].tap()
        app.buttons["Calendar"].tap()
        let day = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Flexible training, Period 1")).firstMatch
        XCTAssertTrue(day.waitForExistence(timeout: 8))
        day.tap()
        XCTAssertTrue(app.staticTexts["Cycle target: 3 workouts / 7 days"].waitForExistence(timeout: 5))
        let screenshot = XCTAttachment(screenshot: app.screenshot())
        screenshot.name = "Flexible program calendar with preserved attendance"
        screenshot.lifetime = .keepAlways
        add(screenshot)
    }
    @MainActor
    func testRepRangeProgression() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18767/__test/start?progression=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        let apply = app.buttons["Apply"]
        XCTAssertTrue(apply.waitForExistence(timeout: 8))
        let firstWeight = app.textFields["Bench Press set 1 weight in lb"]
        XCTAssertEqual(firstWeight.value as? String, "100")
        apply.tap()
        XCTAssertEqual(firstWeight.value as? String, "105")
        XCTAssertEqual(app.textFields["Bench Press set 1 reps"].value as? String, "8")
        let first = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch
        first.tap()
        let secondReps = app.textFields["Bench Press set 2 reps"]
        secondReps.tap()
        secondReps.coordinate(withNormalizedOffset: CGVector(dx: 0.9, dy: 0.5)).tap()
        secondReps.typeText(XCUIKeyboardKey.delete.rawValue + "7")
        XCTAssertEqual(secondReps.value as? String, "7")
        let second = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 2").firstMatch
        second.tap()
        XCTAssertTrue(apply.waitForExistence(timeout: 5))
        apply.tap()
        XCTAssertEqual(firstWeight.value as? String, "105")
        XCTAssertEqual(app.textFields["Bench Press set 2 weight in lb"].value as? String, "105")
        XCTAssertEqual(secondReps.value as? String, "7")
        XCTAssertEqual(app.textFields["Bench Press set 3 weight in lb"].value as? String, "100")
        XCTAssertEqual(first.value as? String, "1")
        XCTAssertEqual(second.value as? String, "1")
        XCTAssertTrue(app.buttons["Finish"].exists)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Rep range applied only to the unfinished set"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testJoinProgramMidPeriod() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18767/__test/start?timed=1&sunday=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Flexible training")).firstMatch.tap()
        app.buttons["Schedule and progress"].tap()
        for name in ["Push", "Pull"] {
            let done = app.descendants(matching: .any).matching(identifier: "Already completed " + name).firstMatch
            XCTAssertTrue(done.waitForExistence(timeout: 5))
            done.tap()
            XCTAssertEqual(done.value as? String, "1")
        }
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Join a Sunday anchored program partway through the week"
        shot.lifetime = .keepAlways
        add(shot)
        app.buttons["Save schedule"].tap()
        app.buttons["Today"].tap()
        XCTAssertTrue(app.staticTexts["Legs"].waitForExistence(timeout: 8))
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "2 of 3 workouts")).firstMatch.exists)
    }

    @MainActor
    func testImportedProgramWorkingSets() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18767/__test/start?timed=1&sunday=1&volume=1"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Flexible training")).firstMatch.tap()
        let breakdown = app.descendants(matching: .any).matching(identifier: "Working sets by muscle group").firstMatch
        XCTAssertTrue(breakdown.waitForExistence(timeout: 5))
        breakdown.tap()
        XCTAssertTrue(app.staticTexts["4 / 3"].waitForExistence(timeout: 5), app.debugDescription)
        XCTAssertTrue(app.staticTexts["Chest"].exists)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Imported working sets counted in the active cycle"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testStrengthComparisonDial() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18769/__test/start?strength=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Stats"].waitForExistence(timeout: 25))
        app.buttons["Stats"].tap()
        app.buttons["Weights"].tap()
        let info = app.buttons["Strength comparison for Bench Press (Barbell)"]
        XCTAssertTrue(info.waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["Strength comparison for Incline Bench Press (Barbell)"].exists)
        info.tap()
        for (field, choice) in [("Comparison group", "Men"), ("Comparison age range", "18-39")] {
            app.descendants(matching: .any).matching(identifier: field).firstMatch.tap()
            if app.pickerWheels.firstMatch.waitForExistence(timeout: 1) {
                app.pickerWheels.firstMatch.adjust(toPickerWheelValue: choice)
                if app.buttons["Done"].exists { app.buttons["Done"].tap() }
            } else {
                let option = app.buttons[choice]
                XCTAssertTrue(option.waitForExistence(timeout: 3), app.debugDescription)
                option.tap()
            }
        }
        XCTAssertTrue(app.staticTexts["264.55 lb estimated 1RM"].waitForExistence(timeout: 5), app.debugDescription)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Optional strength comparison dial"
        shot.lifetime = .keepAlways
        add(shot)
        app.buttons["Close strength comparison"].tap()
        XCTAssertTrue(info.exists)
        info.tap()
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.1)).tap()
        XCTAssertFalse(app.buttons["Close strength comparison"].exists)
        XCTAssertTrue(info.exists)
    }

    @MainActor
    func testSwipeSetDeletionAndTemplateChoice() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18782/__test/start?order=1&theme=sunday"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons["Options for Push"].tap()
        app.buttons["Edit template"].tap()
        for template in [true, false] {
            let reps = app.textFields["Bench Press set 2 reps"]
            XCTAssertTrue(reps.waitForExistence(timeout: 5))
            let origin = reps.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
            origin.press(forDuration: 0.05, thenDragTo: origin.withOffset(CGVector(dx: -115, dy: 0)))
            let delete = app.buttons.matching(identifier: "Delete").allElementsBoundByIndex.first(where: { $0.isHittable })
            XCTAssertNotNil(delete, app.debugDescription)
            XCTAssertFalse(app.keyboards.firstMatch.exists)
            let swipeShot = XCTAttachment(screenshot: app.screenshot())
            swipeShot.name = template ? "Template swipe delete action" : "Workout swipe delete action"
            swipeShot.lifetime = .keepAlways
            add(swipeShot)
            delete?.tap()
            XCTAssertEqual(app.textFields["Bench Press set 2 weight in lb"].value as? String, "110")
            XCTAssertEqual(app.textFields["Bench Press set 2 reps"].value as? String, "10")
            if template {
                app.buttons["Close template"].tap()
                app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
                let previewShot = XCTAttachment(screenshot: app.screenshot())
                previewShot.name = "Compact workout preview with soft corners"
                previewShot.lifetime = .keepAlways
                add(previewShot)
                app.buttons["Start workout"].tap()
                let workoutShot = XCTAttachment(screenshot: app.screenshot())
                workoutShot.name = "Sunday Morning workout sections and yellow accents"
                workoutShot.lifetime = .keepAlways
                add(workoutShot)
            }
        }
        app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch.tap()
        app.buttons["Finish"].tap()
        XCTAssertTrue(app.buttons["Update template & values"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.buttons["Keep template as is"].exists)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Swipe deletion requires a template choice before finishing"
        shot.lifetime = .keepAlways
        add(shot)
        app.buttons["Keep template as is"].tap()
        XCTAssertTrue(app.staticTexts["Workout complete"].waitForExistence(timeout: 5))
        app.buttons["Done"].tap()
    }

    @MainActor
    func testWorkoutMenusKeepScrollPosition() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18782/__test/start?menus=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        let options = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Options for Squat")).firstMatch
        for _ in 0..<12 {
            if options.exists && options.isHittable && options.frame.minY < 500 { break }
            app.swipeUp()
        }
        XCTAssertTrue(options.isHittable, app.debugDescription)
        let originalY = options.frame.minY
        options.tap()
        app.buttons["Create superset"].tap()
        app.descendants(matching: .any).matching(identifier: "Lateral Raise").firstMatch.tap()
        app.buttons["Save"].tap()
        XCTAssertTrue(options.waitForExistence(timeout: 5))
        XCTAssertEqual(options.frame.minY, originalY, accuracy: 3, app.debugDescription)
        let link = app.buttons["Edit superset for Squat"]
        XCTAssertTrue(link.isHittable)
        link.tap()
        app.buttons["Cancel"].tap()
        XCTAssertEqual(options.frame.minY, originalY, accuracy: 3)
        link.tap()
        app.buttons["Remove superset"].tap()
        XCTAssertEqual(options.frame.minY, originalY, accuracy: 3)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Superset menus keep the workout at Squat"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testTemplateMenusKeepScrollPosition() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18782/__test/start?menus=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons["Options for Push"].tap()
        app.buttons["Edit template"].tap()
        let options = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Options for Squat")).firstMatch
        for _ in 0..<12 {
            if options.exists && options.isHittable && options.frame.minY < 500 { break }
            app.swipeUp()
        }
        XCTAssertTrue(options.isHittable, app.debugDescription)
        let originalY = options.frame.minY
        options.tap()
        app.buttons["Create superset"].tap()
        app.descendants(matching: .any).matching(identifier: "Lateral Raise").firstMatch.tap()
        app.buttons.matching(identifier: "Save").allElementsBoundByIndex.first(where: { $0.isHittable })!.tap()
        XCTAssertTrue(options.waitForExistence(timeout: 5))
        XCTAssertEqual(options.frame.minY, originalY, accuracy: 3, app.debugDescription)
        let link = app.buttons["Edit superset for Squat"]
        XCTAssertTrue(link.isHittable)
        link.tap()
        app.buttons["Cancel"].tap()
        XCTAssertEqual(options.frame.minY, originalY, accuracy: 3)
        link.tap()
        app.buttons["Remove superset"].tap()
        XCTAssertEqual(options.frame.minY, originalY, accuracy: 3)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Superset menus keep the template at Squat"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testWorkoutOrdering() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18774/__test/start?order=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        let first = app.buttons["Reorder Bench Press set 1"]
        let third = app.buttons["Reorder Bench Press set 3"]
        XCTAssertTrue(first.waitForExistence(timeout: 8))
        first.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).press(forDuration: 0.25, thenDragTo: third.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 1.7)))
        XCTAssertEqual(app.textFields["Bench Press set 1 weight in lb"].value as? String, "100", app.debugDescription)
        XCTAssertEqual(app.textFields["Bench Press set 3 weight in lb"].value as? String, "90")
        let bench = app.buttons["Reorder Bench Press"]
        let row = app.buttons["Reorder Seated Row"]
        bench.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).press(forDuration: 0.25, thenDragTo: row.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 1.7)))
        XCTAssertLessThan(row.frame.minY, bench.frame.minY, app.debugDescription)
        XCTAssertFalse(app.buttons["Finish"].isSelected)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Sets and exercises reordered with touch handles"
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor
    func testWorkoutFinishPersonalRecords() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18792/__test/start?records=1&theme=sunday"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        for i in 1...3 {
            let set = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set \(i)").firstMatch
            XCTAssertTrue(set.waitForExistence(timeout: 5))
            set.tap()
            if i == 1 {
                let allow = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow"]
                if allow.waitForExistence(timeout: 2) { allow.tap() }
            }
        }
        app.buttons["Finish"].tap()
        XCTAssertTrue(app.staticTexts["Workout complete"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", "Weight personal record: 110 lb")).firstMatch.exists)
        XCTAssertTrue(app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", "Volume personal record: 3,300 lb")).firstMatch.exists)
        XCTAssertTrue(app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS %@", "Est. 1RM personal record: 146.67 lb")).firstMatch.exists)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Workout complete with three PR badges"
        shot.lifetime = .keepAlways
        add(shot)
        app.buttons["Done"].tap()
        XCTAssertFalse(app.staticTexts["Workout complete"].exists)
        XCTAssertTrue(app.buttons["Train"].isHittable)
    }

    @MainActor
    func testCompactRepRangeKeyboard() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18790/__test/start?progression=1&theme=sunday"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
        app.buttons["Train"].tap()
        let tile = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch
        XCTAssertTrue(tile.waitForExistence(timeout: 5), app.debugDescription)
        tile.tap()
        app.buttons["Start workout"].tap()
        let range = app.buttons["Rep range for Bench Press"]
        XCTAssertTrue(range.waitForExistence(timeout: 5))
        range.tap()
        let minimum = app.textFields["Minimum reps"]
        XCTAssertTrue(minimum.waitForExistence(timeout: 5))
        minimum.tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 5))
        minimum.typeText("6")
        XCTAssertEqual(minimum.value as? String, "6")
        let maximum = app.textFields["Maximum reps"]
        maximum.tap()
        maximum.typeText("8")
        XCTAssertEqual(maximum.value as? String, "8")
        let save = app.buttons["Save range"]
        XCTAssertTrue(save.isHittable)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Compact rep range above the keyboard"
        shot.lifetime = .keepAlways
        add(shot)
        app.buttons["Hide keyboard"].tap()
        XCTAssertTrue(app.keyboards.firstMatch.waitForNonExistence(timeout: 5))
        XCTAssertEqual(maximum.value as? String, "8")
        XCTAssertTrue(save.isHittable)
        save.tap()
        XCTAssertTrue(range.waitForExistence(timeout: 5))
        range.tap()
        XCTAssertEqual(app.textFields["Minimum reps"].value as? String, "6")
        XCTAssertEqual(app.textFields["Maximum reps"].value as? String, "8")
        app.buttons["Close rep range"].tap()
    }

    @MainActor
    func testProgramPathChoice() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18782/__test/start?paths=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 25))
        app.buttons["Today"].tap()
        let choose = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Choose a path Shared then split")).firstMatch
        XCTAssertTrue(choose.waitForExistence(timeout: 8), app.debugDescription)
        choose.tap()
        let split = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Split Pull")).firstMatch
        XCTAssertTrue(split.waitForExistence(timeout: 5), app.debugDescription)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Program paths in Sunday Night"
        shot.lifetime = .keepAlways
        add(shot)
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.12)).tap()
        XCTAssertFalse(split.exists)
        XCTAssertTrue(choose.exists)
        choose.tap()
        split.tap()
        app.buttons["Start workout"].tap()
        let check = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch
        XCTAssertTrue(check.waitForExistence(timeout: 8), app.debugDescription)
        app.buttons["Discard workout"].tap()
        app.buttons["Discard"].tap()
        XCTAssertTrue(choose.waitForExistence(timeout: 8), app.debugDescription)
        choose.tap()
        XCTAssertTrue(split.waitForExistence(timeout: 5))
        split.tap()
        app.buttons["Start workout"].tap()
        XCTAssertTrue(check.waitForExistence(timeout: 8))
        check.tap()
        app.buttons["Finish"].tap()
        XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 10))
        app.buttons["Today"].tap()
        let next = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Next: Legs")).firstMatch
        XCTAssertTrue(next.waitForExistence(timeout: 10), app.debugDescription)
        XCTAssertTrue(app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "2 of 3 workouts")).firstMatch.exists)
    }

    @MainActor
    func testSharedPopupDismissal() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18782/__test/start?timed=1&theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Today"].waitForExistence(timeout: 25))
        app.buttons["Today"].tap()
        let meal = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Test meal 1")).firstMatch
        XCTAssertTrue(meal.waitForExistence(timeout: 5))
        meal.tap()
        XCTAssertTrue(app.buttons["Close"].waitForExistence(timeout: 5))
        let recipeShot = XCTAttachment(screenshot: app.screenshot())
        recipeShot.name = "Compact recipe details"
        recipeShot.lifetime = .keepAlways
        add(recipeShot)
        let ingredients = app.descendants(matching: .any).matching(identifier: "Ingredients").firstMatch
        XCTAssertTrue(ingredients.waitForExistence(timeout: 5))
        ingredients.tap()
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "Test protein 1")).firstMatch.waitForExistence(timeout: 5))
        app.webViews.firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.5)).tap()
        XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
        app.buttons["Stats"].tap()
        app.buttons["Weights"].tap()
        app.buttons["Calendar"].tap()
        XCTAssertTrue(app.buttons["Close"].waitForExistence(timeout: 5))
        app.webViews.firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.5)).tap()
        XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
        app.buttons["Today"].tap()
        let workout = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push Flexible training")).firstMatch
        XCTAssertTrue(workout.waitForExistence(timeout: 5))
        workout.tap()
        XCTAssertTrue(app.buttons["Start workout"].waitForExistence(timeout: 5))
        app.webViews.firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.5)).tap()
        XCTAssertTrue(app.buttons["Start workout"].waitForNonExistence(timeout: 5))
    }

}
