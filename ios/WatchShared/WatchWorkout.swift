import Foundation

enum RestNotificationID {
    static let request = "sunday.workout.rest"
    static let thread = "sunday.workout"
}

struct WatchSetValues: Codable, Equatable {
    var kind: String
    var weight: Double?
    var weightUnit: String
    var reps: Int?
    var seconds: Double?
    var distance: Double?
    var distanceUnit: String
    var timed: Bool { kind == "duration" || kind == "distance_duration" }
    var weighted: Bool { ["weight_reps", "assisted_reps"].contains(kind) }
    var valid: Bool {
        if timed { return (seconds ?? 0) > 0 && (kind != "distance_duration" || (distance ?? -1) >= 0) }
        return (reps ?? 0) > 0 && (!weighted || (weight ?? -1) >= 0)
    }
    var detail: String {
        func number(_ value: Double?) -> String { value?.formatted(.number.precision(.fractionLength(0...2))) ?? "—" }
        if timed {
            let time = seconds.flatMap(Int.init(exactly:)).map { String(format: "%ld:%02ld", $0/60, $0%60) } ?? number(seconds)
            return kind == "distance_duration" ? "\(number(distance)) \(distanceUnit) · \(time)" : time
        }
        let count = reps.map(String.init) ?? "—"
        return (weighted ? "\(number(weight)) \(weightUnit) × " : "") + count + " reps"
    }
}

struct WatchSetRow: Codable, Equatable {
    var token: String
    var exercise: String
    var detail: String
    var completed: Bool
    var valid: Bool
    var rest: Double
    var values: WatchSetValues?
    var group: String?
}

struct WatchRoutine: Codable, Equatable, Identifiable {
    var id: String
    var title: String
    var rows: [WatchSetRow]
    // Preserve the template used at start, including stable set IDs and program context.
    var seed: String
}

struct WatchReceipt: Codable, Equatable {
    var writer: String
    var number: Int
}

struct WristEvent: Codable, Equatable {
    enum TemplateChoice: String, Codable { case update, values, keep }
    enum Kind: String, Codable { case start, edit, complete, rest, finish, discard }
    var kind: Kind
    var account: String
    var workoutID: String
    var number = 0
    var time: Double
    var routine: WatchRoutine?
    var token: String?
    var values: WatchSetValues?
    var previousValues: WatchSetValues?
    var previousEnd: Double?
    var end: Double?
    var duration: Double?
    var templateChoice: TemplateChoice?
}

extension WatchLift {
    mutating func summarize(_ sets: [WatchSetRow]) {
        rows = sets
        total = sets.count
        completed = sets.filter(\.completed).count
        let next = sets.first { !$0.completed }
        exercise = next?.exercise
        detail = next?.detail
        nextToken = next?.valid == true ? next?.token : nil
    }
}

struct WatchBatch: Codable {
    var writer: String
    var events: [WristEvent]
}

struct WatchWorkoutJournal: Codable {
    var writer = UUID().uuidString
    var number = 0
    var pending: [WristEvent] = []
    var base = WatchDashboard()

    mutating func append(_ event: WristEvent) {
        number += 1
        var stamped = event
        stamped.number = number
        pending.append(stamped)
    }

    mutating func adopt(_ dashboard: WatchDashboard) {
        let sameCatalog = dashboard.today?.account == base.today?.account && dashboard.catalogID == base.catalogID
        guard dashboard.revision >= base.revision else {
            if sameCatalog, base.library == nil { base.library = dashboard.library }
            return
        }
        if let receipt = dashboard.receipt, receipt.writer == writer {
            pending.removeAll { $0.account == dashboard.today?.account && $0.number <= receipt.number }
        }
        var next = dashboard
        if next.library == nil, sameCatalog { next.library = base.library }
        base = next
    }

    var batch: WatchBatch? {
        let events = pending.lazy.filter { $0.account == base.today?.account }.prefix(32)
        return events.isEmpty ? nil : WatchBatch(writer: writer, events: Array(events))
    }

    var visible: WatchDashboard {
        var state = base
        for event in pending where event.account == base.today?.account {
            if event.kind == .start, let routine = event.routine, state.workout?.id != event.workoutID {
                var lift = WatchLift(id: event.workoutID, title: routine.title, completed: 0, total: routine.rows.count)
                lift.summarize(routine.rows)
                state.workout = lift
            }
            guard var lift = state.workout, lift.id == event.workoutID else { continue }
            switch event.kind {
            case .start: continue
            case .finish, .discard:
                state.workout = nil
                continue
            case .edit, .complete:
                guard var rows = lift.rows, let i = rows.firstIndex(where: { $0.token == event.token }), !rows[i].completed else { continue }
                if event.kind == .edit, let values = event.values {
                    rows[i].values = values
                    rows[i].detail = values.detail
                    rows[i].valid = values.valid
                } else if event.kind == .complete {
                    rows[i].completed = true
                    let phoneRestStarted = (lift.restEnd ?? 0) - (lift.restDuration ?? 0)
                    if lift.restSet == event.token || phoneRestStarted <= event.time + 0.001 {
                        lift.restSet = event.end == nil ? nil : event.token
                        lift.restEnd = event.end
                        lift.restDuration = event.duration
                    }
                }
                lift.summarize(rows)
            case .rest:
                guard lift.restSet == event.token, abs((lift.restEnd ?? 0) - (event.previousEnd ?? 0)) < 0.001 else { continue }
                lift.restSet = event.end == nil ? nil : event.token
                lift.restEnd = event.end
                lift.restDuration = event.duration
            }
            state.workout = lift
        }
        return state
    }
}
