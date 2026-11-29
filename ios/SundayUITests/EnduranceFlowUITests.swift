import XCTest

final class EnduranceFlowUITests: XCTestCase {
    @MainActor func testPlanPreviewReviewAndReturnToToday() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18803/__test/start?active=1&lifting=1&pace=1&units=imperial&theme=\(theme)"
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
            let next = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Run 1 of 27")).firstMatch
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
            let following = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Run 2 of 27")).firstMatch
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
