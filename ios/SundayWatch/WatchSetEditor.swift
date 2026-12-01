import SwiftUI

struct WatchSetEdit: Identifiable {
    let id: String
    let workoutID: String
    let values: WatchSetValues
}

struct WatchSetEditor: View {
    let selection: WatchSetEdit
    let save: (WatchSetValues) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var weight = ""
    @State private var reps = ""
    @State private var seconds = ""
    @State private var distance = ""

    private var updated: WatchSetValues? {
        var v = selection.values
        func number(_ text: String) -> Double? {
            let n = try? Double(text, format: .number)
            return n?.isFinite == true ? n : nil
        }
        if v.weighted, !weight.isEmpty { v.weight = number(weight) }
        if !v.timed, !reps.isEmpty { v.reps = Int(reps) }
        if v.timed, !seconds.isEmpty { v.seconds = number(seconds) }
        if v.kind == "distance_duration", !distance.isEmpty { v.distance = number(distance) }
        return v.valid ? v : nil
    }
    var body: some View {
        let v = selection.values
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                if v.weighted { field("Weight (\(v.weightUnit))", v.weight, $weight) }
                if v.timed { field("Time (sec)", v.seconds, $seconds) }
                else { field("Reps", v.reps.map(Double.init), $reps) }
                if v.kind == "distance_duration" { field("Distance (\(v.distanceUnit))", v.distance, $distance) }
                Button("Save") { if let updated { save(updated); dismiss() } }.disabled(updated == nil)
            }
        }.navigationTitle("Set values")
    }
    private func field(_ title: String, _ previous: Double?, _ text: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            TextField(previous?.formatted() ?? "—", text: text).accessibilityLabel(title)
        }
    }
}
