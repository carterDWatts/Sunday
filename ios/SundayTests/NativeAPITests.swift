import XCTest

@testable import Sunday

final class NativeHTTPStub: URLProtocol {
  static var respond: ((URLRequest) throws -> (Int, Data))!
  override class func canInit(with request: URLRequest) -> Bool {
    request.url?.host == "native-test.invalid"
  }
  override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
  override func startLoading() {
    do {
      let (status, data) = try Self.respond(request)
      client?.urlProtocol(
        self,
        didReceive: HTTPURLResponse(
          url: request.url!, statusCode: status, httpVersion: nil,
          headerFields: ["Content-Type": "application/json"])!, cacheStoragePolicy: .notAllowed)
      client?.urlProtocol(self, didLoad: data)
      client?.urlProtocolDidFinishLoading(self)
    } catch { client?.urlProtocol(self, didFailWithError: error) }
  }
  override func stopLoading() {}
  static func body(_ request: URLRequest) throws -> J {
    if let body = request.httpBody { return try JSONDecoder().decode(J.self, from: body) }
    guard let stream = request.httpBodyStream else { return .null }
    stream.open()
    defer { stream.close() }
    var data = Data()
    let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: 4096)
    defer { buffer.deallocate() }
    while stream.hasBytesAvailable {
      let n = stream.read(buffer, maxLength: 4096)
      if n <= 0 { break }
      data.append(buffer, count: n)
    }
    return try JSONDecoder().decode(J.self, from: data)
  }
}
final class NativeAPITests: XCTestCase {
  private func api() -> NativeAPI {
    let config = URLSessionConfiguration.ephemeral
    config.protocolClasses = [NativeHTTPStub.self]
    return NativeAPI(
      origin: URL(string: "https://native-test.invalid:8443/")!, configuration: config)
  }
  func testOriginJSONAndHTTPValidation() async throws {
    NativeHTTPStub.respond = { request in
      XCTAssertEqual(request.url?.path, "/api/action")
      XCTAssertEqual(
        request.value(forHTTPHeaderField: "Origin"), "https://native-test.invalid:8443")
      XCTAssertEqual(request.httpMethod, "POST")
      XCTAssertEqual(try NativeHTTPStub.body(request)["args"]["name"], "A & B")
      return (200, Data(#"{"result":{"revision":2}}"#.utf8))
    }
    let result = try await api().request(
      "/api/action", body: ["action": "routine_save", "args": ["name": "A & B"]])
    XCTAssertEqual(result["result"]["revision"], 2)
  }
  func testMalformedSuccessCannotClearPendingChanges() async {
    NativeHTTPStub.respond = { _ in (200, Data("unreadable".utf8)) }
    do {
      _ = try await api().request("/api/state")
      XCTFail("Malformed response accepted")
    } catch { XCTAssertTrue((error as? APIError)?.uncertain == true) }
  }
  @MainActor func testUncertainMutationRetriesExactlyTheSameRequest() async throws {
    var bodies: [J] = []
    NativeHTTPStub.respond = { request in
      if request.url?.path == "/api/state" {
        return (
          200,
          Data(
            "{\"account\":{\"id\":\"\(UUID().uuidString)\"},\"training\":{\"active\":null}}".utf8)
        )
      }
      bodies.append(try NativeHTTPStub.body(request))
      return bodies.count == 1
        ? (503, Data(#"{"error":"Lost acknowledgement"}"#.utf8))
        : (200, Data(#"{"result":{"saved":true}}"#.utf8))
    }
    let store = NativeStore()
    store.api = api()
    do {
      _ = try await store.action("settings", ["theme": "evil-winter"])
      XCTFail("Failure expected")
    } catch {}
    XCTAssertNotNil(store.pending)
    XCTAssertFalse(store.busy)
    _ = try await store.retryMutation()
    XCTAssertEqual(bodies.count, 2)
    XCTAssertEqual(bodies[0], bodies[1])
    XCTAssertFalse(bodies[0]["args"]["request_id"].string.isEmpty)
    XCTAssertNil(store.pending)
  }
  @MainActor func testRejectedSaveKeepsWorkoutDraftAndClearsRetry() async {
    NativeHTTPStub.respond = { _ in (400, Data(#"{"error":"Workout changed; refresh first"}"#.utf8))
    }
    let store = NativeStore()
    store.api = api()
    store.workout = WorkoutDraft([
      "id": "local", "sets": [["exercise": "Bench", "weight": 95, "reps": 9]],
    ])
    store.dirty = true
    let before = store.workout
    do {
      _ = try await store.action(
        "training_session", store.workout!.payload.merging(["mode": "save"]))
      XCTFail("Failure expected")
    } catch {}
    XCTAssertEqual(store.workout, before)
    XCTAssertTrue(store.dirty)
    XCTAssertNil(store.pending)
    XCTAssertFalse(store.busy)
  }
  func testElapsedWorkoutAcceptsFractionalServerTimestamps() {
    let now = ISO8601DateFormatter().date(from: "2026-11-19T18:00:30Z")!
    XCTAssertEqual(
      workoutElapsed("2026-11-19T18:00:00.123456+00:00", now: now), 29.876544, accuracy: 0.001)
    XCTAssertEqual(workoutElapsed("2026-11-19T18:00:00+00:00", now: now), 30)
    XCTAssertEqual(workoutElapsed("2026-11-19T18:01:00.000000+00:00", now: now), 0)
    XCTAssertEqual(workoutElapsed("invalid", now: now), 0)
  }
  func testCalendarDaysAndMachineNumbersRoundTrip() {
    for day in ["2026-03-08", "2026-11-01", "2026-11-19"] {
      XCTAssertEqual(dayString(dateFromDay(day)), day)
    }
    for n in [0.0, 100, 2000.5, 0.125] { XCTAssertEqual(Double(inputNumber(n)), n) }
    let id: J = "19"
    XCTAssertEqual(id.int, 19)
  }
  func testPreviousForBodyweightTimedDistanceAndAssistedMovements() {
    let rows: [J] = [
      ["exercise": "Hold", "duration_seconds": 30], ["exercise": "Hold", "duration_seconds": 60],
      ["exercise": "Run", "distance": 1, "distance_unit": "mi", "duration_seconds": 600],
      ["exercise": "Run", "distance": 1500, "distance_unit": "m", "duration_seconds": 700],
      ["exercise": "Pull up", "weight": 50, "weight_unit": "lb", "reps": 12],
      ["exercise": "Pull up", "weight": 40, "weight_unit": "lb", "reps": 8],
      ["exercise": "Crunch", "reps": 10], ["exercise": "Crunch", "reps": 20],
    ]
    let history: [J] = [["sets": .array(rows)]]
    XCTAssertEqual(
      WorkoutDraft.best(
        ["exercise": "Hold", "tracking_type": "duration"], workouts: history, unit: "lb")?[
          "duration_seconds"], 60)
    XCTAssertEqual(
      WorkoutDraft.best(
        ["exercise": "Run", "tracking_type": "distance_duration"], workouts: history, unit: "lb")?[
          "distance_unit"], "mi")
    XCTAssertEqual(
      WorkoutDraft.best(
        ["exercise": "Pull up", "tracking_type": "assisted_reps"], workouts: history, unit: "lb")?[
          "weight"], 40)
    XCTAssertEqual(
      WorkoutDraft.best(
        ["exercise": "Crunch", "tracking_type": "reps"], workouts: history, unit: "lb")?["reps"], 20
    )
    XCTAssertEqual(WorkoutDraft.convertDistance(1000, from: "m", to: "km"), 1)
  }
}
