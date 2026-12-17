import Foundation
import WatchConnectivity
import WebKit

@MainActor
final class SundayWatchPhone: NSObject, WCSessionDelegate {
    static let shared = SundayWatchPhone()
    private let key = "sunday.watch.dashboard"
    private var dashboard: WatchDashboard
    private let session: WCSession?
    weak var webView: WKWebView?
    private let inboxKey = "sunday.watch.workoutInbox"
    private var inbox: [String:WatchBatch] = [:]
    private var delivering = false
    private var needsDelivery = false
    var refreshToday: (() -> Void)?

    override init() {
        dashboard = UserDefaults.standard.data(forKey: key).flatMap { try? JSONDecoder().decode(WatchDashboard.self, from: $0) } ?? WatchDashboard()
        session = WCSession.isSupported() ? WCSession.default : nil
        super.init()
        inbox = UserDefaults.standard.data(forKey: inboxKey).flatMap { try? JSONDecoder().decode([String:WatchBatch].self, from: $0) } ?? [:]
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
        requestNutritionAccess()
        deliver()
    }

    @objc private func workoutChanged() { update(today: dashboard.today) }

    private func update(today: WatchToday?) {
        var lift: WatchLift?
        if let w = WorkoutActivityStore.snapshot, w.account == today?.account {
            let next = w.sets.first { !$0.completed }
            lift = WatchLift(id: w.id, title: w.title, completed: w.sets.filter(\.completed).count,
                             total: w.sets.count, exercise: next?.exercise, detail: next?.detail,
                             nextToken: next?.valid == true ? next?.token : nil, restSet: w.restSet,
                             restEnd: w.restEnd, restDuration: w.restDuration, rows: w.sets,
                             templateValueTokens: w.templateValueTokens)
        }
        guard dashboard.today != today || dashboard.workout != lift else { return }
        if dashboard.today?.account != today?.account {
            nutritionKey = nil
            accessRequest = nil
            nextAccessAttempt = .distantPast
            dashboard.library = nil
            dashboard.catalogID = nil
            dashboard.receipt = nil
        }
        dashboard.today = today
        dashboard.workout = lift
        changed()
        deliver()
    }

    func receiveLibrary(_ body: [String:Any]) {
        guard let account = body["account"] as? String, account == dashboard.today?.account,
              let rows = body["routines"] as? [[String:Any]], let data = try? JSONSerialization.data(withJSONObject: rows),
              let library = try? JSONDecoder().decode([WatchRoutine].self, from: data), library != dashboard.library else { return }
        dashboard.library = library
        dashboard.catalogID = UUID().uuidString
        changed()
    }

    private func changed() {
        dashboard.revision = max(dashboard.revision.nextUp, Date().timeIntervalSince1970)
        UserDefaults.standard.set(try? JSONEncoder().encode(dashboard), forKey: key)
        publish()
    }

    private var nutritionKey: String?
    private var accessRequest: UUID?
    private var nextAccessAttempt = Date.distantPast
    private var lastComplication: WatchNutritionRecord?
    private var lastComplicationKey: String?

    private func requestNutritionAccess() {
        guard nutritionKey == nil, accessRequest == nil, Date() >= nextAccessAttempt,
              session?.activationState == .activated, session?.isWatchAppInstalled == true,
              let account = dashboard.today?.account, let webView else { return }
        let id = UUID()
        accessRequest = id
        nextAccessAttempt = Date().addingTimeInterval(15)
        webView.callAsyncJavaScript("return await request('/api/watch/access', {account_id: account})",
                                    arguments: ["account": account], in: nil, in: .page) { [weak self] result in
            guard let self, self.accessRequest == id else { return }
            self.accessRequest = nil
            guard self.dashboard.today?.account == account,
                  case .success(let value) = result, let grant = value as? [String: String],
                  grant["account"] == account, let key = grant["key"], !key.isEmpty else { return }
            self.nutritionKey = key
            self.changed()
        }
    }

    private func publishComplication(_ packet: [String: Any], record: WatchNutritionRecord, session: WCSession) {
        guard session.isComplicationEnabled, session.remainingComplicationUserInfoTransfers > 0 else { return }
        if let previous = lastComplication, previous.nutrition == record.nutrition, lastComplicationKey == nutritionKey { return }
        session.transferCurrentComplicationUserInfo(packet)
        lastComplication = record
        lastComplicationKey = nutritionKey
    }

