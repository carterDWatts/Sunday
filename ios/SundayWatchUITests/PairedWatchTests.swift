import XCTest

final class PairedWatchTests: XCTestCase {
    @MainActor private func capture(_ app: XCUIApplication, _ name: String) {
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor func testRestNotificationAfterLeavingWatchWorkout() throws {
        #if targetEnvironment(simulator)
        let app = XCUIApplication()
        app.launchArguments = ["-disconnected-workout-test"]
        app.launch()
        capture(app, "Watch Today Night")
        app.swipeLeft()
        let routine = app.buttons.containing(NSPredicate(format: "label CONTAINS %@", "Watch timer fixture")).firstMatch
        guard routine.waitForExistence(timeout: 5) else { throw XCTSkip("Cache the short-timer fixture for this test.") }
        routine.tap()
        app.buttons["Start workout"].tap()
        app.buttons["Complete set"].tap()
        allowNotifications()
        XCTAssertTrue(app.buttons["Add ten seconds"].waitForExistence(timeout: 4))
        capture(app, "Watch Lifting Night")
        XCUIDevice.shared.press(.home)
        let shell = XCUIApplication(bundleIdentifier: "com.apple.Carousel")
        XCTAssertTrue(shell.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] %@", "Rest complete")).firstMatch.waitForExistence(timeout: 55))
        #else
        throw XCTSkip("Requires the paired simulator fixture.")
        #endif
    }

    @MainActor private func reveal(_ control: XCUIElement, in app: XCUIApplication) {
        let height = app.frame.height
        for _ in 0..<6 {
            let frame = control.frame
            let start = app.coordinate(withNormalizedOffset: CGVector(dx: 0.47, dy: 0.67))
            let step: CGFloat
            if frame.maxY > height - 12 { step = -0.17 }
            else if frame.minY < 42 { step = 0.17 }
            else { return }
            let end = app.coordinate(withNormalizedOffset: CGVector(dx: 0.47, dy: 0.67 + step))
            start.press(forDuration: 0.05, thenDragTo: end, withVelocity: .slow, thenHoldForDuration: 0.15)
        }
    }

    @MainActor func testLongNamesAndSetLayout() throws {
        let app = XCUIApplication()
        app.launchArguments = ["-disconnected-workout-test"]
        app.launch()
        app.swipeLeft()
        let name = "Chest, shoulders and triceps with accessories"
        let tile = app.buttons[name]
        guard tile.waitForExistence(timeout: 4) else { throw XCTSkip("Cache the watch=layout fixture first.") }
        for _ in 0..<3 where !tile.isHittable { app.swipeUp() }
        XCTAssertTrue(app.frame.contains(tile.frame))
        capture(app, "Long template in library")
        tile.tap()
        let title = app.staticTexts["routinePreviewTitle"]
        XCTAssertTrue(title.waitForExistence(timeout: 4))
        XCTAssertEqual(title.label, name)
        XCTAssertTrue(app.frame.contains(title.frame))
        capture(app, "Long template preview")
        app.buttons["Start workout"].tap()
        let edit = app.buttons["Edit set values"]
        XCTAssertTrue(edit.waitForExistence(timeout: 4))
        reveal(edit, in: app)
        XCTAssertTrue(app.frame.contains(edit.frame))
        capture(app, "Active set")
        edit.tap()
        XCTAssertTrue(app.staticTexts["Reps"].waitForExistence(timeout: 5))
        app.buttons["Save"].tap()
        app.buttons["Complete set"].tap()
        allowNotifications()
        let plus = app.buttons["Add ten seconds"]
        XCTAssertTrue(plus.waitForExistence(timeout: 4))
        reveal(plus, in: app)
        capture(app, "Rest under completed set")
        plus.tap()
        app.buttons["Skip"].tap()
        XCTAssertFalse(app.buttons["Add ten seconds"].exists)
    }

    @MainActor private func allowNotifications() {
        let system = XCUIApplication(bundleIdentifier: "com.apple.Carousel")
        let allow = system.buttons["Allow"]
        if allow.waitForExistence(timeout: 1) { allow.tap() }
    }

    @MainActor func testStartAndFinishAwayFromPhone() throws {
        #if targetEnvironment(simulator)
        let app = XCUIApplication()
        app.launchArguments = ["-disconnected-workout-test"]
        app.launch()
        app.swipeLeft()
        let routine = app.buttons.containing(NSPredicate(format: "label CONTAINS %@", "Watch fixture press")).firstMatch
        guard routine.waitForExistence(timeout: 5) else { throw XCTSkip("Cache a disposable Watch library before the disconnected test.") }
        routine.tap()
        app.buttons["Start workout"].tap()
        XCTAssertTrue(app.staticTexts["0 of 3 sets"].waitForExistence(timeout: 4))
        app.buttons["Complete set"].tap()
        allowNotifications()
        XCTAssertTrue(app.staticTexts["1 of 3 sets"].waitForExistence(timeout: 4))
        app.terminate()
        app.launch()
        XCTAssertTrue(app.staticTexts["1 of 3 sets"].waitForExistence(timeout: 5))
        let skip = app.buttons["Skip"]
        if skip.isHittable { skip.tap() }
        let finish = app.buttons["Finish workout"]
        for _ in 0..<3 where !finish.isHittable { app.swipeUp() }
        finish.tap()
        app.buttons["Save workout"].tap()
        XCTAssertTrue(routine.waitForExistence(timeout: 4))
        app.terminate()
        app.launchArguments = []
        app.launch()
        #else
        throw XCTSkip("Requires a paired simulator fixture.")
        #endif
    }

    @MainActor func testPairedWorkoutAndToday() throws {
        #if targetEnvironment(simulator)
        let app = XCUIApplication()
        app.launch()
        // Only exercise the disposable paired-phone fixture.
        let fixture = app.staticTexts["Watch fixture press"]
        if !fixture.waitForExistence(timeout: 6) { app.swipeLeft() }
        XCTAssertTrue(fixture.waitForExistence(timeout: 15))
        guard fixture.exists else { return }
        XCTAssertTrue(app.staticTexts["0 of 3 sets"].exists)
        let complete = app.buttons["Complete set"]
        allowNotifications()
        complete.tap()
        XCTAssertTrue(app.staticTexts["1 of 3 sets"].waitForExistence(timeout: 10))
        allowNotifications()
        capture(app, "Watch Lifting Morning")
        let plus = app.buttons["Add ten seconds"]
        XCTAssertTrue(plus.waitForExistence(timeout: 5))
        for button in [plus, app.buttons["Subtract ten seconds"], app.buttons["Skip"]] {
            let ready = XCTNSPredicateExpectation(predicate: NSPredicate(format: "enabled == true AND hittable == true"), object: button)
            XCTAssertEqual(XCTWaiter.wait(for: [ready], timeout: 12), .completed)
            button.tap()
        }
        let stopped = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: plus)
        XCTAssertEqual(XCTWaiter.wait(for: [stopped], timeout: 12), .completed)
        app.swipeRight()
        let calories = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS[c] %@", "Calories")).firstMatch
        XCTAssertTrue(calories.waitForExistence(timeout: 5))
        capture(app, "Watch Today Morning")
        let food = app.buttons["Log food"]
        for _ in 0..<4 where !food.isHittable { app.swipeUp() }
        XCTAssertTrue(food.isHittable)
        food.tap()
        XCTAssertFalse(app.buttons["Send to Sunday"].exists)
        #else
        throw XCTSkip("Requires a simulated phone and watch.")
        #endif
    }
}
