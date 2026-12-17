import SwiftUI
import WatchKit

@main
struct SundayWatchApp: App {
    @StateObject private var connection = WatchConnection()
    var body: some Scene {
        WindowGroup { WatchHome(connection: connection) }
            .backgroundTask(.watchConnectivity) { await connection.finishBackgroundTransfer() }
    }
}

struct WatchHome: View {
    @ObservedObject var connection: WatchConnection
    @Environment(\.scenePhase) private var scenePhase
    @State private var page = 0
    @State private var selectedRoutine: WatchRoutine?
    @State private var endingWorkout: String?
    @State private var editingSet: WatchSetEdit?
    private var accent: Color {
        connection.dashboard.today?.dark == true ? Color(red: 0.64, green: 0.85, blue: 0.92) : Color(red: 0.96, green: 0.81, blue: 0.31)
    }

    var body: some View {
        TabView(selection: $page) {
            NavigationStack {
                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        if let today = connection.dashboard.today {
                            Text(verbatim: dayLabel(today.day)).font(.caption).foregroundStyle(.secondary)
                            metric("Calories", today.calories, today.calorieGoal, "cal", today.calorieProgress)
                            metric("Protein", today.protein, today.proteinGoal, "g", today.proteinProgress)
                            if let sleep = today.sleep { metric("Sleep", sleep, today.sleepGoal, "h", today.sleepProgress) }
                            if !today.meals.isEmpty {
                                Divider()
                                Label("Planned meals", systemImage: "fork.knife").font(.caption).foregroundStyle(accent)
                                ForEach(today.meals.indices, id: \.self) { Text(today.meals[$0]).font(.body) }
                            }
                            if let lifting = today.lifting {
                                if let routine = connection.dashboard.library?.first(where: { $0.id == today.suggestedRoutine }) {
                                    Button {
                                        if connection.dashboard.workout != nil { page = 1 } else { selectedRoutine = routine }
                                    } label: {
                                        HStack {
                                            item("Lifting", lifting, "dumbbell")
                                            Spacer()
                                            Image(systemName: "chevron.right").font(.caption2).foregroundStyle(.secondary)
                                        }
                                    }.buttonStyle(.plain)
                                } else { item("Lifting", lifting, "dumbbell") }
                            }
                            if let run = today.run { item("Cardio", run, "shoe") }
                            Divider()
                            WatchFoodEntry(connection: connection, account: today.account).id(today.account)
                        } else { Text("Open Sunday on your iPhone to sync Today.").foregroundStyle(.secondary) }
                        connectionStatus
                    }.frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 7).padding(.bottom, 14)
                }.navigationTitle("Today")
            }.tag(0)
            NavigationStack {
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        if let lift = connection.dashboard.workout {
                            WatchActiveWorkout(lift: lift, accent: accent,
                                legacyUnavailable: lift.rows == nil && (!connection.reachable || connection.busy),
                                edit: { row in
                                    if let values = row.values { editingSet = WatchSetEdit(id: row.token, workoutID: lift.id, values: values) }
                                }, perform: connection.perform, endWorkout: { endingWorkout = lift.id })
                        } else if let library = connection.dashboard.library, !library.isEmpty {
                            ForEach(library.sorted { lhs, rhs in
                                if lhs.id == rhs.id { return false }
                                if lhs.id == connection.dashboard.today?.suggestedRoutine { return true }
                                if rhs.id == connection.dashboard.today?.suggestedRoutine { return false }
                                return lhs.title.localizedStandardCompare(rhs.title) == .orderedAscending
                            }) { routine in
                                WatchRoutineButton(routine: routine, scheduled: routine.id == connection.dashboard.today?.suggestedRoutine,
                                                   accent: accent) { selectedRoutine = routine }
                            }
                        } else {
                            Text(connection.dashboard.library == nil ? "Open Sunday on iPhone to sync templates." : "Create a workout template on iPhone.").foregroundStyle(.secondary)
                        }
                        connectionStatus
                    }.frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 7).padding(.bottom, 14)
                }.navigationTitle("Lifting").toolbarTitleDisplayMode(.inline)
            }.tag(1)
        }
        .tint(accent)
        .tabViewStyle(.page)
        .onAppear { page = connection.dashboard.workout == nil ? 0 : 1 }
        .onChange(of: connection.dashboard.workout?.id) { old, new in if old == nil && new != nil { page = 1 } }
        .onOpenURL { url in
            if url == WatchNutritionRecord.destination {
                selectedRoutine = nil
                editingSet = nil
                endingWorkout = nil
                page = 0
            }
        }
        .onChange(of: scenePhase) { _, phase in if phase == .active { connection.refresh() } }
        .sheet(item: $editingSet) { selection in
            WatchSetEditor(selection: selection) { values in
                connection.edit(values, workoutID: selection.workoutID, token: selection.id)
            }.tint(accent)
        }
        .sheet(item: $selectedRoutine) { routine in
            WatchRoutinePreview(routine: routine, accent: accent) { connection.start(routine) }
        }
        .confirmationDialog("End workout?", isPresented: Binding(get: { endingWorkout != nil }, set: { if !$0 { endingWorkout = nil } }), presenting: endingWorkout) { id in
            if let lift = connection.dashboard.workout, lift.completed > 0 {
                if lift.templateValueTokens != nil {
                    Button("Update template & values") { connection.endWorkout(id, discard: false, choice: .update) }
                    if lift.canUpdateValues {
                        Button("Update values only") { connection.endWorkout(id, discard: false, choice: .values) }
                    }
                    Button("Keep template as is") { connection.endWorkout(id, discard: false, choice: .keep) }
                } else {
                    Button("Save workout") { connection.endWorkout(id, discard: false) }
                }
            }
            Button("Discard workout", role: .destructive) { connection.endWorkout(id, discard: true) }
        }
        .alert("Sunday", isPresented: Binding(get: { connection.message != nil }, set: { if !$0 { connection.message = nil } })) {
            Button("OK") { connection.message = nil }
        } message: { Text(connection.message ?? "") }
    }

    @ViewBuilder private var connectionStatus: some View {
        if connection.pending {
            Label("Waiting to sync", systemImage: "arrow.triangle.2.circlepath").font(.caption2).foregroundStyle(.secondary)
        } else if !connection.reachable && connection.dashboard.today != nil {
            Label("iPhone offline", systemImage: "iphone.slash").font(.caption2).foregroundStyle(.secondary)
        }
    }
    private func dayLabel(_ day: String) -> String {
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = "yyyy-MM-dd"
        return format.date(from: day)?.formatted(.dateTime.weekday(.wide).month(.abbreviated).day()) ?? day
    }
    private func metric(_ label: String, _ value: String, _ goal: String?, _ unit: String, _ progress: WatchProgress?) -> some View {
        VStack(spacing: 4) {
          HStack(alignment: .firstTextBaseline) {
            Text(label).font(.subheadline)
            Spacer(minLength: 3)
            Text(verbatim: value + (goal.map { " / " + $0 } ?? "") + " " + unit).font(.caption).monospacedDigit()
          }
          if let progress { WatchProgressBar(fraction: progress.actual, projected: progress.planned, accent: accent) }
        }.accessibilityElement(children: .combine)
    }
    private func item(_ title: String, _ value: String, _ icon: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Divider()
            Label(title, systemImage: icon).font(.caption).foregroundStyle(accent)
            Text(value)
        }
    }
}
