import SwiftUI
import WatchConnectivity

@MainActor
final class WatchConnection: NSObject, ObservableObject, WCSessionDelegate {
    @Published private(set) var dashboard: WatchDashboard
    @Published private(set) var reachable = false
    @Published private(set) var busy = false
    @Published var message: String?
    private let cacheKey = "sunday.watch.cache"
    private let session = WCSession.default

    override init() {
        dashboard = UserDefaults.standard.data(forKey: cacheKey).flatMap { try? JSONDecoder().decode(WatchDashboard.self, from: $0) } ?? WatchDashboard()
        super.init()
        session.delegate = self
        session.activate()
    }

    private func adopt(_ incoming: WatchDashboard) {
        guard incoming.revision >= dashboard.revision else { return }
        if dashboard.today?.account != incoming.today?.account {
            UserDefaults.standard.removeObject(forKey: "sunday.watch.foodDraft")
        }
        dashboard = incoming
        UserDefaults.standard.set(try? JSONEncoder().encode(incoming), forKey: cacheKey)
    }

    func refresh() {
        guard session.activationState == .activated else { return }
        if let bytes = session.receivedApplicationContext["dashboard"] as? Data,
           let cached = try? JSONDecoder().decode(WatchDashboard.self, from: bytes) { adopt(cached) }
        reachable = session.isReachable
        if reachable { send(WatchCommand(action: .refresh)) }
    }

    func perform(_ action: WatchCommand.Action) {
        guard let workout = dashboard.workout else { return }
        send(WatchCommand(action: action, account: dashboard.today?.account, workoutID: workout.id,
                          token: action == .complete ? workout.nextToken : workout.restSet, restEnd: workout.restEnd))
    }

    func send(_ command: WatchCommand, onError: ((String) -> Void)? = nil, onSuccess: (() -> Void)? = nil) {
        let mutation = command.action != .refresh
        let report = onError ?? { self.message = $0 }
        guard !mutation || !busy else { return }
        guard session.isReachable, let bytes = try? JSONEncoder().encode(command) else {
            if mutation { report("Reconnect your iPhone and try again.") }
            return
        }
        if mutation { busy = true; message = nil }
        session.sendMessageData(bytes) { data in
            Task { @MainActor in
                if mutation { self.busy = false }
                guard let reply = try? JSONDecoder().decode(WatchReply.self, from: data) else {
                    if mutation { report("Update Sunday on your iPhone.") }
                    return
                }
                self.adopt(reply.dashboard)
                if mutation {
                    if let error = reply.error { report(error) }
                    else { onSuccess?() }
                }
            }
        } errorHandler: { _ in
            Task { @MainActor in
                self.reachable = self.session.isReachable
                if mutation { self.busy = false; report("Check the connection to your iPhone.") }
            }
        }
    }

    nonisolated func session(_ session: WCSession, activationDidCompleteWith activationState: WCSessionActivationState, error: Error?) {
        Task { @MainActor in refresh() }
    }
    nonisolated func sessionReachabilityDidChange(_ session: WCSession) { Task { @MainActor in refresh() } }
    nonisolated func session(_ session: WCSession, didReceiveApplicationContext applicationContext: [String: Any]) {
        guard let bytes = applicationContext["dashboard"] as? Data,
              let incoming = try? JSONDecoder().decode(WatchDashboard.self, from: bytes) else { return }
        Task { @MainActor in adopt(incoming) }
    }
}