    private func publish() {
        guard let session, session.activationState == .activated, session.isPaired, session.isWatchAppInstalled else { return }
        requestNutritionAccess()
        let record = dashboard.nutritionRecord
        guard let bytes = try? JSONEncoder().encode(record) else { return }
        var face: [String: Any] = [WatchNutritionRecord.key: bytes]
        face[WatchNutritionAccess.packetKey] = nutritionKey
        publishComplication(face, record: record, session: session)
        do {
            let full = try WatchTransport.pack(dashboard)
            var light = dashboard
            light.library = nil
            var legacy = light
            legacy.workout?.rows = nil
            let old = try JSONEncoder().encode(legacy)
            var fallback = face
            if old.count < 8_000 { fallback["dashboard"] = old }
            if full.count > 48_000 {
                let state = try WatchTransport.pack(light)
                if state.count < 38_000 { fallback["workoutState"] = state }
            }
            try WatchTransport.publish(full, key: "workoutState", session: session, fallback: fallback)
        } catch { NSLog("Sunday Watch snapshot delivery deferred") }
    }

    private func receive(_ packet: [String:Any]) {
        if packet["workoutRefresh"] as? Bool == true { refreshToday?(); publish() }
        guard let bytes = packet["workoutEvents"] as? Data,
              let batch = try? WatchTransport.unpack(WatchBatch.self, bytes),
              let first = batch.events.first, let last = batch.events.last,
              batch.events.allSatisfy({ $0.account == first.account }), UUID(uuidString: batch.writer) != nil else { return }
        let key = batch.writer + ":" + first.account
        if dashboard.today?.account == first.account, dashboard.receipt?.writer == batch.writer,
           (dashboard.receipt?.number ?? 0) >= last.number { publish(); return }
        if last.number >= (inbox[key]?.events.last?.number ?? 0) {
            inbox[key] = batch
            saveInbox()
        }
        deliver()
    }

    private func saveInbox() {
        UserDefaults.standard.set(try? JSONEncoder().encode(inbox), forKey: inboxKey)
    }

    func deliver() {
        guard !delivering else { needsDelivery = true; return }
        guard let account = dashboard.today?.account, let webView,
              let entry = inbox.first(where: { $0.value.events.first?.account == account }),
              WorkoutActivityStore.actions.isEmpty,
              let json = try? JSONEncoder().encode(entry.value),
              let batch = try? JSONSerialization.jsonObject(with: json) else { return }
        delivering = true
        needsDelivery = false
        webView.callAsyncJavaScript("return await window.SundayWorkoutNative?.applyWatch(batch)", arguments: ["batch": batch], in: nil, in: .page) { [weak self] result in
            guard let self else { return }
            self.delivering = false
            if case .success(let value) = result, let object = value as? [String:Any],
               let number = object["number"] as? Int, number > 0, self.dashboard.today?.account == account {
                let receipt = WatchReceipt(writer: entry.value.writer, number: number)
                if self.dashboard.receipt != receipt { self.dashboard.receipt = receipt; self.changed() }
                self.inbox[entry.key]?.events.removeAll { $0.number <= number }
                if self.inbox[entry.key]?.events.isEmpty == true { self.inbox.removeValue(forKey: entry.key) }
                self.saveInbox()
            }
            if self.needsDelivery { self.deliver() }
        }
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
            var reply = await handle(command)
            reply.dashboard.library = nil
            reply.dashboard.workout?.rows = nil
            replyHandler((try? JSONEncoder().encode(reply)) ?? Data())
        }
    }

    nonisolated func session(_ session: WCSession, activationDidCompleteWith activationState: WCSessionActivationState, error: Error?) {
        Task { @MainActor in receive(session.receivedApplicationContext); publish() }
    }
    nonisolated func session(_ session: WCSession, didReceiveMessage message: [String:Any]) { Task { @MainActor in receive(message) } }
    nonisolated func session(_ session: WCSession, didReceiveApplicationContext context: [String:Any]) { Task { @MainActor in receive(context) } }
    nonisolated func session(_ session: WCSession, didReceive file: WCSessionFile) {
        guard let key = file.metadata?["packet"] as? String, let bytes = try? Data(contentsOf: file.fileURL) else { return }
        Task { @MainActor in receive([key:bytes]) }
    }
    nonisolated func session(_ session: WCSession, didFinish fileTransfer: WCSessionFileTransfer, error: Error?) { WatchTransport.remove(fileTransfer) }
    nonisolated func sessionWatchStateDidChange(_ session: WCSession) { Task { @MainActor in publish() } }
    nonisolated func sessionDidBecomeInactive(_ session: WCSession) {}
    nonisolated func sessionDidDeactivate(_ session: WCSession) { session.activate() }
}

