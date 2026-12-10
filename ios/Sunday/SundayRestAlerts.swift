import UIKit
import UserNotifications

@MainActor final class SundayRestAlerts: NSObject, UNUserNotificationCenterDelegate {
    static let shared = SundayRestAlerts()
    var pendingWorkoutID: String?

    override init() {
        super.init()
        UNUserNotificationCenter.current().delegate = self
        NotificationCenter.default.addObserver(self, selector: #selector(syncBell),
            name: .sundayWorkoutChanged, object: nil)
        syncBell()
    }

    @objc private func syncBell() {
        WorkoutRestBell.shared.update(WorkoutActivityStore.snapshot)
    }

    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                             withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([])
    }
    nonisolated func userNotificationCenter(_ center:UNUserNotificationCenter,didReceive response:UNNotificationResponse,withCompletionHandler completionHandler:@escaping ()->Void) {
        Task { @MainActor in
            if response.notification.request.identifier==WorkoutRestNotice.identifier {
                self.pendingWorkoutID=response.notification.request.content.userInfo["workoutID"] as? String
                NotificationCenter.default.post(name:Notification.Name("SundayWorkoutAction"),object:nil)
            }
            SundayReplyNotifications.shared.open(response.notification.request.content.userInfo)
            completionHandler()
        }
    }
}
