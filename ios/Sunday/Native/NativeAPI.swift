import Foundation
import Security
import WebKit

struct APIError: LocalizedError {
  let status: Int
  let message: String
  var errorDescription: String? { message }
  var uncertain: Bool { status == 0 || status >= 500 }
}
actor NativeAPI {
  static let shared = NativeAPI()
  private let session: URLSession
  let origin: URL
  init(origin: URL = AppConfiguration.origin, configuration: URLSessionConfiguration = .default) {
    self.origin = origin
    let config = configuration
    config.timeoutIntervalForRequest = 100
    config.requestCachePolicy = .reloadIgnoringLocalCacheData
    config.httpCookieStorage = .shared
    session = URLSession(configuration: config)
  }
  func request(_ path: String, body: J? = nil) async throws -> J {
    var parts = URLComponents(url: origin, resolvingAgainstBaseURL: false)!
    let urlParts = path.split(separator: "?", maxSplits: 1).map(String.init)
    parts.path = urlParts[0]
    parts.query = urlParts.count > 1 ? urlParts[1] : nil
    var req = URLRequest(url: parts.url!)
    if let body {
      req.httpMethod = "POST"
      req.httpBody = try JSONEncoder().encode(body)
      req.setValue("application/json", forHTTPHeaderField: "Content-Type")
      var origin = URLComponents(url: origin, resolvingAgainstBaseURL: false)!
      origin.path = ""
      origin.query = nil
      origin.fragment = nil
      req.setValue(origin.string, forHTTPHeaderField: "Origin")
    }
    do {
      let (data, response) = try await session.data(for: req)
      let code = (response as? HTTPURLResponse)?.statusCode ?? 0
      let value = (try? JSONDecoder().decode(J.self, from: data)) ?? .null
      guard (200..<300).contains(code) else {
        throw APIError(
          status: code,
          message: value["error"].string.isEmpty
            ? "Couldn’t connect. Try again." : value["error"].string)
      }
      guard !value.isNull else {
        throw APIError(
          status: 0,
          message:
            "The server returned an unreadable response. Your pending changes are kept for retry.")
      }
      persistCookie()
      return value
    } catch let e as APIError { throw e } catch {
      throw APIError(
        status: 0, message: "Couldn’t confirm the connection. Your changes are kept on this device."
      )
    }
  }
  func raw(_ path: String) async throws -> Data {
    let url = URL(string: path, relativeTo: origin)!
    let (bytes, response) = try await session.data(from: url)
    guard (response as? HTTPURLResponse)?.statusCode == 200 else {
      throw APIError(status: 401, message: "Attachment unavailable")
    }
    return bytes
  }
  func restoreCookie() async {
    let query: [String: Any] = [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: "Sunday.native.session", kSecReturnData as String: true,
    ]
    var value: CFTypeRef?
    if SecItemCopyMatching(query as CFDictionary, &value) == errSecSuccess,
      let bytes = value as? Data,
      let values = try? JSONSerialization.jsonObject(with: bytes) as? [String: String]
    {
      let properties = Dictionary(
        uniqueKeysWithValues: values.map { (HTTPCookiePropertyKey($0.key), $0.value as Any) })
      if let cookie = HTTPCookie(properties: properties),
        cookie.domain == origin.host
      {
        HTTPCookieStorage.shared.setCookie(cookie)
      }
    }
    // One-time bridge from the installed web client preserves the existing sign-in.
    let cookies = await WKWebsiteDataStore.default().httpCookieStore.allCookies()
    for cookie in cookies
    where cookie.domain == origin.host
      && ["__Host-sunday", "sunday-dev"].contains(cookie.name)
    {
      if !(HTTPCookieStorage.shared.cookies(for: origin) ?? []).contains(where: {
        $0.name == cookie.name
      }) {
        HTTPCookieStorage.shared.setCookie(cookie)
      }
    }
  }
  private func persistCookie() {
    guard
      let cookie = HTTPCookieStorage.shared.cookies(for: origin)?.first(where: {
        ["__Host-sunday", "sunday-dev"].contains($0.name)
      }), let p = cookie.properties
    else { return }
    let values = Dictionary(
      uniqueKeysWithValues: p.compactMap { k, v -> (String, String)? in
        if let v = v as? String { return (k.rawValue, v) }
        return nil
      })
    guard let bytes = try? JSONSerialization.data(withJSONObject: values) else { return }
    let q: [String: Any] = [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: "Sunday.native.session",
    ]
    SecItemDelete(q as CFDictionary)
    var add = q
    add[kSecValueData as String] = bytes
    add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
    SecItemAdd(add as CFDictionary, nil)
  }
  func hasSessionCookie() -> Bool {
    (HTTPCookieStorage.shared.cookies(for: origin) ?? []).contains {
      ["__Host-sunday", "sunday-dev"].contains($0.name)
    }
  }
  func clearCookie() async {
    for cookie in HTTPCookieStorage.shared.cookies(for: origin) ?? [] {
      HTTPCookieStorage.shared.deleteCookie(cookie)
    }
    for cookie in await WKWebsiteDataStore.default().httpCookieStore.allCookies()
    where cookie.domain == origin.host {
      await WKWebsiteDataStore.default().httpCookieStore.deleteCookie(cookie)
    }
    SecItemDelete(
      [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "Sunday.native.session",
      ] as CFDictionary)
  }
  #if DEBUG
    func bootstrapFixture() async throws {
      if origin.host == "127.0.0.1",
        origin.path.hasPrefix("/__test/")
      {
        _ = try await session.data(from: origin)
      }
    }
  #endif
}
