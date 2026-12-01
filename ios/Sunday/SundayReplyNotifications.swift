import UIKit
import UserNotifications
import WebKit

// APNs owns delivery while Sunday is suspended or terminated. The web page only
// registers the device and opens the persisted reply; it never runs a background timer.
@MainActor final class SundayReplyNotifications: NSObject {
    static let shared = SundayReplyNotifications()
    weak var webView: WKWebView?
    private var account: String?
    private var token: String?
    private var pending: [String: String]?
    private var lastRegistration = ""
    private let defaults = UserDefaults.standard
    var deviceID: String {
        if let id = defaults.string(forKey: "replyNotificationDevice") { return id }
        let id = UUID().uuidString; defaults.set(id, forKey: "replyNotificationDevice"); return id
    }
    var environment: String {
        #if DEBUG
        return "development"
        #else
        return "production"
        #endif
    }
    func handle(_ body: [String: Any]) {
        let kind = body["kind"] as? String
        if kind == "logout" { account = nil; lastRegistration = ""; return }
        guard let account = body["account"] as? String, !account.isEmpty else { return }
        if self.account != account { self.account = account; lastRegistration = "" }
        if kind == "ack" { pending = nil; return }
        if kind == "read", let ids = body["ids"] as? [String] {
            Task {
                let notifications = await UNUserNotificationCenter.current().deliveredNotifications()
                let remove = notifications.filter { $0.request.content.userInfo["account_id"] as? String == account && ids.contains($0.request.content.userInfo["turn_id"] as? String ?? "") }.map { $0.request.identifier }
                UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: remove)
            }
            return
        }
        if kind == "disable" { defaults.set(true, forKey: "replyNotificationsDisabled:"+account); lastRegistration = "" }
        if kind == "enable" { defaults.set(false, forKey: "replyNotificationsDisabled:"+account); lastRegistration = "" }
        Task {
            let center = UNUserNotificationCenter.current()
            var status = await center.notificationSettings().authorizationStatus
            if (kind == "enable" || kind == "sent") && status == .notDetermined && !defaults.bool(forKey: "replyNotificationsDisabled:"+account) {
                _ = try? await center.requestAuthorization(options: [.alert, .sound, .badge])
                status = await center.notificationSettings().authorizationStatus
            } else if kind == "enable" && status == .denied, let url = URL(string: UIApplication.openSettingsURLString) {
                await UIApplication.shared.open(url)
            }
            guard self.account == account else { return }
            if status == .authorized || status == .provisional { UIApplication.shared.registerForRemoteNotifications() }
            await publish(status: status)
            deliver()
        }
    }
    func registered(_ bytes: Data) {
        token = bytes.map { String(format: "%02x", $0) }.joined()
        Task { await publish(status: UNUserNotificationCenter.current().notificationSettings().authorizationStatus) }
    }
    func failed() { emit(["kind": "status", "account": account ?? "", "status": "unavailable"]); lastRegistration = "" }
    private func publish(status: UNAuthorizationStatus) async {
        guard let account else { return }
        let enabled = (status == .authorized || status == .provisional) && !defaults.bool(forKey: "replyNotificationsDisabled:"+account)
        emit(["kind": "status", "account": account, "status": enabled ? "enabled" : status == .denied ? "denied" : "disabled"])
        guard let token else { return }
        let signature = account+token+String(enabled)
        guard signature != lastRegistration else { return }
        // Only mark delivered after the server acknowledges registration.
        let payload: [String: Any] = ["kind": "register", "account": account, "token": token, "device_id": deviceID, "environment": environment, "enabled": enabled]
        do {
            let result = try await webView?.callAsyncJavaScript("return await window.SundayChatNotifications?.receive(payload)", arguments: ["payload": payload], in: nil, contentWorld: .page)
            if result as? Bool == true, self.account == account { lastRegistration = signature }
        } catch { lastRegistration = "" }
    }

    func open(_ info: [AnyHashable: Any]) {
        guard info["kind"] as? String == "chat-reply", let turn = info["turn_id"] as? String, let account = info["account_id"] as? String else { return }
        pending = ["turn_id": turn, "account": account]
        deliver()
    }
    func deliver() {
        if let pending { emit(["kind": "open", "account": pending["account"] ?? "", "turn_id": pending["turn_id"] ?? ""]) }
    }
    private func emit(_ payload: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: payload), let json = String(data: data, encoding: .utf8) else { return }
        webView?.evaluateJavaScript("window.SundayChatNotifications?.receive(\(json))", completionHandler: nil)
    }
}

final class SundayAppDelegate: NSObject, UIApplicationDelegate {
    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        SundayWatchPhone.shared.start()
        _ = SundayRestAlerts.shared
        if let info = launchOptions?[.remoteNotification] as? [AnyHashable: Any] { SundayReplyNotifications.shared.open(info) }
        return true
    }
    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) { SundayReplyNotifications.shared.registered(deviceToken) }
    func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) { SundayReplyNotifications.shared.failed() }
}
