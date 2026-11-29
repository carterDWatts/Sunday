import UIKit
import UserNotifications
import AudioToolbox

// Foreground audio is independent of notification permission; background delivery
// belongs to iOS. Returning after an expired rest must not play it a second time.
@MainActor final class SundayRestAlerts: NSObject, UNUserNotificationCenterDelegate {
    static let shared=SundayRestAlerts()
    private var gate=WorkoutRestSoundGate()
    private var current:WorkoutRestNotice? { get { gate.current } set { gate.current=newValue } }
    private var timer:Timer?
    private var foreground:Bool { get { gate.foreground } set { gate.foreground=newValue } }
    private var sound:SystemSoundID=0
    private var observers:[NSObjectProtocol]=[]
    var pendingWorkoutID:String?
    var onSound:((String)->Void)?

    override init() {
        super.init()
        foreground=UIApplication.shared.applicationState == .active
        UNUserNotificationCenter.current().delegate=self
        if let url=Bundle.main.url(forResource:"rest-complete",withExtension:"wav") { AudioServicesCreateSystemSoundID(url as CFURL,&sound) }
        observers.append(NotificationCenter.default.addObserver(forName:UIApplication.didEnterBackgroundNotification,object:nil,queue:.main) { [weak self] _ in
            Task { @MainActor in self?.setForeground(false) }
        })
        observers.append(NotificationCenter.default.addObserver(forName:UIApplication.didBecomeActiveNotification,object:nil,queue:.main) { [weak self] _ in
            Task { @MainActor in self?.setForeground(true) }
        })
    }
    func update(_ workout:LockWorkout?) {
        let next=WorkoutRestNotice(workout)
        guard next != current else { return }
        // The web clock can clear the deadline just before our Timer callback.
        if let previous=current,previous.end<=Date().timeIntervalSince1970 { playOnce(previous) }
        current=next
        arm()
    }
    func setForeground(_ active:Bool) {
        gate.setForeground(active)
        arm()
    }
    private func arm() {
        timer?.invalidate();timer=nil
        guard foreground,let current,current.end>Date().timeIntervalSince1970 else { return }
        timer=Timer.scheduledTimer(withTimeInterval:current.end-Date().timeIntervalSince1970,repeats:false) { [weak self] _ in
            Task { @MainActor in self?.playOnce(current) }
        }
    }
    func playOnce(_ notice:WorkoutRestNotice) {
        guard gate.take(notice) else { return }
        if sound != 0 { AudioServicesPlaySystemSound(sound) }
        onSound?(notice.key)
    }
    nonisolated func userNotificationCenter(_ center:UNUserNotificationCenter,willPresent notification:UNNotification,withCompletionHandler completionHandler:@escaping (UNNotificationPresentationOptions)->Void) {
        Task { @MainActor in
            if notification.request.identifier==WorkoutRestNotice.identifier,let notice=self.current,
               notice.key==notification.request.content.userInfo["restKey"] as? String { self.playOnce(notice) }
            completionHandler([])
        }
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
