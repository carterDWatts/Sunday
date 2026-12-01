import XCTest
import WebKit
@testable import Sunday

final class WatchTests: XCTestCase {
    @MainActor func testReviewedFoodSentOnceThroughPhoneSession() async throws {
        let origin = URL(string: "http://127.0.0.1:18769")!
        let session = URLSession(configuration: .ephemeral)
        defer { session.finishTasksAndInvalidate() }
        let login = origin.appendingPathComponent("__test/start")
        var request = URLRequest(url: login)
        request.timeoutInterval = 3
        let response: URLResponse
        do { (_, response) = try await session.data(for: request) }
        catch { throw XCTSkip("Start tests/serve_native_preview.py for the food delivery integration test.") }
        let headers = try XCTUnwrap((response as? HTTPURLResponse)?.allHeaderFields as? [String:String])
        let cookie = try XCTUnwrap(HTTPCookie.cookies(withResponseHeaderFields: headers, for: login).first { $0.name == "sunday-dev" })
        let jar = WKWebsiteDataStore.default().httpCookieStore
        await jar.setCookie(cookie)
        let (state, _) = try await session.data(from: origin.appendingPathComponent("api/state"))
        let root = try XCTUnwrap(JSONSerialization.jsonObject(with: state) as? [String:Any])
        let account = try XCTUnwrap((root["account"] as? [String:Any])?["id"] as? String)
        let id = UUID()
        for _ in 0..<2 { try await WatchFoodSender.send(text: "an apple", id: id, account: account, origin: origin) }
        let (history, _) = try await session.data(from: origin.appendingPathComponent("api/chat"))
        let chat = try XCTUnwrap(JSONSerialization.jsonObject(with: history) as? [String:Any])
        let turns = try XCTUnwrap(chat["turns"] as? [[String:Any]])
        let sent = turns.filter { $0["id"] as? String == id.uuidString }
        XCTAssertEqual(sent.count, 1)
        XCTAssertEqual(sent.first?["user"] as? String, "Log this food: an apple")
        await jar.delete(cookie)
    }

    @MainActor func testPairedCommandsRejectStaleRowsTimersAndAccounts() async throws {
        let phone = SundayWatchPhone()
        let today = WatchToday(account: "test", day: "2026-12-01", dark: false, calories: "1,800", protein: "90", sleep: nil,
                               calorieGoal: nil, proteinGoal: nil, meals: ["Lunch"], lifting: "Upper", run: nil)
        let payload = try JSONSerialization.jsonObject(with: JSONEncoder().encode(today))
        WorkoutActivityStore.snapshot = LockWorkout(account: "test", id: "upper", title: "Upper", started: 100, dark: false, sets: [
            .init(token: "bench", exercise: "Bench", detail: "95 lb × 8 reps", completed: false, valid: true, rest: 120),
            .init(token: "row", exercise: "Row", detail: "60 lb × 10 reps", completed: false, valid: true, rest: 120)])
        WorkoutActivityStore.actions = []
        defer { WorkoutActivityStore.snapshot = nil; WorkoutActivityStore.actions = []; phone.receiveToday(nil) }
        phone.receiveToday(payload)
        var command = WatchCommand(action: .complete, account: "other", workoutID: "upper", token: "bench")
        var reply = await phone.handle(command)
        XCTAssertNotNil(reply.error)
        command.account = "test"; command.token = "row"
        reply = await phone.handle(command)
        XCTAssertNotNil(reply.error)
        XCTAssertTrue(WorkoutActivityStore.actions.isEmpty)
        command.token = "bench"
        reply = await phone.handle(command)
        XCTAssertNil(reply.error)
        XCTAssertEqual(reply.dashboard.workout?.nextToken, "row")
        let end = try XCTUnwrap(reply.dashboard.workout?.restEnd)
        reply = await phone.handle(command)
        XCTAssertNotNil(reply.error)
        command.action = .more; command.restEnd = end
        reply = await phone.handle(command)
        XCTAssertEqual(reply.dashboard.workout?.restEnd, end + 10)
        reply = await phone.handle(command)
        XCTAssertNotNil(reply.error)
        XCTAssertEqual(WorkoutActivityStore.actions.count, 2)
        phone.receiveToday(nil)
        reply = await phone.handle(command)
        XCTAssertNil(reply.dashboard.today)
        XCTAssertNil(reply.dashboard.workout)
        XCTAssertNotNil(reply.error)
        WorkoutActivityStore.snapshot = nil
        await WorkoutActivityStore.updateActivity()
    }
}

