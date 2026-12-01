import SwiftUI
import WatchKit

@main
struct SundayWatchApp: App {
    @StateObject private var connection = WatchConnection()
    var body: some Scene {
        WindowGroup { WatchHome(connection: connection) }
    }
}

struct WatchHome: View {
    @ObservedObject var connection: WatchConnection
    @Environment(\.scenePhase) private var scenePhase
    @State private var page = 0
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
                            metric("Calories", today.calories, today.calorieGoal, "cal")
                            metric("Protein", today.protein, today.proteinGoal, "g")
                            if let sleep = today.sleep { metric("Sleep", sleep, nil, "h") }
                            if !today.meals.isEmpty {
                                Divider()
                                Label("Planned meals", systemImage: "fork.knife").font(.caption).foregroundStyle(accent)
                                ForEach(today.meals.indices, id: \.self) { Text(today.meals[$0]).font(.body) }
                            }
                            if let lifting = today.lifting { item("Lifting", lifting, "dumbbell") }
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
                            Text(lift.title).font(.headline)
                            Text("\(lift.completed) of \(lift.total) sets").font(.caption).foregroundStyle(.secondary)
                            bar(Double(lift.completed) / Double(max(1, lift.total)))
                            if let end = lift.restEnd {
                                TimelineView(.periodic(from: .now, by: 1)) { tick in
                                    if end > tick.date.timeIntervalSince1970 {
                                        rest(lift, remaining: end - tick.date.timeIntervalSince1970)
                                    }
                                }
                            }
                            if let exercise = lift.exercise {
                                Text(exercise).font(.headline)
                                if let detail = lift.detail { Text(detail).font(.body) }
                                if lift.nextToken != nil {
                                    Button { connection.perform(.complete) } label: { Label("Complete set", systemImage: "checkmark") }
                                        .buttonStyle(.borderedProminent).tint(accent).foregroundStyle(.black)
                                        .disabled(!connection.reachable || connection.busy)
                                } else { Text("Enter set values on iPhone.").font(.caption).foregroundStyle(.secondary) }
                            } else { Text(lift.total == 0 ? "Add exercises on iPhone." : "All sets complete. Finish on iPhone.").font(.body) }
                        } else {
                            Image(systemName: "dumbbell").foregroundStyle(accent)
                            Text("Start a workout on your iPhone.").foregroundStyle(.secondary)
                        }
                        connectionStatus
                    }.frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 7).padding(.bottom, 14)
                }.navigationTitle("Lifting")
            }.tag(1)
        }
        .tint(accent)
        .tabViewStyle(.page)
        .onAppear { page = connection.dashboard.workout == nil ? 0 : 1 }
        .onChange(of: connection.dashboard.workout?.id) { old, new in if old == nil && new != nil { page = 1 } }
        .onChange(of: scenePhase) { _, phase in if phase == .active { connection.refresh() } }
        .alert("Sunday", isPresented: Binding(get: { connection.message != nil }, set: { if !$0 { connection.message = nil } })) {
            Button("OK") { connection.message = nil }
        } message: { Text(connection.message ?? "") }
    }

    @ViewBuilder private var connectionStatus: some View {
        if !connection.reachable && connection.dashboard.today != nil {
            Label("iPhone offline", systemImage: "iphone.slash").font(.caption2).foregroundStyle(.secondary)
        }
    }
    private func dayLabel(_ day: String) -> String {
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = "yyyy-MM-dd"
        return format.date(from: day)?.formatted(.dateTime.weekday(.wide).month(.abbreviated).day()) ?? day
    }
    private func metric(_ label: String, _ value: String, _ goal: String?, _ unit: String) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(label).font(.subheadline)
            Spacer(minLength: 3)
            Text(verbatim: value + (goal.map { " / " + $0 } ?? "") + " " + unit).font(.caption).monospacedDigit()
        }.accessibilityElement(children: .combine)
    }
    private func item(_ title: String, _ value: String, _ icon: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Divider()
            Label(title, systemImage: icon).font(.caption).foregroundStyle(accent)
            Text(value)
        }
    }
    private func bar(_ fraction: Double) -> some View {
        GeometryReader { area in
            Capsule().fill(accent.opacity(0.2)).overlay(alignment: .leading) {
                Capsule().fill(accent).frame(width: area.size.width * fraction)
            }
        }.frame(height: 3).accessibilityHidden(true)
    }
    private func rest(_ lift: WatchLift, remaining: Double) -> some View {
        let seconds = Int(ceil(remaining))
        return VStack(alignment: .leading, spacing: 5) {
            HStack {
                Text("Rest").font(.caption)
                Spacer()
                Text(verbatim: String(format: "%d:%02d", seconds / 60, seconds % 60)).monospacedDigit()
            }
            bar(min(1, remaining / max(1, lift.restDuration ?? remaining)))
            HStack(spacing: 3) {
                Button("−10") { connection.perform(.less) }.accessibilityLabel("Subtract ten seconds")
                Button("+10") { connection.perform(.more) }.accessibilityLabel("Add ten seconds")
                Button("Skip") { connection.perform(.skip) }
            }.font(.caption).disabled(!connection.reachable || connection.busy)
        }
    }
}

