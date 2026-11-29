import Foundation
import CryptoKit
import Security

struct AppConfiguration {
    static var origin: URL {
        #if DEBUG
        if let value = ProcessInfo.processInfo.environment["SUNDAY_TEST_URL"],
           let url = URL(string: value), ["localhost", "127.0.0.1"].contains(url.host) {
            return url
        }
        #endif
        guard let value = Bundle.main.object(forInfoDictionaryKey: "SundayOrigin") as? String,
              let url = URL(string: value), url.host != nil else {
            preconditionFailure("Configure SUNDAY_ORIGIN in the iOS build settings")
        }
        return url
    }
    static let callbackScheme = "com.carterwatts.sunday"

    static func isInternal(_ url: URL) -> Bool {
        url.scheme == origin.scheme && url.host == origin.host && url.port == origin.port
    }
}

struct LoginAttempt {
    let verifier: String
    let state: String
    init() throws {
        verifier = try Self.randomToken()
        state = try Self.randomToken()
    }
    static func randomToken() throws -> String {
        var bytes = [UInt8](repeating: 0, count: 32)
        guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else {
            throw URLError(.unknown)
        }
        return Data(bytes).base64URL
    }
    var challenge: String { Data(SHA256.hash(data: Data(verifier.utf8))).base64URL }
    var startURL: URL {
        var parts = URLComponents(url: AppConfiguration.origin.appendingPathComponent("auth/native/start"), resolvingAgainstBaseURL: false)!
        parts.queryItems = [URLQueryItem(name: "challenge", value: challenge), URLQueryItem(name: "state", value: state)]
        return parts.url!
    }
    func code(from url: URL) -> String? {
        guard url.scheme == AppConfiguration.callbackScheme, url.host == "auth",
              let parts = URLComponents(url: url, resolvingAgainstBaseURL: false),
              parts.queryItems?.filter({ $0.name == "state" }).count == 1,
              parts.queryItems?.filter({ $0.name == "code" }).count == 1,
              parts.queryItems?.first(where: { $0.name == "state" })?.value == state,
              let code = parts.queryItems?.first(where: { $0.name == "code" })?.value,
              (20...128).contains(code.count) else { return nil }
        return code
    }
}

extension Data {
    var base64URL: String {
        base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }
}
