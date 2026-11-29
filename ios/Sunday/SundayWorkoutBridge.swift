import Foundation
import WebKit
@MainActor final class SundayWorkoutBridge {
    weak var webView:WKWebView?
    private var observer:NSObjectProtocol?
    init(webView:WKWebView) {
        self.webView=webView
        SundayRestAlerts.shared.update(WorkoutActivityStore.snapshot)
        observer=NotificationCenter.default.addObserver(forName:Notification.Name("SundayWorkoutAction"),object:nil,queue:.main) { [weak self] _ in Task { @MainActor in self?.deliver() } }
    }
    func handle(_ body:[String:Any]) {
        if body["kind"] as? String == "ack",let ids=body["ids"] as? [String] {
            WorkoutActivityStore.actions=WorkoutActivityStore.actions.filter { !ids.contains($0.id) };return
        }
        if body["kind"] as? String == "poll" { deliver();return }
        if !WorkoutActivityStore.actions.isEmpty { deliver();return }
        if let payload=body["snapshot"] as? [String:Any],let bytes=try? JSONSerialization.data(withJSONObject:payload),let w=try? JSONDecoder().decode(LockWorkout.self,from:bytes) { WorkoutActivityStore.snapshot=w }
        else { WorkoutActivityStore.snapshot=nil }
        SundayRestAlerts.shared.update(WorkoutActivityStore.snapshot)
        openNotifiedWorkout()
        Task { await WorkoutActivityStore.updateActivity(requestRestPermission:true) }
    }
    func deliver() {
        SundayRestAlerts.shared.update(WorkoutActivityStore.snapshot)
        openNotifiedWorkout()
        guard let bytes=try? JSONEncoder().encode(WorkoutActivityStore.actions),let json=String(data:bytes,encoding:.utf8) else { return }
        webView?.evaluateJavaScript("window.SundayWorkoutNative?.receive(\(json))",completionHandler:nil)
    }
    private func openNotifiedWorkout() {
        guard let id=SundayRestAlerts.shared.pendingWorkoutID,
              let bytes=try? JSONEncoder().encode(id),let json=String(data:bytes,encoding:.utf8) else { return }
        webView?.evaluateJavaScript("window.SundayWorkoutNative?.openWorkout(\(json))") { result,_ in
            if result as? Bool == true,SundayRestAlerts.shared.pendingWorkoutID==id { SundayRestAlerts.shared.pendingWorkoutID=nil }
        }
    }
}
