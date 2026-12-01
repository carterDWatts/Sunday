import SwiftUI

struct WatchProgressBar: View {
    let fraction: Double
    var projected: Double?
    let accent: Color

    var body: some View {
        GeometryReader { area in
            ZStack(alignment: .leading) {
                Capsule().fill(accent.opacity(0.15))
                if let projected {
                    Capsule().fill(accent.opacity(0.43)).frame(width: area.size.width * min(1, max(0, projected)))
                }
                Capsule().fill(accent).frame(width: area.size.width * min(1, max(0, fraction)))
            }
        }.frame(height: 3).accessibilityHidden(true)
    }
}

struct WatchRoutineButton: View {
    let routine: WatchRoutine
    let scheduled: Bool
    let accent: Color
    let select: () -> Void

    var body: some View {
        Button(action: select) {
            HStack(spacing: 7) {
                VStack(alignment: .leading, spacing: 3) {
                    if scheduled { Text("Today").font(.caption2).foregroundStyle(accent) }
                    Text(routine.title).font(.subheadline).lineLimit(3).multilineTextAlignment(.leading)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                Image(systemName: "chevron.right").font(.caption2).foregroundStyle(.secondary)
            }
            .padding(.horizontal, 10).padding(.vertical, 8)
            .frame(maxWidth: .infinity, minHeight: 40, alignment: .leading)
            .background(.white.opacity(0.08), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(routine.title)
        .accessibilityValue(scheduled ? "Today" : "")
    }
}

struct WatchRoutinePreview: View {
    let routine: WatchRoutine
    let accent: Color
    let start: () -> Void
    @Environment(\.dismiss) private var dismiss
    private var exercises: [WatchSetRow] {
        var ids = Set<String>()
        return routine.rows.filter { ids.insert($0.group ?? $0.exercise).inserted }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 8) {
                    Text(routine.title).font(.headline).fixedSize(horizontal: false, vertical: true)
                        .accessibilityIdentifier("routinePreviewTitle")
                    Button {
                        dismiss()
                        start()
                    } label: {
                        Label("Start workout", systemImage: "play.fill").font(.subheadline)
                            .frame(maxWidth: .infinity, minHeight: 37)
                            .background(accent, in: Capsule()).foregroundStyle(.black)
                    }.buttonStyle(.plain)
                    ForEach(exercises, id: \.token) { exercise in
                        HStack(alignment: .firstTextBaseline, spacing: 5) {
                            Text(exercise.exercise).font(.subheadline)
                                .fixedSize(horizontal: false, vertical: true)
                                .frame(maxWidth: .infinity, alignment: .leading)
                            let count = routine.rows.filter { ($0.group ?? $0.exercise) == (exercise.group ?? exercise.exercise) }.count
                            Text("\(count) \(count == 1 ? "set" : "sets")").font(.caption2).foregroundStyle(.secondary)
                        }.accessibilityElement(children: .combine)
                    }
                }.padding(.horizontal, 4)
            }.navigationTitle("Workout")
        }
    }
}

struct WatchActiveWorkout: View {
    let lift: WatchLift
    let accent: Color
    let legacyUnavailable: Bool
    let edit: (WatchSetRow) -> Void
    let perform: (WatchCommand.Action) -> Void
    let endWorkout: () -> Void

