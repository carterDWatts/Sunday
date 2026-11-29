import XCTest

@testable import Sunday

final class NativeDomainTests: XCTestCase {
  func workout(count: Int = 3) -> WorkoutDraft {
    let rows = (0..<count).map { _ -> J in
      [
        "exercise": "Bench Press", "exercise_group": "bench", "weight": 100, "weight_unit": "lb",
        "reps": 12, "completed": false,
        "rep_range": ["min": 8, "max": 12, "increment": 5, "unit": "lb"],
      ]
    }
    return WorkoutDraft([
      "id": "workout", "revision": 1, "sets": .array(rows),
      "progression_previous": .array(
        rows.map { $0.merging(["completed": true, "exercise_key": "bench"]) }),
      "progression_decisions": [:],
    ])
  }
  func testEveryCheckOrderLeavesOtherRowsUnchanged() {
    for sequence in [[0, 1, 2], [2, 1, 0], [1, 2, 0, 1], [0, 0, 2, 2], [2, 0, 1, 2, 0]] {
      var w = workout()
      for index in sequence {
        let before = w.rows
        _ = w.toggle(w.rows[index].id)
        for neighbor in before.indices where neighbor != index {
          XCTAssertEqual(w.rows[neighbor], before[neighbor])
        }
        XCTAssertEqual(w.rows[index].value["weight"], before[index].value["weight"])
        XCTAssertEqual(w.rows[index].value["reps"], before[index].value["reps"])
        XCTAssertNotEqual(w.rows[index].value["completed"], before[index].value["completed"])
      }
    }
  }
  func testStableRowsSurviveDeletionAndAddition() {
    var w = workout()
    let last = w.rows[2].id
    w.rows.remove(at: 0)
    _ = w.toggle(last)
    XCTAssertTrue(w.rows[1].value["completed"].bool)
    w.addSet(group: "bench")
    XCTAssertEqual(w.rows.count, 3)
    XCTAssertFalse(w.rows.last!.value["completed"].bool)
    XCTAssertEqual(Set(w.rows.map(\.id)).count, 3)
  }
  func testProgressionRequiresAllSetsAtTopAndExplicitAcceptance() {
    var w = workout()
    let original = w.rows
    let offer = w.suggestion("bench")!
    XCTAssertEqual(w.rows, original)
    w.decide(offer, accept: false)
    XCTAssertEqual(w.rows, original)
    XCTAssertNil(w.suggestion("bench"))
    w = workout()
    w.decide(w.suggestion("bench")!, accept: true)
    XCTAssertTrue(w.rows.allSatisfy { $0.value["weight"] == 105 && $0.value["reps"] == 8 })
    XCTAssertEqual(w.value["progression_previous"].array[0]["weight"], 100)
  }
  func testBackoffChangesOnlyUnfinishedFollowingSets() {
    var w = workout()
    w.decide(w.suggestion("bench")!, accept: true)
    _ = w.toggle(w.rows[0].id)
    w.set(w.rows[1].id, "reps", 7)
    _ = w.toggle(w.rows[1].id)
    let before = w.rows
    let suggestion = w.suggestion("bench")!
    XCTAssertEqual(suggestion.targets, [w.rows[2].id])
    w.decide(suggestion, accept: true)
    XCTAssertEqual(w.rows[0], before[0])
    XCTAssertEqual(w.rows[1], before[1])
    XCTAssertEqual(w.rows[2].value["weight"], 100)
  }
  func testAssistedProgressionReversesLoad() {
    var w = workout()
    for i in w.rows.indices { w.rows[i].value["tracking_type"] = "assisted_reps" }
    XCTAssertEqual(w.suggestion("bench")?.weight, 95)
  }
  func testIncompleteHistoryDoesNotSuggestIncrease() {
    var w = workout()
    w.value["progression_previous"] = .array(Array(w.value["progression_previous"].array.prefix(2)))
    XCTAssertNil(w.suggestion("bench"))
    w = workout()
    var prior = w.value["progression_previous"].array
    prior[1]["reps"] = 11
    w.value["progression_previous"] = .array(prior)
    XCTAssertNil(w.suggestion("bench"))
  }
  func testPreviousContainsBothWeightAndRepsAndConvertsUnits() {
    let exercise: J = ["exercise": "Bench Press"]
    let history: [J] = [
      [
        "sets": [
          ["exercise": "Bench Press", "weight": 100, "weight_unit": "lb", "reps": 8],
          ["exercise": "Bench Press", "weight": 50, "weight_unit": "kg", "reps": 10],
          ["exercise": "Incline Bench Press", "weight": 300, "weight_unit": "lb", "reps": 12],
        ]
      ]
    ]
    let best = WorkoutDraft.best(exercise, workouts: history, unit: "kg")!
    XCTAssertEqual(best["weight"].double!, 50, accuracy: 0.001)
    XCTAssertEqual(best["reps"], 10)
  }
  func testTimerUsesAbsoluteTimeAndPersistsIdentity() throws {
    let now = Date()
    let id = UUID()
    var timer = RestTimer(rowID: id, until: now.addingTimeInterval(120), duration: 120)
    timer.adjust(10)
    XCTAssertEqual(timer.remaining(now), 130, accuracy: 0.01)
    timer.adjust(-10)
    XCTAssertEqual(timer.remaining(now), 120, accuracy: 0.01)
    let data = try JSONEncoder().encode(timer)
    XCTAssertEqual(try JSONDecoder().decode(RestTimer.self, from: data).rowID, id)
    XCTAssertEqual(timer.remaining(now.addingTimeInterval(300)), 0)
  }
  func testJSONPreservesNullBooleanAndUnknownFields() throws {
    let data = Data(
      #"{"revision":2,"new_field":{"active":true,"unknown":null},"sets":[{"reps":8}]}"#.utf8)
    let value = try JSONDecoder().decode(J.self, from: data)
    XCTAssertEqual(value["new_field"]["active"], true)
    XCTAssertEqual(value["new_field"]["unknown"], .null)
    XCTAssertEqual(try JSONDecoder().decode(J.self, from: JSONEncoder().encode(value)), value)
  }
  @MainActor func testPendingChatNeverDisappearsAndDeduplicates() {
    let local: J = ["id": "one", "user": "Hello", "status": "pending"]
    let server: J = ["id": "one", "user": "Hello", "status": "complete", "assistant": "Hi"]
    XCTAssertEqual(NativeStore.mergeTurns(server: [], local: [local]), [local])
    XCTAssertEqual(NativeStore.mergeTurns(server: [server], local: [local]), [server])
  }
}
