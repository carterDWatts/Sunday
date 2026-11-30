import XCTest

final class EnduranceFlowUITests: XCTestCase {
    @MainActor func testGoalFromRecentRun() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18803/__test/fresh?pace=1&units=imperial&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Cardio"].waitForExistence(timeout: 25))
            app.buttons["Cardio"].tap()
            XCTAssertTrue(app.buttons["Set goal"].waitForExistence(timeout: 25))
            app.buttons["Set goal"].tap()
            app.buttons["Next"].tap()
            let recent = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Use recent continuous run")).firstMatch
            XCTAssertTrue(recent.waitForExistence(timeout: 10)); recent.tap()
            let distance = app.textFields["Distance (mi)"]
            XCTAssertTrue(distance.waitForExistence(timeout: 5))
            app.buttons["Next"].tap()
            XCTAssertTrue(app.staticTexts["Run 1.3 mi"].waitForExistence(timeout: 10))
            let setup = XCTAttachment(screenshot: app.screenshot())
            setup.name = "Goal setup \(theme)"; setup.lifetime = .keepAlways; add(setup)
            app.buttons["Start goal"].tap()
            let next = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Next run")).firstMatch
            XCTAssertTrue(next.waitForExistence(timeout: 15))
            XCTAssertTrue(next.label.contains("Run 1.3 mi"))
            XCTAssertTrue(app.staticTexts["Building distance"].exists)
            XCTAssertTrue(app.staticTexts["2 mi continuous"].exists)
            let program = XCTAttachment(screenshot: app.screenshot())
            program.name = "Program route \(theme)"; program.lifetime = .keepAlways; add(program)
            XCTAssertTrue(next.label.contains("9:45–10:15 min/mi"))
            next.tap()
            XCTAssertTrue(app.staticTexts["9:45–10:15 min/mi"].waitForExistence(timeout: 5))
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.005, dy: 0.4)).tap()
            XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
            app.terminate()
        }
    }
    @MainActor func testPlanPreviewReviewAndReturnToToday() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18803/__test/fresh?active=1&lifting=1&pace=1&units=imperial&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Cardio"].waitForExistence(timeout: 25))
            app.buttons["Cardio"].tap()
            // Let an installed offline shell update before opening an overlay.
            let learnedTarget = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "9:45–10:15 min/mi")).firstMatch
            XCTAssertTrue(learnedTarget.waitForExistence(timeout: 25))
            app.buttons["Today"].tap()
            let plannedRun = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Run 1 min × 8")).firstMatch
            XCTAssertTrue(plannedRun.waitForExistence(timeout: 10)); plannedRun.tap()
            XCTAssertTrue(app.staticTexts["9:45–10:15 min/mi"].waitForExistence(timeout: 5))
            app.buttons["Details"].tap()
            XCTAssertTrue(app.staticTexts["Warm-up walk"].waitForExistence(timeout: 5))
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.005, dy: 0.4)).tap()
            XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
            app.buttons["Cardio"].tap()
            let next = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Next run")).firstMatch
            XCTAssertTrue(next.waitForExistence(timeout: 10)); next.tap()
            XCTAssertTrue(app.staticTexts["9:45–10:15 min/mi"].waitForExistence(timeout: 5))
            app.buttons["Details"].tap()
            XCTAssertTrue(app.staticTexts["Warm-up walk"].waitForExistence(timeout: 5))
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.005, dy: 0.4)).tap()
            XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
            app.buttons["+ Log"].tap()
            let distance = app.textFields["Distance (mi)"]
            XCTAssertTrue(distance.waitForExistence(timeout: 5)); distance.tap(); distance.typeText("2.5")
            let duration = app.textFields["Moving time (min)"]
            duration.tap(); duration.typeText("30")
            app.buttons["Save"].tap()
            let review = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Review run")).firstMatch
            XCTAssertTrue(review.waitForExistence(timeout: 10)); review.tap()
            app.staticTexts["As planned"].tap()
            app.staticTexts["Kinda easy"].tap()
            app.staticTexts["No walking in the recorded activity"].tap()
            app.buttons["Save"].tap()
            let following = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Next run")).firstMatch
            XCTAssertTrue(following.waitForExistence(timeout: 10))
            XCTAssertTrue(following.label.contains("10:40–11:20 min/mi"))
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Endurance \(theme)"; shot.lifetime = .keepAlways; add(shot)
            app.buttons["Today"].tap()
            let completed = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Completed")).firstMatch
            XCTAssertTrue(completed.waitForExistence(timeout: 10))
            app.terminate()
        }
    }
}