    private var current: WatchSetRow? { lift.rows?.first { !$0.completed } }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(lift.title).font(.caption).lineLimit(1)
            Text("\(lift.completed) of \(lift.total) sets").font(.caption2).foregroundStyle(.secondary)
            WatchProgressBar(fraction: Double(lift.completed) / Double(max(1, lift.total)), accent: accent)
        }
        if let deadline = lift.restEnd {
            TimelineView(.periodic(from: .now, by: 1)) { tick in
                let remaining = deadline - tick.date.timeIntervalSince1970
                if remaining > 0 { rest(remaining) }
            }
        }
        if let row = current {
            VStack(alignment: .leading, spacing: 4) {
                Text(row.exercise).font(.subheadline.weight(.semibold))
                    .fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 4) {
                    Button { edit(row) } label: {
                        HStack(spacing: 3) {
                            column("Set", ordinal(row)).frame(width: 23)
                            if let v = row.values {
                                if v.weighted { column(v.weightUnit, number(v.weight)) }
                                if v.kind == "distance_duration" { column(v.distanceUnit, number(v.distance)) }
                                if v.timed { column("Sec", number(v.seconds)) }
                                else { column("Reps", v.reps.map(String.init) ?? "—").frame(idealWidth: 30, maxWidth: 33) }
                            } else { Text(row.detail).font(.caption).frame(maxWidth: .infinity) }
                        }
                        .padding(.horizontal, 3).frame(maxWidth: .infinity, minHeight: 42)
                        .background(accent.opacity(0.12), in: RoundedRectangle(cornerRadius: 9))
                    }.buttonStyle(.plain).disabled(row.values == nil)
                     .accessibilityLabel("Edit set values").accessibilityValue("Set \(ordinal(row)), \(row.detail)")
                    Button { perform(.complete) } label: {
                        Image(systemName: "checkmark.circle").font(.title3).foregroundStyle(accent)
                            .frame(width: 34, height: 44).contentShape(Rectangle())
                    }.buttonStyle(.plain).disabled(!row.valid)
                     .accessibilityLabel("Complete set")
                }
            }
        } else if lift.rows == nil, let exercise = lift.exercise {
            Text(exercise).font(.subheadline)
            if let detail = lift.detail { Text(detail).font(.caption) }
            if lift.nextToken != nil {
                Button("Complete set") { perform(.complete) }.disabled(legacyUnavailable)
            }
        }
        if lift.rows != nil {
            Divider()
            Button(action: endWorkout) {
                Text(lift.completed > 0 ? "Finish workout" : "Discard workout")
                    .font(.subheadline).frame(maxWidth: .infinity, minHeight: 38)
                    .contentShape(Rectangle())
            }.buttonStyle(.plain)
                .foregroundStyle(lift.completed > 0 ? Color.primary : .secondary)
        }
    }

    private func number(_ value: Double?) -> String {
        value?.formatted(.number.precision(.fractionLength(0...2))) ?? "—"
    }

    private func ordinal(_ row: WatchSetRow) -> String {
        let group = lift.rows?.filter { ($0.group ?? $0.exercise) == (row.group ?? row.exercise) } ?? []
        return group.firstIndex(where: { $0.token == row.token }).map { String($0 + 1) } ?? "—"
    }

    private func column(_ title: String, _ value: String) -> some View {
        VStack(spacing: 2) {
            Text(title).font(.caption2).foregroundStyle(.secondary)
            Text(verbatim: value).font(.subheadline).monospacedDigit()
        }.lineLimit(1).minimumScaleFactor(0.7).frame(maxWidth: .infinity)
    }

    private func rest(_ remaining: Double) -> some View {
        let seconds = Int(ceil(remaining))
        return VStack(alignment: .leading, spacing: 3) {
            if let row = lift.rows?.first(where: { $0.token == lift.restSet }) {
                if row.exercise != current?.exercise { Text(row.exercise).font(.caption).foregroundStyle(.secondary) }
                Label("Set \(ordinal(row)) · \(row.detail)", systemImage: "checkmark.circle.fill")
                    .font(.caption2).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            HStack {
                Text("Rest").font(.caption)
                Spacer()
                Text(verbatim: String(format: "%d:%02d", seconds / 60, seconds % 60)).font(.subheadline).monospacedDigit()
            }
            WatchProgressBar(fraction: remaining / max(1, lift.restDuration ?? remaining), accent: accent)
            HStack(spacing: 3) {
                restButton("−10s", "Subtract ten seconds", .less)
                restButton("+10s", "Add ten seconds", .more)
                restButton("Skip", "Skip", .skip)
            }.disabled(legacyUnavailable)
        }
    }

    private func restButton(_ title: String, _ accessibility: String, _ action: WatchCommand.Action) -> some View {
        Button { perform(action) } label: {
            Text(title).font(.caption).lineLimit(1).minimumScaleFactor(0.8)
                .frame(maxWidth: .infinity, minHeight: 32)
                .background(.white.opacity(0.07), in: RoundedRectangle(cornerRadius: 8))
        }.buttonStyle(.plain).accessibilityLabel(accessibility)
    }
}
