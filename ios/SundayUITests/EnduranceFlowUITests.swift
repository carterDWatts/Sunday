import XCTest

final class EnduranceFlowUITests: XCTestCase {
    @MainActor func testAutomaticCoachingUpdate() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app=XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"]="http://127.0.0.1:18803/__test/fresh?goal=5k&starting=practice&distance_m=1609.344&units=imperial&backdate=7&coach=1&target_seconds=1200&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Cardio"].waitForExistence(timeout:25));app.buttons["Cardio"].tap()
            let update=app.buttons.matching(NSPredicate(format:"label CONTAINS %@","Plan updated")).firstMatch
            XCTAssertTrue(update.waitForExistence(timeout:15))
            let next=app.buttons.matching(NSPredicate(format:"label CONTAINS %@","Next run")).firstMatch
            if !next.isHittable {app.swipeDown()}
            next.tap()
            XCTAssertTrue(app.staticTexts["20:00 min/mi"].waitForExistence(timeout:5))
            app.buttons["Details"].tap()
            XCTAssertTrue(app.staticTexts.matching(NSPredicate(format:"label CONTAINS %@","Target time 15:00")).firstMatch.waitForExistence(timeout:5))
            app.coordinate(withNormalizedOffset:CGVector(dx:0.005,dy:0.4)).tap()
            if !update.isHittable {app.swipeUp()}
            update.tap()
            XCTAssertTrue(app.staticTexts["I shortened your next runs to 0.75 mile after the difficult mile."].waitForExistence(timeout:5))
            let shot=XCTAttachment(screenshot:app.screenshot());shot.name="Automatic coaching \(theme)";shot.lifetime = .keepAlways;add(shot)
            app.coordinate(withNormalizedOffset:CGVector(dx:0.005,dy:0.4)).tap()
            XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout:5))
            app.buttons["Chat"].tap()
            XCTAssertTrue(app.staticTexts["I shortened your next runs to 0.75 mile after the difficult mile."].waitForExistence(timeout:10))
            XCTAssertFalse(app.buttons["Edit message"].exists)
            app.terminate()
        }
    }
    @MainActor func testBeginnerProgramAndChatSetup() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18803/__test/fresh?pace=1&units=imperial&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Cardio"].waitForExistence(timeout: 25))
            app.buttons["Cardio"].tap()
            let next = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Next run")).firstMatch
            XCTAssertTrue(next.waitForExistence(timeout: 25))
            XCTAssertTrue(next.label.contains("Run 1 min × 8"))
            XCTAssertFalse(app.buttons["Set goal"].exists)
            let program = XCTAttachment(screenshot: app.screenshot())
            program.name = "Beginner program \(theme)"; program.lifetime = .keepAlways; add(program)
            let adjust = app.buttons["Adjust in chat"]
            if !adjust.isHittable { app.swipeUp() }
            XCTAssertTrue(adjust.waitForExistence(timeout: 10)); adjust.tap()
            let message = app.textViews["Message Sunday"]
            XCTAssertTrue(message.waitForExistence(timeout: 10))
            XCTAssertEqual(message.value as? String, "Help me adjust my running program.")
            XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 10))
            message.typeText(" I run two miles.")
            let handoff = XCTAttachment(screenshot: app.screenshot())
            handoff.name = "Cardio chat \(theme)"; handoff.lifetime = .keepAlways; add(handoff)
            // Backgrounding retains the unsent message; the handoff never sends it.
            XCUIDevice.shared.press(.home); app.activate()
            XCTAssertTrue(app.buttons["Cardio"].waitForExistence(timeout: 10))
            app.buttons["Cardio"].tap()
            if !adjust.isHittable { app.swipeUp() }
            adjust.tap()
            XCTAssertEqual(message.value as? String, "Help me adjust my running program. I run two miles.")
            app.terminate()
        }
    }
    @MainActor func testPausedOneMilePractice() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18803/__test/fresh?goal=5k&starting=practice&distance_m=1609.344&units=imperial&paused=1&theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Cardio"].waitForExistence(timeout: 25)); app.buttons["Cardio"].tap()
            XCTAssertTrue(app.buttons["Resume"].waitForExistence(timeout: 15))
            XCTAssertTrue(app.staticTexts["Repeat 1 mi"].exists)
            let rule=app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "0 of 3 comfortable runs")).firstMatch
            XCTAssertTrue(rule.waitForExistence(timeout: 10)); rule.tap()
            XCTAssertTrue(app.staticTexts["3 consecutive comfortable runs"].waitForExistence(timeout: 5))
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.005, dy: 0.4)).tap()
            XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
            let shot=XCTAttachment(screenshot: app.screenshot()); shot.name="One-mile practice \(theme)";shot.lifetime = .keepAlways;add(shot)
            XCTAssertTrue(app.buttons["Resume"].exists)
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
