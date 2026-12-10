import Foundation
import UserNotifications

// Small replies already travel with the alert. The service fills in larger envelopes
// before delivery. The extension never receives the phone's decryption key.
final class NotificationService: UNNotificationServiceExtension, URLSessionTaskDelegate, @unchecked Sendable {
    private let lock = NSLock()
    private var completion: ((UNNotificationContent) -> Void)?
    private var content: UNNotificationContent?
    private var session: URLSession?

    override func didReceive(_ request: UNNotificationRequest,
                             withContentHandler handler: @escaping (UNNotificationContent) -> Void) {
        let original = request.content
        guard original.userInfo["kind"] as? String == "chat-reply",
              let ticket = original.userInfo["reply_ticket"] as? String, ticket.count == 43,
              let origin = Bundle.main.object(forInfoDictionaryKey: "SundayOrigin") as? String,
              let url = URL(string: origin)?.appendingPathComponent("api/chat/notification-reply"),
              url.scheme == "https" || (url.scheme == "http" && ["127.0.0.1", "localhost"].contains(url.host)) else {
            handler(original)
            return
        }
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.urlCredentialStorage = nil
        configuration.timeoutIntervalForResource = 15
        let client = URLSession(configuration: configuration, delegate: self, delegateQueue: nil)
        lock.lock()
        content = original
        completion = handler
        session = client
        lock.unlock()
        var fetch = URLRequest(url: url)
        fetch.setValue("Bearer " + ticket, forHTTPHeaderField: "Authorization")
        client.dataTask(with: fetch) { [weak self] data, response, _ in
            var updated: UNMutableNotificationContent?
            if (response as? HTTPURLResponse)?.statusCode == 200, let data, data.count <= 512_000,
               let result = try? JSONDecoder().decode([String: String].self, from: data),
               let box = result["reply_box"], !box.isEmpty {
                updated = original.mutableCopy() as? UNMutableNotificationContent
                updated?.userInfo.removeValue(forKey: "reply_ticket")
                updated?.userInfo["reply_box"] = box
            }
            self?.finish(updated)
        }.resume()
    }

    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }

    override func serviceExtensionTimeWillExpire() { finish(nil) }

    private func finish(_ updated: UNNotificationContent?) {
        lock.lock()
        let handler = completion
        let result = updated ?? content
        let client = session
        completion = nil
        session = nil
        lock.unlock()
        client?.invalidateAndCancel()
        if let handler, let result { handler(result) }
    }
}
