import Foundation
import WatchKit
import UserNotifications

@MainActor
final class WatchRestAlerts: NSObject, UNUserNotificationCenterDelegate {
    private let center = UNUserNotificationCenter.current()
    private let identifier = RestNotificationID.request
    private var deadline: String?
    private var fired: String?
    private var previousEnd: Double?
    private var task: Task<Void, Never>?

    override init() {
        super.init()
        center.delegate = self
    }

    func update(_ workout: WatchLift?) {
        let end = workout?.restEnd ?? 0
        let key = workout.flatMap { lift in lift.restSet.map { "\(lift.id)/\($0)/\((end * 1000).rounded())" } }
        guard deadline != key else { return }
        let now = Date().timeIntervalSince1970
        if let previousEnd, let deadline, (0...1).contains(now - previousEnd), WKExtension.shared().applicationState == .active {
            buzz(deadline)
        }
        previousEnd = end
        deadline = key
        task?.cancel()
        center.removePendingNotificationRequests(withIdentifiers: [identifier])
        guard let key, end > Date().timeIntervalSince1970 else { return }
        task = Task {
            async let scheduled: Void = schedule(key, end: end, exercise: workout?.exercise)
            let delay = max(0, end - Date().timeIntervalSince1970)
            try? await Task.sleep(for: .seconds(delay))
            if !Task.isCancelled, deadline == key, WKExtension.shared().applicationState == .active { buzz(key) }
            await scheduled
        }
    }

    private func schedule(_ key: String, end: Double, exercise: String?) async {
        guard (try? await center.requestAuthorization(options: [.alert, .sound])) == true,
              deadline == key, !Task.isCancelled else { return }
        let delay = end - Date().timeIntervalSince1970
        guard delay > 0 else { return }
        let content = UNMutableNotificationContent()
        content.title = "Rest complete"
        content.body = exercise ?? "All sets complete"
        content.threadIdentifier = RestNotificationID.thread
        content.sound = .default
        content.userInfo = ["timer": key]
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: delay, repeats: false)
        try? await center.add(UNNotificationRequest(identifier: identifier, content: content, trigger: trigger))
    }

    private func buzz(_ key: String) {
        guard fired != key else { return }
        fired = key
        WKInterfaceDevice.current().play(.notification)
    }

    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                             withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        let key = notification.request.content.userInfo["timer"] as? String
        Task { @MainActor in
            if let key, key == deadline { buzz(key) }
            completionHandler([])
        }
    }
}
