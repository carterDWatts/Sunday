import SwiftUI
import WatchConnectivity
import WidgetKit

@MainActor
final class WatchConnection: NSObject, ObservableObject, WCSessionDelegate {
    @Published private(set) var dashboard: WatchDashboard
    @Published private(set) var reachable = false
    @Published private(set) var busy = false
    @Published var message: String?
    @Published private(set) var pending = false
    private let journalKey = "sunday.watch.workoutJournal"
    private var journal: WatchWorkoutJournal
    private let alerts = WatchRestAlerts()
    private let session = WCSession.default
    private var retry: Task<Void, Never>?

    override init() {
        let defaults = UserDefaults.standard
        journal = defaults.data(forKey: journalKey).flatMap { try? JSONDecoder().decode(WatchWorkoutJournal.self, from: $0) }
            ?? WatchWorkoutJournal(base: defaults.data(forKey: "sunday.watch.cache").flatMap { try? JSONDecoder().decode(WatchDashboard.self, from: $0) } ?? WatchDashboard())
        dashboard = journal.visible
        super.init()
        pending = journal.batch != nil
        cacheNutrition(journal.base.nutritionRecord)
        alerts.update(dashboard.workout)
        #if DEBUG && targetEnvironment(simulator)
        if ProcessInfo.processInfo.arguments.contains("-disconnected-workout-test") { return }
        #endif
        session.delegate = self
        session.activate()
    }

    private func persist() {
        UserDefaults.standard.set(try? JSONEncoder().encode(journal), forKey: journalKey)
        dashboard = journal.visible
        pending = journal.batch != nil
        cacheNutrition(journal.base.nutritionRecord)
        alerts.update(dashboard.workout)
    }

    private func cacheNutrition(_ record: WatchNutritionRecord, access: String? = nil) {
        let defaults = UserDefaults(suiteName: WatchNutritionRecord.group)
        let previous = WatchNutritionRecord.read(from: defaults)
        guard record.revision >= (previous?.revision ?? 0) else { return }
        if previous?.nutrition?.account != record.nutrition?.account { WatchNutritionAccess.clear() }
        let changed = record.store(in: defaults)
        var keyChanged = false
        if let account = record.nutrition?.account, let access {
            keyChanged = WatchNutritionAccess.save(access, account: account)
        }
        if changed || keyChanged { WidgetCenter.shared.reloadTimelines(ofKind: WatchNutritionRecord.kind) }
    }

    private func receiveNutrition(_ packet: [String: Any]) {
        guard let bytes = packet[WatchNutritionRecord.key] as? Data,
              let record = try? JSONDecoder().decode(WatchNutritionRecord.self, from: bytes) else { return }
        cacheNutrition(record, access: packet[WatchNutritionAccess.packetKey] as? String)
    }

    func finishBackgroundTransfer() async {
        // WCSession delivers on its own queue after watchOS wakes this process.
        let limit = ContinuousClock.now + .seconds(8)
        while !Task.isCancelled, ContinuousClock.now < limit,
              session.activationState != .activated || session.hasContentPending {
            try? await Task.sleep(for: .milliseconds(100))
        }
        if session.activationState == .activated { receive(session.receivedApplicationContext) }
    }

    nonisolated func session(_ session: WCSession, didReceiveUserInfo userInfo: [String:Any]) {
        Task { @MainActor in receiveNutrition(userInfo) }
    }

    private func adopt(_ incoming: WatchDashboard) {
        let oldAccount = journal.base.today?.account
        let oldCount = journal.pending.count
        journal.adopt(incoming)
        if journal.base.today?.account != oldAccount {
            UserDefaults.standard.removeObject(forKey: "sunday.watch.foodDraft")
        }
        persist()
        if oldCount != journal.pending.count || journal.base.today?.account != oldAccount { flush() }
    }

    private func receive(_ packet: [String:Any]) {
        receiveNutrition(packet)
        if let bytes = packet["workoutState"] as? Data, let state = try? WatchTransport.unpack(WatchDashboard.self, bytes) {
            adopt(state)
        } else if let bytes = packet["dashboard"] as? Data, let old = try? JSONDecoder().decode(WatchDashboard.self, from: bytes),
                  old.catalogID == nil { adopt(old) }
    }

