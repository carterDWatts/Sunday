import Foundation
import WebKit

@MainActor
enum WatchFoodSender {
    private struct FoodMessage: Encodable {
        let account_id: String
        let request_id: String
        let message: String
        let chat_context = ["kind": "food_log"]
    }

    static func send(text: String, id: UUID, account: String, origin: URL = AppConfiguration.origin) async throws {
        guard let url = URL(string: "/api/chat/send", relativeTo: origin)?.absoluteURL,
              var base = URLComponents(url: url, resolvingAgainstBaseURL: false) else { throw URLError(.badURL) }
        base.path = ""
        guard let originHeader = base.string else { throw URLError(.badURL) }
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 12
        let cookies = await WKWebsiteDataStore.default().httpCookieStore.allCookies()
        for cookie in cookies where cookie.domain == url.host && ["__Host-sunday", "sunday-dev"].contains(cookie.name) {
            config.httpCookieStorage?.setCookie(cookie)
        }
        let session = URLSession(configuration: config, delegate: NoRedirects(), delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(originHeader, forHTTPHeaderField: "Origin")
        request.httpBody = try JSONEncoder().encode(FoodMessage(account_id: account, request_id: id.uuidString, message: text))
        let (bytes, response) = try await session.data(for: request)
        struct Response: Decodable {
            var id: String?
            var accepted: Bool?
            var error: String?
        }
        let result = try? JSONDecoder().decode(Response.self, from: bytes)
        guard (response as? HTTPURLResponse)?.statusCode == 202, result?.accepted == true, result?.id == id.uuidString else {
            throw NSError(domain: "SundayWatchFood", code: 1, userInfo: [NSLocalizedDescriptionKey: result?.error ?? "Open Sunday on your iPhone and try again."])
        }
    }

    private final class NoRedirects: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
    }
}

