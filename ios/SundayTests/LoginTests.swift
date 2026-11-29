import XCTest
@testable import Sunday
final class LoginTests: XCTestCase {
    func testPKCEAndCallbackBinding() throws {
        let attempt = try LoginAttempt()
        XCTAssertEqual(attempt.verifier.count, 43)
        XCTAssertEqual(attempt.challenge.count, 43)
        XCTAssertNotEqual(attempt.verifier, attempt.challenge)
        XCTAssertNotEqual(attempt.state, try LoginAttempt().state)
        let code = String(repeating: "a", count: 43)
        XCTAssertEqual(attempt.code(from: URL(string: "com.carterwatts.sunday://auth?state=\(attempt.state)&code=\(code)")!), code)
        XCTAssertNil(attempt.code(from: URL(string: "com.carterwatts.sunday://auth?state=wrong&code=\(code)")!))
        XCTAssertNil(attempt.code(from: URL(string: "https://auth?state=\(attempt.state)&code=\(code)")!))
        XCTAssertNil(attempt.code(from: URL(string: "com.carterwatts.sunday://evil?state=\(attempt.state)&code=\(code)")!))
        XCTAssertNil(attempt.code(from: URL(string: "com.carterwatts.sunday://auth?state=\(attempt.state)&state=other&code=\(code)")!))
    }
    func testOriginIsExact() {
        XCTAssertTrue(AppConfiguration.isInternal(AppConfiguration.origin.appendingPathComponent("api/state")))
        var wrongHost = URLComponents(url: AppConfiguration.origin, resolvingAgainstBaseURL: false)!
        wrongHost.host = "untrusted.example.test"
        XCTAssertFalse(AppConfiguration.isInternal(wrongHost.url!))
        var wrongScheme = URLComponents(url: AppConfiguration.origin, resolvingAgainstBaseURL: false)!
        wrongScheme.scheme = AppConfiguration.origin.scheme == "https" ? "http" : "https"
        XCTAssertFalse(AppConfiguration.isInternal(wrongScheme.url!))
        var wrongPort = URLComponents(url: AppConfiguration.origin, resolvingAgainstBaseURL: false)!
        wrongPort.port = (AppConfiguration.origin.port ?? 443) + 1
        XCTAssertFalse(AppConfiguration.isInternal(wrongPort.url!))
    }
}
