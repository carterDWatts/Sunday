import XCTest

final class StravaFlowUITests: XCTestCase {
    @MainActor func testImportedRunsAndOverlayDismissal() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18801/__test/start?theme=\(theme)"
            app.launch()
            let account = app.buttons["Account"]
            XCTAssertTrue(account.waitForExistence(timeout: 20)); account.tap()
            let connection = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Strava")).firstMatch
            XCTAssertTrue(connection.waitForExistence(timeout: 10)); connection.tap()
            XCTAssertTrue(app.staticTexts["Automatic imports on"].waitForExistence(timeout: 10))
            XCTAssertTrue(app.staticTexts["Trail run"].exists)
            app.buttons["Sync now"].tap()
            XCTAssertTrue(app.staticTexts["Automatic imports on"].waitForExistence(timeout: 10))
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Strava \(theme)"; shot.lifetime = .keepAlways; add(shot)
            app.buttons["Close"].tap()
            XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
            connection.tap()
            XCTAssertTrue(app.buttons["Close"].waitForExistence(timeout: 5))
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.005, dy: 0.5)).tap()
            XCTAssertTrue(app.buttons["Close"].waitForNonExistence(timeout: 5))
            XCTAssertTrue(connection.isHittable)
            app.terminate()
        }
    }
}
