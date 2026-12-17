import XCTest

final class OfflineWorkoutUITests: XCTestCase {
    func network(_ offline:Bool) {
        let done=expectation(description:"Set test network")
        URLSession.shared.dataTask(with:URL(string:"http://127.0.0.1:18767/__test/network?offline=\(offline ? 1 : 0)")!) { _,_,_ in done.fulfill() }.resume()
        wait(for:[done],timeout:5)
    }
    @MainActor func testOneDayWorkoutSwapAndValuesChoice() {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18767/__test/start?timed=1&theme=evil-winter"
        app.launch()
        let today = app.buttons["Today"]
        XCTAssertTrue(today.waitForExistence(timeout: 25))
        today.tap()
        app.buttons["Workout schedule options"].tap()
        app.buttons["Swap workout"].tap()
        app.buttons["Legs"].tap()
        app.buttons["Start workout"].tap()
        let check = app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch
        XCTAssertTrue(check.waitForExistence(timeout: 10))
        check.tap()
        app.buttons["Options for Bench Press"].firstMatch.tap()
        app.buttons["Add warm-up set"].tap()
        app.buttons["Finish"].tap()
        let values = app.buttons["Update values only"]
        XCTAssertTrue(values.waitForExistence(timeout: 10))
        XCTAssertTrue(app.buttons["Update template & values"].exists)
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = "Choose which template changes to keep"
        shot.lifetime = .keepAlways
        add(shot)
        values.tap()
        XCTAssertTrue(values.waitForNonExistence(timeout: 10))
        XCTAssertTrue(app.staticTexts["Workout complete"].waitForExistence(timeout: 5))
        app.buttons["Done"].tap()
    }
    @MainActor func testTemplateChoiceRequiredBeforeFinish() {
        continueAfterFailure = false
        for theme in ["sunday", "evil-winter"] {
            let app = XCUIApplication()
            app.launchEnvironment["SUNDAY_TEST_URL"] = "http://127.0.0.1:18767/__test/start?theme=\(theme)"
            app.launch()
            XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25))
            app.buttons["Train"].tap()
            let push = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push")).firstMatch
            push.tap()
            app.buttons["Start workout"].tap()
            app.buttons["Set 1 options"].tap()
            app.buttons["Drop set"].tap()
            app.descendants(matching: .any).matching(identifier: "Complete Bench Press set 1").firstMatch.tap()
            app.buttons["Finish"].tap()
            let update = app.buttons["Update template & values"]
            XCTAssertTrue(update.waitForExistence(timeout: 10))
            XCTAssertFalse(app.buttons["Decide later"].exists)
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.04, dy: 0.18)).tap()
            XCTAssertTrue(update.exists)
            XCTAssertFalse(app.staticTexts["Workout complete"].exists)
            app.buttons["Back to workout"].tap()
            XCTAssertTrue(app.buttons["Finish"].waitForExistence(timeout: 5))
            app.buttons["Finish"].tap()
            app.buttons["Keep template as is"].tap()
            XCTAssertTrue(app.staticTexts["Workout complete"].waitForExistence(timeout: 5))
            app.buttons["Done"].tap()
            app.buttons["Train"].tap()
            XCTAssertTrue(push.waitForExistence(timeout: 5))
            XCTAssertFalse(app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Review template changes")).firstMatch.exists)
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "Train after keeping the template in \(theme)"
            shot.lifetime = .keepAlways
            add(shot)
            app.terminate()
        }
    }

    @MainActor func testColdOfflineWorkoutAndRecovery() {
        continueAfterFailure=false
        network(false)
        defer { network(false) }
        let app=XCUIApplication()
        app.launchEnvironment["SUNDAY_TEST_URL"]="http://127.0.0.1:18767/__test/start?theme=evil-winter"
        app.launch()
        XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout:25))
        app.buttons["Train"].tap()
        app.buttons.matching(NSPredicate(format:"label BEGINSWITH %@","Push")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        XCTAssertTrue(app.buttons["Set 1 options"].waitForExistence(timeout:5))
        app.buttons["Set 1 options"].tap()
        let compactShot=XCTAttachment(screenshot:app.screenshot());compactShot.name="Compact set popover";compactShot.lifetime = .keepAlways;add(compactShot)
        XCTAssertLessThan(app.buttons["Warm-up"].frame.width,300)
        app.buttons["Warm-up"].tap()
        app.buttons["Set 1 options"].tap()
        app.buttons["Drop set"].tap()
        app.buttons["Set 1 options"].tap()
        app.buttons["RPE"].tap()
        app.descendants(matching:.any).matching(identifier:"RPE 8 out of 10").firstMatch.tap()
        // Wait for service-worker installation and the initial acknowledged save.
        let ready=expectation(description:"Allow initial cache to settle")
        DispatchQueue.main.asyncAfter(deadline:.now()+4) { ready.fulfill() }
        wait(for:[ready],timeout:6)
        network(true);app.terminate()
        app.launchEnvironment["SUNDAY_TEST_URL"]="http://127.0.0.1:18767/"
        app.launch()
        XCTAssertTrue(app.buttons["Resume workout"].waitForExistence(timeout:25),app.debugDescription)
        app.buttons["Resume workout"].tap()
        let complete=app.descendants(matching:.any).matching(identifier:"Complete Bench Press set 1").firstMatch
        XCTAssertTrue(complete.waitForExistence(timeout:5));complete.tap()
        XCTAssertTrue(app.buttons["Add 10 seconds"].waitForExistence(timeout:5))
        XCTAssertEqual(app.keyboards.count,0)
        let shot=XCTAttachment(screenshot:app.screenshot());shot.name="Offline workout after cold launch";shot.lifetime = .keepAlways;add(shot)
        app.buttons["Finish"].tap()
        XCTAssertTrue(app.buttons["Update template & values"].waitForExistence(timeout:10))
        app.buttons["Update template & values"].tap()
        app.buttons["Done"].tap()
        XCTAssertTrue(app.buttons["Finish"].waitForNonExistence(timeout:15))
        app.terminate();app.launch()
        let pending=app.buttons.matching(NSPredicate(format:"label BEGINSWITH %@","1 workout saved on this device")).firstMatch
        XCTAssertTrue(pending.waitForExistence(timeout:25),app.debugDescription)
        network(false);pending.tap()
        XCTAssertTrue(pending.waitForNonExistence(timeout:15),app.debugDescription)
        XCTAssertFalse(app.buttons["Resume workout"].exists)
        let update=app.buttons.matching(NSPredicate(format:"label CONTAINS %@","Template update waiting to sync")).firstMatch
        XCTAssertTrue(update.waitForNonExistence(timeout:15))
        app.buttons.matching(NSPredicate(format:"label BEGINSWITH %@","Push")).firstMatch.tap()
        app.buttons["Start workout"].tap()
        XCTAssertTrue(app.buttons["Set 1 options"].waitForExistence(timeout:5))
        app.buttons["Set 1 options"].tap()
        XCTAssertTrue(app.buttons.matching(NSPredicate(format:"label BEGINSWITH %@","Drop set")).firstMatch.exists)
        XCTAssertTrue(app.buttons["RPE"].exists)
        let templateShot=XCTAttachment(screenshot:app.screenshot());templateShot.name="RPE and saved set tools";templateShot.lifetime = .keepAlways;add(templateShot)
    }
}