    func refresh() {
        guard session.activationState == .activated else { return }
        receive(session.receivedApplicationContext)
        reachable = session.isReachable
        if reachable { session.sendMessage(["workoutRefresh":true], replyHandler: nil) }
        flush()
    }

    private func flush() {
        retry?.cancel()
        guard let batch = journal.batch, let bytes = try? WatchTransport.pack(batch),
              session.activationState == .activated else { return }
        try? WatchTransport.publish(bytes, key: "workoutEvents", session: session)
        if reachable {
            retry = Task { [weak self] in
                try? await Task.sleep(for: .seconds(5))
                if !Task.isCancelled { self?.flush() }
            }
        }
    }

    private func append(_ event: WristEvent) {
        journal.append(event)
        persist()
        flush()
    }

    func start(_ routine: WatchRoutine) {
        guard dashboard.workout == nil, let account = dashboard.today?.account else { return }
        append(WristEvent(kind: .start, account: account, workoutID: UUID().uuidString.lowercased(), time: Date().timeIntervalSince1970, routine: routine))
    }

    func edit(_ values: WatchSetValues, workoutID: String, token: String) {
        guard let account = dashboard.today?.account, let lift = dashboard.workout, lift.id == workoutID,
              let row = lift.rows?.first(where: { $0.token == token && !$0.completed }), values.valid else { return }
        append(WristEvent(kind: .edit, account: account, workoutID: lift.id, time: Date().timeIntervalSince1970,
                          token: token, values: values, previousValues: row.values))
    }

    func endWorkout(_ workoutID: String, discard: Bool, choice: WristEvent.TemplateChoice? = nil) {
        guard let account = dashboard.today?.account, let lift = dashboard.workout, lift.id == workoutID,
              discard || lift.completed > 0 else { return }
        if !discard && lift.templateValueTokens != nil && choice == nil { return }
        append(WristEvent(kind: discard ? .discard : .finish, account: account, workoutID: lift.id,
                          time: Date().timeIntervalSince1970, templateChoice: choice))
    }

    func perform(_ action: WatchCommand.Action) {
        guard let account = dashboard.today?.account, let lift = dashboard.workout else { return }
        if lift.rows == nil {
            send(WatchCommand(action: action, account: account, workoutID: lift.id, token: action == .complete ? lift.nextToken : lift.restSet, restEnd: lift.restEnd))
            return
        }
        let now = Date().timeIntervalSince1970
        if action == .complete, let row = lift.rows?.first(where: { !$0.completed }), row.valid {
            append(WristEvent(kind: .complete, account: account, workoutID: lift.id, time: now, token: row.token, values: row.values,
                              end: row.rest > 0 ? now + row.rest : nil, duration: row.rest > 0 ? row.rest : nil))
        } else if [.less,.more,.skip].contains(action), let previous = lift.restEnd, previous > now, let token = lift.restSet {
            let delta: Double = action == .more ? 10 : -10
            let end = action == .skip || previous + delta <= now ? nil : previous + delta
            append(WristEvent(kind: .rest, account: account, workoutID: lift.id, time: now, token: token, previousEnd: previous,
                              end: end, duration: end.map { max($0-now, (lift.restDuration ?? previous-now) + delta) }))
        }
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
                if reply.dashboard.catalogID == nil { self.adopt(reply.dashboard) }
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
        Task { @MainActor in receive(applicationContext) }
    }
    nonisolated func session(_ session: WCSession, didReceiveMessage message: [String:Any]) { Task { @MainActor in receive(message) } }
    nonisolated func session(_ session: WCSession, didReceive file: WCSessionFile) {
        guard let key = file.metadata?["packet"] as? String, let bytes = try? Data(contentsOf: file.fileURL) else { return }
        Task { @MainActor in receive([key:bytes]) }
    }
    nonisolated func session(_ session: WCSession, didFinish fileTransfer: WCSessionFileTransfer, error: Error?) { WatchTransport.remove(fileTransfer) }
}
