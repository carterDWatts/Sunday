import XCTest

final class PairedWatchTests: XCTestCase {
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
        complete.tap()
        XCTAssertTrue(app.staticTexts["1 of 3 sets"].waitForExistence(timeout: 10))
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

