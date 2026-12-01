import Foundation
import WatchConnectivity

@MainActor
final class SundayWatchPhone: NSObject, WCSessionDelegate {
    static let shared = SundayWatchPhone()
    private let key = "sunday.watch.dashboard"
    private var dashboard: WatchDashboard
    private let session: WCSession?
    var refreshToday: (() -> Void)?

    override init() {
        dashboard = UserDefaults.standard.data(forKey: key).flatMap { try? JSONDecoder().decode(WatchDashboard.self, from: $0) } ?? WatchDashboard()
        session = WCSession.isSupported() ? WCSession.default : nil
        super.init()
    }

    func start() {
        NotificationCenter.default.addObserver(self, selector: #selector(workoutChanged), name: .sundayWorkoutChanged, object: nil)
        session?.delegate = self
        session?.activate()
        workoutChanged()
    }

    func receiveToday(_ payload: Any?) {
        var today: WatchToday?
        if let object = payload as? [String: Any] {
            guard let bytes = try? JSONSerialization.data(withJSONObject: object),
                  let decoded = try? JSONDecoder().decode(WatchToday.self, from: bytes) else { return }
            today = decoded
        }
        update(today: today)
    }

    @objc private func workoutChanged() { update(today: dashboard.today) }

    private func update(today: WatchToday?) {
        var lift: WatchLift?
        if let w = WorkoutActivityStore.snapshot, w.account == today?.account {
            let next = w.sets.first { !$0.completed }
            lift = WatchLift(id: w.id, title: w.title, completed: w.sets.filter(\.completed).count,
                             total: w.sets.count, exercise: next?.exercise, detail: next?.detail,
                             nextToken: next?.valid == true ? next?.token : nil, restSet: w.restSet,
                             restEnd: w.restEnd, restDuration: w.restDuration)
        }
        guard dashboard.today != today || dashboard.workout != lift else { return }
        dashboard = WatchDashboard(revision: max(dashboard.revision.nextUp, Date().timeIntervalSince1970), today: today, workout: lift)
        UserDefaults.standard.set(try? JSONEncoder().encode(dashboard), forKey: key)
        publish()
    }

    private func publish() {
        guard let session, session.activationState == .activated, session.isPaired, session.isWatchAppInstalled,
              let bytes = try? JSONEncoder().encode(dashboard) else { return }
        try? session.updateApplicationContext(["dashboard": bytes])
    }

    func handle(_ command: WatchCommand) async -> WatchReply {
        if command.action == .refresh {
            refreshToday?()
            return WatchReply(dashboard: dashboard)
        }
        guard let account = dashboard.today?.account, command.account == account else {
            return WatchReply(dashboard: dashboard, error: "Open Sunday on your iPhone to sync your account.")
        }
        if command.action == .food {
            guard let id = command.foodID, let text = command.foodText?.trimmingCharacters(in: .whitespacesAndNewlines),
                  !text.isEmpty, text.count <= 4000 else { return WatchReply(dashboard: dashboard, error: "Enter a food first.") }
            do {
                try await WatchFoodSender.send(text: text, id: id, account: account)
                return WatchReply(dashboard: dashboard)
            } catch { return WatchReply(dashboard: dashboard, error: error.localizedDescription) }
        }
        guard let workout = WorkoutActivityStore.snapshot, workout.account == account, command.workoutID == workout.id else {
            return WatchReply(dashboard: dashboard, error: "This workout has changed.")
        }
        if command.action == .complete {
            guard let next = workout.sets.first(where: { !$0.completed }), next.valid, next.token == command.token else {
                return WatchReply(dashboard: dashboard, error: "This set has changed.")
            }
        } else {
            guard let end = workout.restEnd, end > Date().timeIntervalSince1970, let expected = command.restEnd, abs(end - expected) < 0.001,
                  let restSet = workout.restSet, restSet == command.token else {
                return WatchReply(dashboard: dashboard, error: "The rest timer has changed.")
            }
        }
        guard WorkoutActivityStore.record(workoutID: workout.id, action: command.action.rawValue, token: command.token) else {
            return WatchReply(dashboard: dashboard, error: "This workout has changed.")
        }
        Task { await WorkoutActivityStore.updateActivity() }
        workoutChanged()
        return WatchReply(dashboard: dashboard)
    }

    nonisolated func session(_ session: WCSession, didReceiveMessageData messageData: Data, replyHandler: @escaping (Data) -> Void) {
        Task { @MainActor in
            guard let command = try? JSONDecoder().decode(WatchCommand.self, from: messageData) else { replyHandler(Data()); return }
            let reply = await handle(command)
            replyHandler((try? JSONEncoder().encode(reply)) ?? Data())
        }
    }

    nonisolated func session(_ session: WCSession, activationDidCompleteWith activationState: WCSessionActivationState, error: Error?) {
        Task { @MainActor in publish() }
    }
    nonisolated func sessionWatchStateDidChange(_ session: WCSession) { Task { @MainActor in publish() } }
    nonisolated func sessionDidBecomeInactive(_ session: WCSession) {}
    nonisolated func sessionDidDeactivate(_ session: WCSession) { session.activate() }
}

