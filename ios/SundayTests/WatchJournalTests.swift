import XCTest
@testable import Sunday

final class WatchJournalTests: XCTestCase {
    private let today = WatchToday(account: "local", day: "2026-12-01", dark: false, calories: "150", protein: "12", sleep: nil,
                                   calorieGoal: "2,000", proteinGoal: "100", meals: [], lifting: nil, run: nil)
    private let values = WatchSetValues(kind: "weight_reps", weight: 75.25, weightUnit: "lb", reps: 8, distanceUnit: "mi")
    private var routine: WatchRoutine {
        let rows = ["a", "b", "c"].map { WatchSetRow(token: $0, exercise: "Press", detail: values.detail, completed: false, valid: true, rest: 120, values: values) }
        return WatchRoutine(id: "push", title: "Push", rows: rows, seed: "{}")
    }

    func testTemplateChoiceSurvivesOfflineFinish() throws {
        var lift = WatchLift(id: "work", title: "Push", completed: 0, total: 3, rows: routine.rows)
        XCTAssertNil(lift.templateValueTokens)
        lift.templateValueTokens = ["b"]
        lift.rows?[0].completed = true
        XCTAssertFalse(lift.canUpdateValues)
        lift.rows?[1].completed = true
        XCTAssertTrue(lift.canUpdateValues)
        for choice in [WristEvent.TemplateChoice.keep, .values, .update] {
            var journal = WatchWorkoutJournal()
            journal.append(WristEvent(kind: .finish, account: "local", workoutID: lift.id, time: 100, templateChoice: choice))
            let restored = try JSONDecoder().decode(WatchWorkoutJournal.self, from: JSONEncoder().encode(journal))
            XCTAssertEqual(restored.pending.first?.templateChoice, choice)
        }
    }

    func testDisconnectedEditsRelaunchAndOrderedAcknowledgements() throws {
        let initial = WatchDashboard(revision: 10, today: today, library: [routine], catalogID: "library")
        var journal = WatchWorkoutJournal(base: initial)
        journal.append(WristEvent(kind: .start, account: "local", workoutID: "work", time: 100, routine: routine))
        var edited = values
        edited.reps = 9
        journal.append(WristEvent(kind: .edit, account: "local", workoutID: "work", time: 102, token: "a", values: edited, previousValues: values))
        journal.append(WristEvent(kind: .complete, account: "local", workoutID: "work", time: 105, token: "a", values: edited, end: 225, duration: 120))
        journal.append(WristEvent(kind: .rest, account: "local", workoutID: "work", time: 106, token: "a", previousEnd: 225, end: 235, duration: 130))
        journal = try JSONDecoder().decode(WatchWorkoutJournal.self, from: JSONEncoder().encode(journal))
        XCTAssertEqual(journal.visible.workout?.rows?.first?.values?.reps, 9)
        XCTAssertEqual(journal.visible.workout?.nextToken, "b")
        XCTAssertEqual(journal.visible.workout?.restEnd, 235)
        var ack = journal.visible
        ack.revision = 11
        ack.receipt = WatchReceipt(writer: journal.writer, number: 4)
        ack.library = nil
        journal.adopt(ack)
        journal.adopt(initial)
        XCTAssertNil(journal.batch)
        XCTAssertEqual(journal.visible.library, [routine])
        journal.append(WristEvent(kind: .finish, account: "local", workoutID: "work", time: 240))
        journal.append(WristEvent(kind: .start, account: "local", workoutID: "second", time: 245, routine: routine))
        XCTAssertEqual(journal.visible.workout?.id, "second")
        XCTAssertEqual(journal.batch?.events.map(\.number), [5, 6])
        journal.append(WristEvent(kind: .discard, account: "local", workoutID: "second", time: 270))
        XCTAssertNil(journal.visible.workout)
    }

    func testOlderCatalogFileOnlyFillsCurrentAccountAndVersion() {
        var journal = WatchWorkoutJournal(base: WatchDashboard(revision: 20, today: today, catalogID: "new"))
        journal.adopt(WatchDashboard(revision: 12, today: today, library: [routine], catalogID: "old"))
        XCTAssertNil(journal.visible.library)
        journal.adopt(WatchDashboard(revision: 15, today: today, library: [routine], catalogID: "new"))
        XCTAssertEqual(journal.visible.library, [routine])
        journal.adopt(WatchDashboard(revision: 21))
        XCTAssertNil(journal.visible.library)
    }

    func testConcurrentPhoneCompletionsAndNewerTimerSurviveReplay() {
        var lift = WatchLift(id: "work", title: "Push", completed: 0, total: 0)
        var rows = routine.rows
        rows[1].completed = true
        lift.summarize(rows)
        lift.restSet = "b"
        lift.restEnd = 250
        lift.restDuration = 120
        var journal = WatchWorkoutJournal(base: WatchDashboard(today: today, workout: lift))
        journal.append(WristEvent(kind: .complete, account: "local", workoutID: "work", time: 110, token: "a", end: 230, duration: 120))
        journal.append(WristEvent(kind: .rest, account: "local", workoutID: "work", time: 115, token: "a", previousEnd: 230))
        XCTAssertEqual(journal.visible.workout?.completed, 2)
        XCTAssertEqual(journal.visible.workout?.restSet, "b")
        XCTAssertEqual(journal.visible.workout?.restEnd, 250)
    }
}
