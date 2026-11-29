import XCTest

final class NativeUITests: XCTestCase {
  @MainActor private func launch(_ name: String, night: Bool = true, active: Bool = false)
    -> XCUIApplication
  {
    continueAfterFailure = false
    let app = XCUIApplication()
    app.launchEnvironment["SUNDAY_TEST_URL"] =
      "http://127.0.0.1:18769/__test/start?case=\(name)-\(UUID().uuidString)&theme=\(night ? "evil-winter" : "sunday")&active=\(active ? 1 : 0)"
    app.launchEnvironment["SUNDAY_VOICE_UI_TEST"] = "1"
    app.launch()
    XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 25), app.debugDescription)
    XCTAssertEqual(app.webViews.count, 0, "Every app surface must render natively")
    return app
  }
  @MainActor private func start(_ app: XCUIApplication) {
    app.buttons["Train"].tap()
    let tile = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push day"))
      .firstMatch
    XCTAssertTrue(tile.waitForExistence(timeout: 8), app.debugDescription)
    tile.tap()
    let start = app.buttons["Start workout"].firstMatch
    XCTAssertTrue(start.waitForExistence(timeout: 5))
    XCTAssertFalse(app.textFields["Template name"].exists)
    start.tap()
    XCTAssertTrue(
      app.buttons["Complete Bench Press set 1"].waitForExistence(timeout: 10), app.debugDescription)
  }
  @MainActor private func snap(_ app: XCUIApplication, _ name: String) {
    let a = XCTAttachment(screenshot: app.screenshot())
    a.name = name
    a.lifetime = .keepAlways
    add(a)
  }
  @MainActor private func eventually(
    _ condition: @escaping () -> Bool, timeout: Double = 8, file: StaticString = #filePath,
    line: UInt = #line
  ) {
    XCTAssertEqual(
      XCTWaiter.wait(
        for: [
          XCTNSPredicateExpectation(predicate: NSPredicate { _, _ in condition() }, object: nil)
        ], timeout: timeout), .completed, file: file, line: line)
  }
  @MainActor func testChatDraftAndDeliveryAcrossTabs() {
    let app = launch("chat")
    let input =
      app.textViews["Message Sunday"].exists
      ? app.textViews["Message Sunday"] : app.textFields["Message Sunday"]
    XCTAssertTrue(input.waitForExistence(timeout: 5), app.debugDescription)
    input.tap()
    input.typeText("Native chat regression")
    XCTAssertFalse(app.buttons["Today"].exists, "Navigation should not sit above the keyboard")
    app.staticTexts["Ready when you are."].tap()
    eventually { app.buttons["Today"].exists }
    app.buttons["Today"].tap()
    app.buttons["Chat"].tap()
    XCTAssertEqual(input.value as? String, "Native chat regression")
    app.buttons["Send message"].tap()
    let sent = app.staticTexts["Native chat regression"]
    XCTAssertTrue(sent.waitForExistence(timeout: 2))
    for _ in 0..<8 {
      XCTAssertTrue(sent.exists)
      RunLoop.current.run(until: Date().addingTimeInterval(0.4))
    }
    XCTAssertTrue(
      app.staticTexts["Got it. Your message stayed in the conversation."].waitForExistence(
        timeout: 12))
    XCTAssertEqual(app.staticTexts.matching(identifier: "Native chat regression").count, 1)
    snap(app, "Native chat delivery")
  }
  @MainActor func testCheckPermutationsPreserveNeighborValuesAndTimer() {
    let app = launch("checks")
    start(app)
    let reps1 = app.buttons["Bench Press set 1 reps"]
    let reps2 = app.buttons["Bench Press set 2 reps"]
    let check1 = app.buttons["Complete Bench Press set 1"]
    let check2 = app.buttons["Complete Bench Press set 2"]
    reps2.tap()
    app.buttons["9"].tap()
    app.buttons["Done"].tap()
    eventually { reps2.value as? String == "9" }
    XCTAssertEqual(reps1.value as? String, "12")
    check2.tap()
    eventually { check2.value as? String == "1" }
    XCTAssertEqual(check1.value as? String, "0")
    XCTAssertEqual(reps1.value as? String, "12")
    XCTAssertEqual(reps2.value as? String, "9")
    XCTAssertTrue(app.buttons["+10s"].exists)
    app.buttons["+10s"].tap()
    app.buttons["−10s"].tap()
    check1.tap()
    eventually { check1.value as? String == "1" }
    check2.tap()
    eventually { check2.value as? String == "0" }
    XCTAssertEqual(reps2.value as? String, "9")
    XCTAssertTrue(app.buttons["Minimize workout"].exists)
    XCTAssertFalse(app.buttons["Save completed workout"].exists)
    XCTAssertNotEqual(app.staticTexts["workout-elapsed"].label, "0:00")
    snap(app, "Inline timer and stable set rows")
    app.buttons["Minimize workout"].tap()
    app.buttons["Today"].tap()
    XCTAssertTrue(app.buttons["Resume workout"].exists)
    app.buttons["Resume workout"].tap()
    XCTAssertTrue(check1.waitForExistence(timeout: 5))
    XCTAssertEqual(check1.value as? String, "1")
    XCTAssertEqual(reps2.value as? String, "9")
  }
  @MainActor func testKeypadReplacesRatherThanAppendsAndPreviousCopiesBoth() {
    let app = launch("keypad", night: false)
    start(app)
    let weight = app.buttons["Bench Press set 1 weight"]
    let reps = app.buttons["Bench Press set 1 reps"]
    weight.tap()
    XCTAssertFalse(app.keyboards.firstMatch.exists)
    app.buttons["8"].tap()
    app.buttons["0"].tap()
    app.buttons["Delete digit"].tap()
    app.buttons["5"].tap()
    app.buttons["Done"].tap()
    eventually { weight.value as? String == "85" }
    reps.tap()
    app.buttons["8"].tap()
    app.buttons["Done"].tap()
    eventually { reps.value as? String == "8" }
    app.buttons["Apply previous to Bench Press set 1"].tap()
    eventually { weight.value as? String == "100" && reps.value as? String == "12" }
    snap(app, "Sunday Morning native workout")
  }
  @MainActor func testDiscardThenStartAgainDoesNotFinishWorkout() {
    let app = launch("discard")
    start(app)
    app.buttons["Complete Bench Press set 1"].tap()
    app.swipeUp()
    let discard = app.buttons["Discard workout"].firstMatch
    XCTAssertTrue(discard.waitForExistence(timeout: 5))
    discard.tap()
    RunLoop.current.run(until: Date().addingTimeInterval(0.7))
    let confirm = app.buttons.matching(identifier: "Discard workout").allElementsBoundByIndex.first(
      where: { $0.isHittable })!
    XCTAssertTrue(confirm.waitForExistence(timeout: 4))
    confirm.tap()
    eventually { !app.buttons["Resume workout"].exists && !app.buttons["Minimize workout"].exists }
    XCTAssertFalse(app.alerts.firstMatch.exists, app.debugDescription)
    start(app)
    XCTAssertEqual(app.buttons["Complete Bench Press set 1"].value as? String, "0")
  }
  @MainActor func testExplicitFinishClosesSessionAndAdvancesProgram() {
    let app = launch("finish", active: true)
    start(app)
    app.buttons["Complete Bench Press set 1"].tap()
    eventually { app.buttons["Finish"].isEnabled }
    app.buttons["Finish"].tap()
    let save = app.buttons["Save completed workout"]
    XCTAssertTrue(save.waitForExistence(timeout: 5))
    save.tap()
    eventually { !app.buttons["Resume workout"].exists && !app.buttons["Minimize workout"].exists }
    app.buttons["Today"].tap()
    XCTAssertTrue(
      app.staticTexts["Next: Pull day"].waitForExistence(timeout: 8), app.debugDescription)
    snap(app, "Today after program advancement")
  }
  @MainActor func testFoodSwipeAndSharedStats() {
    let app = launch("food", night: false)
    app.buttons["Today"].tap()
    let meal = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "protein")).firstMatch
    XCTAssertTrue(meal.waitForExistence(timeout: 5), app.debugDescription)
    snap(app, "Sunday Morning Today")
    meal.swipeRight(velocity: .slow)
    let eaten = app.buttons["Eaten"]
    if eaten.waitForExistence(timeout: 2) { eaten.tap() }
    eventually { !meal.exists }
    XCTAssertFalse(app.alerts.firstMatch.exists, app.debugDescription)
    app.buttons["Stats"].tap()
    XCTAssertTrue(app.staticTexts["Protein"].waitForExistence(timeout: 5))
    snap(app, "Shared nutrition charts")
  }
  @MainActor func testProgramEditorAndActivationAreNativeSheets() {
    let app = launch("program")
    app.buttons["Train"].tap()
    app.buttons["Manage"].tap()
    XCTAssertTrue(
      app.staticTexts["Flexible training"].waitForExistence(timeout: 5), app.debugDescription)
    snap(app, "Native program management")
    app.buttons["sheet-close"].firstMatch.tap()
    snap(app, "After closing Programs")
    eventually { app.buttons["New template"].isHittable }
    app.buttons["New template"].tap()
    XCTAssertTrue(app.textFields["Template name"].waitForExistence(timeout: 5))
    app.buttons["Add Exercise"].tap()
    XCTAssertTrue(
      app.navigationBars["Add exercise"].waitForExistence(timeout: 8), app.debugDescription)
    XCTAssertEqual(app.webViews.count, 0)
    snap(app, "Native movement picker")
  }
  @MainActor func testWorkoutSurvivesRelaunchWithTimerAndValues() {
    let app = launch("relaunch")
    start(app)
    let weight = app.buttons["Bench Press set 2 weight"]
    weight.tap()
    app.buttons["9"].tap()
    app.buttons["5"].tap()
    app.buttons["Done"].tap()
    eventually { weight.value as? String == "95" }
    app.buttons["Complete Bench Press set 2"].tap()
    eventually { app.buttons["+10s"].exists }
    app.terminate()
    app.launch()
    XCTAssertTrue(app.buttons["Resume workout"].waitForExistence(timeout: 20))
    app.buttons["Resume workout"].tap()
    XCTAssertTrue(weight.waitForExistence(timeout: 6))
    XCTAssertEqual(weight.value as? String, "95")
    XCTAssertEqual(app.buttons["Complete Bench Press set 2"].value as? String, "1")
    XCTAssertTrue(app.buttons["+10s"].exists)
  }
  @MainActor func testVoiceControlsStopOnNavigation() {
    let app = launch("voice")
    app.buttons["Start voice conversation"].tap()
    XCTAssertTrue(app.staticTexts["Listening"].waitForExistence(timeout: 5))
    app.buttons["Mute microphone"].tap()
    XCTAssertTrue(app.staticTexts["Microphone muted"].waitForExistence(timeout: 3))
    app.buttons["Unmute microphone"].tap()
    XCTAssertTrue(app.staticTexts["Listening"].waitForExistence(timeout: 3))
    app.buttons["Today"].tap()
    app.buttons["Chat"].tap()
    XCTAssertTrue(app.buttons["Start voice conversation"].waitForExistence(timeout: 5))
    XCTAssertFalse(app.staticTexts["Listening"].exists)
  }
  @MainActor func testRestEntryDoesNotOpenSystemKeyboardOrZoom() {
    let app = launch("rest")
    start(app)
    let before = app.buttons["Bench Press set 1 weight"].frame
    app.buttons["2:00"].firstMatch.tap()
    XCTAssertTrue(app.buttons["Done"].waitForExistence(timeout: 3))
    XCTAssertFalse(app.keyboards.firstMatch.exists)
    app.buttons["1"].tap()
    app.buttons["3"].tap()
    app.buttons["0"].tap()
    app.buttons["Done"].tap()
    XCTAssertTrue(app.buttons["1:30"].waitForExistence(timeout: 4))
    XCTAssertEqual(app.buttons["Bench Press set 1 weight"].frame.width, before.width, accuracy: 1)
    app.buttons["Complete Bench Press set 1"].tap()
    XCTAssertTrue(app.buttons["+10s"].waitForExistence(timeout: 4))
    app.buttons["Skip"].tap()
    XCTAssertTrue(app.buttons["1:30"].waitForExistence(timeout: 4))
    XCTAssertEqual(app.buttons["Complete Bench Press set 1"].value as? String, "1")
  }
  @MainActor func testSharedSheetsDismissOutsideAndByDragging() {
    let app = launch("sheets")
    app.buttons["Train"].tap()
    app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push day")).firstMatch.tap()
    XCTAssertTrue(app.buttons["Start workout"].waitForExistence(timeout: 5))
    app.coordinate(withNormalizedOffset: CGVector(dx: 0.05, dy: 0.10)).tap()
    eventually { !app.buttons["Start workout"].exists }
    app.buttons["Today"].tap()
    app.buttons.matching(NSPredicate(format: "label CONTAINS %@", "Seasoned chicken thighs"))
      .firstMatch.tap()
    XCTAssertTrue(app.staticTexts["Recipe"].waitForExistence(timeout: 5))
    app.coordinate(withNormalizedOffset: CGVector(dx: 0.05, dy: 0.10)).tap()
    eventually { !app.staticTexts["Recipe"].exists }
    app.buttons["Stats"].tap()
    app.buttons["Weights"].tap()
    app.buttons["Calendar"].tap()
    XCTAssertTrue(app.staticTexts["Workout calendar"].waitForExistence(timeout: 5))
    app.coordinate(withNormalizedOffset: CGVector(dx: 0.05, dy: 0.10)).tap()
    eventually { !app.staticTexts["Workout calendar"].exists }
  }
  @MainActor func testProgressionOfferAppliesOnlyOnAcceptance() {
    let app = launch("progression")
    start(app)
    XCTAssertEqual(app.buttons["Bench Press set 1 weight"].value as? String, "100")
    let apply = app.buttons["Apply"]
    XCTAssertTrue(apply.waitForExistence(timeout: 5), app.debugDescription)
    apply.tap()
    eventually { app.buttons["Bench Press set 1 weight"].value as? String == "105" }
    XCTAssertEqual(app.buttons["Bench Press set 2 reps"].value as? String, "8")
    app.buttons["Complete Bench Press set 1"].tap()
    app.buttons["Bench Press set 2 reps"].tap()
    app.buttons["7"].tap()
    app.buttons["Done"].tap()
    app.buttons["Complete Bench Press set 2"].tap()
    XCTAssertTrue(apply.waitForExistence(timeout: 5))
    apply.tap()
    eventually { app.buttons["Bench Press set 3 weight"].value as? String == "100" }
    XCTAssertEqual(app.buttons["Bench Press set 1 weight"].value as? String, "105")
    XCTAssertEqual(app.buttons["Bench Press set 2 reps"].value as? String, "7")
  }
  @MainActor func testAccountUnitsThemeAndChartSelection() async throws {
    let app = launch("account-charts", night: false)
    app.buttons["Account"].tap()
    XCTAssertTrue(app.navigationBars["Account"].waitForExistence(timeout: 5))
    app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Units")).firstMatch.tap()
    app.buttons["Metric"].tap()
    try await Task.sleep(for: .milliseconds(700))
    let state = try await fixtureState(app)
    XCTAssertEqual((state.value["settings"] as? [String: Any])?["unit_system"] as? String, "metric")
    app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Appearance")).firstMatch.tap()
    app.buttons["Sunday Night"].tap()
    try await Task.sleep(for: .milliseconds(700))
    let dark = try await fixtureState(app)
    XCTAssertEqual((dark.value["settings"] as? [String: Any])?["theme"] as? String, "evil-winter")
    app.buttons["Close"].tap()
    eventually { app.buttons["Today"].isHittable }
    app.buttons["Today"].tap()
    let chart = app.descendants(matching: .any)["chart-Weight"].firstMatch
    for _ in 0..<3 {
      if chart.isHittable { break }
      app.swipeUp()
    }
    XCTAssertTrue(chart.exists, app.debugDescription)
    chart.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.4)).tap()
    XCTAssertTrue(app.staticTexts["chart-readout-Weight"].waitForExistence(timeout: 5))
    XCTAssertTrue(app.staticTexts["chart-readout-Weight"].label.contains("kg"))
    snap(app, "Native metric chart selection")
  }
  @MainActor func testCustomMovementReturnsToTemplateAndPersists() async throws {
    let app = launch("custom-movement")
    app.buttons["Train"].tap()
    app.buttons["New template"].tap()
    let name = app.textFields["Template name"]
    XCTAssertTrue(name.waitForExistence(timeout: 5))
    name.tap()
    name.typeText("Custom routine")
    app.buttons["Add Exercise"].tap()
    XCTAssertTrue(app.buttons["New"].waitForExistence(timeout: 5))
    app.buttons["New"].tap()
    let exercise = app.textFields["Exercise name"]
    XCTAssertTrue(exercise.waitForExistence(timeout: 5))
    exercise.tap()
    exercise.typeText("Native cable press")
    app.buttons["Add exercise"].tap()
    eventually { app.buttons["Save"].isHittable }
    app.buttons["Save"].tap()
    XCTAssertTrue(app.buttons["Options for Custom routine"].waitForExistence(timeout: 8))
    let state = try await fixtureState(app)
    let routine = try XCTUnwrap(state.routines.first { $0["name"] as? String == "Custom routine" })
    let rows = try XCTUnwrap(routine["sets"] as? [[String: Any]])
    XCTAssertEqual(rows.first?["exercise"] as? String, "Native cable press")
    XCTAssertFalse((rows.first?["movement_id"] as? String ?? "").isEmpty)
  }
  @MainActor func testDailyTotalsFormPreservesOtherMeasurements() async throws {
    let app = launch("daily-form", night: false)
    let before = try await fixtureState(app)
    let today = before.value["today"] as! String
    let prior = (before.value["daily"] as! [[String: Any]]).first { $0["day"] as? String == today }!
    app.buttons["Today"].tap()
    app.buttons["Edit daily totals"].tap()
    let calories =
      app.textViews["Calories"].exists ? app.textViews["Calories"] : app.textFields["Calories"]
    XCTAssertTrue(calories.waitForExistence(timeout: 5))
    replaceText(calories, with: "2200", in: app)
    let protein =
      app.textViews["Protein (g)"].exists
      ? app.textViews["Protein (g)"] : app.textFields["Protein (g)"]
    replaceText(protein, with: "130", in: app)
    for _ in 0..<3 {
      if app.buttons["Save"].isHittable { break }
      app.collectionViews.allElementsBoundByIndex.last!.swipeUp()
    }
    guard app.buttons["Save"].isHittable else {
      XCTFail("Save must be reachable with the keyboard open")
      return
    }
    app.buttons["Save"].tap()
    eventually { app.buttons["Edit daily totals"].isHittable }
    let after = try await fixtureState(app)
    let daily = try XCTUnwrap(
      (after.value["daily"] as? [[String: Any]])?.first { $0["day"] as? String == today })
    XCTAssertEqual(daily["calories"] as? Double, 2200)
    XCTAssertEqual(daily["protein_g"] as? Double, 130)
    XCTAssertEqual(daily["weight_lb"] as? Double, prior["weight_lb"] as? Double)
    XCTAssertEqual(daily["sleep_hours"] as? Double, prior["sleep_hours"] as? Double)
    snap(app, "Native morning daily totals")
  }
  @MainActor private func replaceText(
    _ field: XCUIElement, with value: String, in app: XCUIApplication
  ) {
    field.tap()
    field.coordinate(withNormalizedOffset: CGVector(dx: 0.05, dy: 0.5)).press(forDuration: 1.1)
    let selectAll =
      app.buttons["Select All"].exists ? app.buttons["Select All"] : app.menuItems["Select All"]
    if selectAll.exists { selectAll.tap() }
    field.typeText(value)
  }
  @MainActor private func fixtureState(_ app: XCUIApplication) async throws -> JTestState {
    let url = URL(string: app.launchEnvironment["SUNDAY_TEST_URL"]!)!
    let session = URLSession(configuration: .ephemeral)
    _ = try await session.data(from: url)
    let (data, _) = try await session.data(from: URL(string: "/api/state", relativeTo: url)!)
    return JTestState(value: try JSONSerialization.jsonObject(with: data) as! [String: Any])
  }
  @MainActor func testTemplateHoldDragPersistsOrder() async throws {
    let app = launch("drag")
    app.buttons["Train"].tap()
    let pull = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Pull day"))
      .firstMatch
    let push = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Push day"))
      .firstMatch
    XCTAssertTrue(pull.waitForExistence(timeout: 5))
    pull.press(forDuration: 1.1, thenDragTo: push)
    try await Task.sleep(for: .seconds(1))
    let state = try await fixtureState(app)
    let library = state.training["library"] as! [String: Any]
    let folders = library["folders"] as! [[String: Any]]
    XCTAssertEqual(folders[0]["routine_ids"] as? [String], ["pull", "push"])
    app.terminate()
    app.launch()
    XCTAssertTrue(app.buttons["Train"].waitForExistence(timeout: 15))
    app.buttons["Train"].tap()
    XCTAssertLessThan(pull.frame.minX, push.frame.minX)
  }
  @MainActor func testTemplateCreateEditDeleteAndSingleMovementSelection() async throws {
    let app = launch("template-lifecycle")
    app.buttons["Train"].tap()
    app.buttons["New template"].tap()
    let name = app.textFields["Template name"]
    XCTAssertTrue(name.waitForExistence(timeout: 5))
    name.tap()
    name.typeText("Native test routine")
    app.buttons["Add Exercise"].tap()
    XCTAssertTrue(app.navigationBars["Add exercise"].waitForExistence(timeout: 5))
    let search = app.searchFields.firstMatch
    search.tap()
    search.typeText("Bench Press (Barbell)")
    let movement = app.buttons.matching(
      NSPredicate(format: "label BEGINSWITH %@", "Bench Press (Barbell)")
    )
    .firstMatch
    XCTAssertTrue(movement.waitForExistence(timeout: 8))
    movement.tap()
    eventually { app.buttons["Save"].isHittable }
    XCTAssertFalse(app.navigationBars["Add exercise"].exists)
    app.buttons["Add set"].tap()
    app.buttons["Save"].tap()
    let options = app.buttons["Options for Native test routine"]
    XCTAssertTrue(options.waitForExistence(timeout: 8))
    let state = try await fixtureState(app)
    let routine = try XCTUnwrap(
      state.routines.first { $0["name"] as? String == "Native test routine" })
    XCTAssertEqual((routine["sets"] as? [Any])?.count, 2)
    options.tap()
    app.buttons["Edit template"].tap()
    XCTAssertTrue(name.waitForExistence(timeout: 5))
    XCTAssertEqual(name.value as? String, "Native test routine")
    app.buttons["Cancel"].tap()
    eventually { options.isHittable }
    options.tap()
    app.buttons["Delete template"].tap()
    try await Task.sleep(for: .milliseconds(500))
    app.buttons.matching(identifier: "Delete template").allElementsBoundByIndex.first {
      $0.isHittable
    }!.tap()
    eventually { !options.exists }
    let final = try await fixtureState(app)
    XCTAssertFalse(final.routines.contains { $0["name"] as? String == "Native test routine" })
    XCTAssertEqual(final.workouts.count, 1)
  }
  @MainActor func testArbitraryProgramPeriodAndMidPeriodProgress() async throws {
    let app = launch("program-period")
    app.buttons["Train"].tap()
    app.buttons["Manage"].tap()
    XCTAssertTrue(app.buttons["New program"].waitForExistence(timeout: 5))
    app.buttons["New program"].tap()
    XCTAssertTrue(app.buttons["Add workout"].waitForExistence(timeout: 5))
    app.buttons["Add workout"].tap()
    let name = app.textFields["Program name"]
    name.tap()
    name.typeText("Ten day plan")
    let days = app.textFields["Number of days"]
    days.tap()
    days.typeText(XCUIKeyboardKey.delete.rawValue + "10")
    app.buttons["Save"].tap()
    XCTAssertTrue(
      app.staticTexts["Ten day plan"].waitForExistence(timeout: 8), app.debugDescription)
    let state = try await fixtureState(app)
    let programs = state.training["programs"] as! [[String: Any]]
    let program = try XCTUnwrap(programs.first { $0["name"] as? String == "Ten day plan" })
    XCTAssertEqual(program["reset_days"] as? Int, 10)
    app.buttons["activate-" + (program["id"] as! String)].tap()
    XCTAssertTrue(app.buttons["Make active"].waitForExistence(timeout: 5))
    XCTAssertTrue(
      app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "Repeats every 10 days."))
        .firstMatch.exists)
    let firstID = (program["steps"] as! [[String: Any]])[0]["routine_id"] as! String
    let firstName = state.routines.first { $0["id"] as? String == firstID }!["name"] as! String
    let toggle = app.buttons["Already completed " + firstName]
    for _ in 0..<3 {
      if toggle.isHittable { break }
      app.collectionViews.allElementsBoundByIndex.last!.swipeUp()
    }
    guard toggle.isHittable else {
      XCTFail("Completed step must be reachable")
      return
    }
    toggle.tap()
    eventually { toggle.value as? String == "Completed" }
    app.buttons["Make active"].tap()
    eventually { app.buttons["Disable"].exists }
    let activated = try await fixtureState(app)
    let scheduled = try XCTUnwrap(activated.training["scheduled_workout"] as? [String: Any])
    XCTAssertEqual(scheduled["period_completed"] as? Int, 1)
    XCTAssertEqual(scheduled["reset_days"] as? Int, 10)
    XCTAssertEqual(
      activated.workouts.count, 1, "Joining mid-period must not fabricate workout history")
    app.buttons["Disable"].tap()
    eventually { !app.buttons["Disable"].exists }
    let disabled = try await fixtureState(app)
    XCTAssertTrue((disabled.training["program_state"] as? [String: Any])?["program_id"] is NSNull)
  }

}

private struct JTestState {
  let value: [String: Any]
  var training: [String: Any] { value["training"] as! [String: Any] }
  var routines: [[String: Any]] { training["routines"] as! [[String: Any]] }
  var workouts: [[String: Any]] { value["workouts"] as! [[String: Any]] }
}
