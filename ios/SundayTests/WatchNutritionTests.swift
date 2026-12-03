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

    func testDashboardCarriesGoalOnlyChangesAndReadsLegacyCache() throws {
        let oldData = Data(#"{"account":"example","day":"2026-12-02","calories":"0","protein":"0","dark":false}"#.utf8)
        let old = try JSONDecoder().decode(WatchNutrition.self, from: oldData)
        XCTAssertNil(old.calorieGoal)
        XCTAssertEqual(old.pair("0", goal: old.proteinGoal), "0")
        let today = WatchToday(account: "example", day: old.day, dark: false, calories: "0", protein: "0",
                               sleep: nil, calorieGoal: "1,725", proteinGoal: "145", meals: [], lifting: nil, run: nil)
        let updated = try XCTUnwrap(WatchDashboard(revision: 10, today: today).nutritionRecord.nutrition)
        XCTAssertEqual(updated.spoken, "0 of 1,725 calories, 0 of 145 grams of protein")
        XCTAssertEqual(updated.pair("0", goal: updated.calorieGoal), "0/1,725")
        XCTAssertNotEqual(updated, old)
        let suite = "test.watch.upgrade." + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        XCTAssertTrue(WatchNutritionRecord(revision:10, nutrition:old).store(in:defaults))
        XCTAssertTrue(WatchNutritionRecord(revision:10, nutrition:updated).store(in:defaults))
        XCTAssertFalse(WatchNutritionRecord(revision:10, nutrition:old).store(in:defaults))
    }

    func testFaceRefreshesFromServerWithoutReceivingAnotherPhoneSnapshot() async throws {
        let suite = "test.watch.face." + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let origin = URL(string: "http://127.0.0.1:18769")!
        let session = URLSession(configuration: .ephemeral)
        defer { session.invalidateAndCancel() }
        let login = origin.appendingPathComponent("__test/start").appending(queryItems: [URLQueryItem(name:"case", value:suite)])
        do { _ = try await session.data(from: login) }
        catch { throw XCTSkip("Start tests/serve_native_preview.py for the Watch face integration test.") }
        func call(_ path: String, _ body: [String: Any]? = nil) async throws -> [String: Any] {
            var request = URLRequest(url: origin.appendingPathComponent(path))
            if let body {
                request.httpMethod = "POST"
                request.setValue("application/json", forHTTPHeaderField:"Content-Type")
                request.setValue(origin.absoluteString, forHTTPHeaderField:"Origin")
                request.httpBody = try JSONSerialization.data(withJSONObject: body)
            }
            let (bytes, response) = try await session.data(for:request)
            XCTAssertEqual((response as? HTTPURLResponse)?.statusCode, 200)
            return try XCTUnwrap(JSONSerialization.jsonObject(with: bytes) as? [String:Any])
        }
        let state = try await call("api/state")
        let account = try XCTUnwrap((state["account"] as? [String:Any])?["id"] as? String)
        let day = try XCTUnwrap(state["today"] as? String)
        let access = try await call("api/watch/access", ["account_id":account])
        let key = try XCTUnwrap(access["key"] as? String)
        let old = nutrition(day, account:account)
        XCTAssertTrue(WatchNutritionRecord(revision: 1, nutrition:old).store(in:defaults))
        _ = try await call("api/action", ["action":"nutrition_target_plan", "args":["request_id":suite, "days":[["date":day,"calorie_goal":1750,"protein_goal_g":135]]]])
        _ = try await call("api/action", ["action":"daily_update", "args":["request_id":suite+"-log","date":day,"calories":1233,"protein_g":81.6]])
        await WatchNutritionRefresh.refresh(in:defaults, origin:origin, access:{ _ in key })
        let current = try XCTUnwrap(WatchNutritionRefresh.cached(in:defaults))
        XCTAssertEqual(current.spoken, "1,235 of 1,750 calories, 82 of 135 grams of protein")
        XCTAssertEqual(try XCTUnwrap(current.proteinFraction), 81.6 / 135, accuracy:0.00001)
        // A later workout-only packet must preserve the fresher face data offline.
        XCTAssertFalse(WatchNutritionRecord(revision:2, nutrition:old).store(in:defaults))
        await WatchNutritionRefresh.refresh(in:defaults, origin:nil, access:{ _ in key })
        XCTAssertEqual(WatchNutritionRefresh.cached(in:defaults), current)
        _ = try await call("auth/logout", [:])
        await WatchNutritionRefresh.refresh(in:defaults, origin:origin, access:{ _ in key })
        XCTAssertNil(WatchNutritionRefresh.cached(in:defaults))
        let other = nutrition(day, account:"second-account")
        XCTAssertTrue(WatchNutritionRecord(revision:3, nutrition:other).store(in:defaults))
        XCTAssertEqual(WatchNutritionRefresh.cached(in:defaults), other)
    }

    func testSpentWeeklyBudgetKeepsZeroTargetWithoutDividingByZero() {
        let response = WatchNutritionResponse(account: "fixture", day: "2026-12-05", timeZone: "UTC", dark: false,
                                             calories: 1500, protein: 90, calorieGoal: 0, proteinGoal: 120)
        XCTAssertEqual(response.nutrition.calorieGoal, "0")
        XCTAssertNil(response.nutrition.calorieFraction)
    }

    func testTimelineClearsOnAccountMidnightIncludingDST() throws {
        let iso = ISO8601DateFormatter()
        let today = nutrition("2026-03-08")
        XCTAssertEqual(today.endOfDay(containing: try XCTUnwrap(iso.date(from: "2026-03-08T08:01:00Z"))),
                       iso.date(from: "2026-03-09T07:00:00Z"))
        XCTAssertNil(today.endOfDay(containing: try XCTUnwrap(iso.date(from: "2026-03-09T07:00:00Z"))))
    }
}
