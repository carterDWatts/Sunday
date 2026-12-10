import AVFAudio
import Combine
import OSLog

// Once a rest uses headphones, losing them silences that rest until a private output returns.
struct RestBellRoute {
    private(set) var requiresHeadphones = false
    mutating func allows(_ outputs: [AVAudioSession.Port]) -> Bool {
        let privatePorts: Set<AVAudioSession.Port> = [.headphones, .bluetoothA2DP, .bluetoothHFP, .bluetoothLE, .usbAudio]
        if outputs.contains(where: privatePorts.contains) { requiresHeadphones = true }
        return !outputs.isEmpty && (!requiresHeadphones || outputs.allSatisfy(privatePorts.contains))
    }
}

@MainActor final class WorkoutRestBell: NSObject, AVAudioPlayerDelegate {
    static let shared = WorkoutRestBell()
    private let session = AVAudioSession.sharedInstance()
    private let log = Logger(subsystem: "com.carterwatts.sunday", category: "RestBell")
    private var notice: WorkoutRestNotice?
    private var route = RestBellRoute()
    private var interrupted = false
    private var voiceOwnsSession = false
    private var ownsSession = false
    private var observers = Set<AnyCancellable>()
    private(set) var player: AVAudioPlayer?

    override init() {
        super.init()
        let center = NotificationCenter.default
        center.publisher(for: AVAudioSession.routeChangeNotification, object: session)
            .receive(on: DispatchQueue.main).sink { [weak self] event in
                guard let self, self.notice != nil || self.player != nil else { return }
                if let previous = event.userInfo?[AVAudioSessionRouteChangePreviousRouteKey] as? AVAudioSessionRouteDescription {
                    _ = self.route.allows(previous.outputs.map(\.portType))
                }
                if self.route.allows(self.session.currentRoute.outputs.map(\.portType)) {
                    self.schedule()
                } else {
                    self.stopPlayer()
                }
            }.store(in: &observers)
        center.publisher(for: AVAudioSession.interruptionNotification, object: session)
            .receive(on: DispatchQueue.main).sink { [weak self] event in
                guard let self, let value = event.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt else { return }
                if value == AVAudioSession.InterruptionType.began.rawValue {
                    let reason = event.userInfo?[AVAudioSessionInterruptionReasonKey] as? UInt
                    // Route loss can have no matching end event. A private route may return.
                    self.interrupted = reason != AVAudioSession.InterruptionReason.routeDisconnected.rawValue
                    self.stopPlayer()
                    return
                }
                self.interrupted = false
                if let options = event.userInfo?[AVAudioSessionInterruptionOptionKey] as? UInt,
                        AVAudioSession.InterruptionOptions(rawValue: options).contains(.shouldResume) {
                    self.schedule()
                }
            }.store(in: &observers)
    }

    func update(_ workout: LockWorkout?, now: Date = Date()) {
        let next = WorkoutRestNotice(workout)
        guard next?.key != notice?.key else { return }
        let previous = notice
        notice = next
        // The web clock clears restEnd at expiry. Let both strikes ring out.
        if next == nil, let previous, previous.end <= now.timeIntervalSince1970,
           previous.workoutID == workout?.id, previous.account == workout?.account,
           workout?.sets.contains(where: { $0.token == previous.setToken && $0.completed }) == true { return }
        stopPlayer()
        let sameSet = previous != nil && next != nil && previous?.account == next?.account &&
            previous?.workoutID == next?.workoutID && previous?.setToken == next?.setToken
        if !sameSet {
            route = RestBellRoute()
            interrupted = false
        }
        // Tapping −10s may move an existing deadline to this instant.
        schedule(justShortened: sameSet && (previous?.end ?? 0) > now.timeIntervalSince1970)
    }

    func useVoiceSession(_ active: Bool) {
        guard voiceOwnsSession != active else { return }
        voiceOwnsSession = active
        if active { ownsSession = false }
        stopPlayer()
        schedule()
    }

    private func schedule(justShortened: Bool = false) {
        guard let notice, player == nil, !interrupted else { return }
        let remaining = notice.end - Date().timeIntervalSince1970
        let outputs = session.currentRoute.outputs.map(\.portType)
        guard remaining > 0 || (justShortened && remaining > -1),
              outputs.isEmpty || route.allows(outputs),
              let url = Bundle.main.url(forResource: "rest-complete", withExtension: "wav") else { return }
        do {
            if !voiceOwnsSession {
                try session.setCategory(.playback, mode: .default, options: [.mixWithOthers])
                try session.setPrefersInterruptionOnRouteDisconnect(true)
                try session.setActive(true)
                ownsSession = true
            }
            guard route.allows(session.currentRoute.outputs.map(\.portType)) else { stopPlayer(); return }
            let bell = try AVAudioPlayer(contentsOf: url)
            bell.delegate = self
            // Queue on the device clock before iOS suspends the UI or locks the screen.
            guard bell.prepareToPlay(), bell.play(atTime: bell.deviceCurrentTime + max(0.01, notice.end - Date().timeIntervalSince1970)) else {
                log.error("Could not schedule rest bell")
                stopPlayer(); return
            }
            player = bell
        } catch {
            log.error("Could not prepare rest bell: \(error.localizedDescription, privacy: .public)")
            stopPlayer()
        }
    }

    private func stopPlayer() {
        player?.stop()
        player = nil
        if ownsSession {
            ownsSession = false
            try? session.setActive(false, options: .notifyOthersOnDeactivation)
        }
    }

    nonisolated func audioPlayerDidFinishPlaying(_ finished: AVAudioPlayer, successfully ok: Bool) {
        Task { @MainActor in
            guard self.player === finished else { return }
            self.log.info("Rest bell playback finished: \(ok, privacy: .public)")
            self.stopPlayer()
            #if DEBUG
            if ok && ProcessInfo.processInfo.arguments.contains("-observeRestBell") {
                let name = CFNotificationName(rawValue: "com.carterwatts.sunday.test.rest-bell-finished" as CFString)
                CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(), name, nil, nil, true)
            }
            #endif
        }
    }
}
