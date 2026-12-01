import XCTest
@testable import Sunday

final class WatchNutritionTests: XCTestCase {
    private func nutrition(_ day: String, account: String = "fixture") -> WatchNutrition {
        WatchNutrition(account: account, day: day, timeZone: "America/Los_Angeles",
                       calories: "1,895", protein: "116", calorieFraction: 0.95, proteinFraction: nil, dark: false)
    }

    func testOutOfOrderSyncCannotRestorePriorAccountAfterSignOut() throws {
        let suite = "test.watch.nutrition." + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let totals = nutrition("2026-12-01")
        let first = WatchNutritionRecord(revision: 1, nutrition: totals)
        XCTAssertTrue(first.store(in: defaults))
        XCTAssertFalse(WatchNutritionRecord(revision: 3, nutrition: totals).store(in: defaults))
        XCTAssertEqual(WatchNutritionRecord.read(from: defaults)?.revision, 3)
        XCTAssertTrue(WatchNutritionRecord(revision: 5, nutrition: nil).store(in: defaults))
        XCTAssertFalse(first.store(in: defaults))
        XCTAssertNil(WatchNutritionRecord.read(from: defaults)?.nutrition)
        let other = nutrition("2026-12-01", account: "other")
        XCTAssertTrue(WatchNutritionRecord(revision: 6, nutrition: other).store(in: defaults))
        XCTAssertEqual(WatchNutritionRecord.read(from: defaults)?.nutrition, other)
    }

    func testTimelineClearsOnAccountMidnightIncludingDST() throws {
        let iso = ISO8601DateFormatter()
        let today = nutrition("2026-03-08")
        XCTAssertEqual(today.endOfDay(containing: try XCTUnwrap(iso.date(from: "2026-03-08T08:01:00Z"))),
                       iso.date(from: "2026-03-09T07:00:00Z"))
        XCTAssertNil(today.endOfDay(containing: try XCTUnwrap(iso.date(from: "2026-03-09T07:00:00Z"))))
    }
}
