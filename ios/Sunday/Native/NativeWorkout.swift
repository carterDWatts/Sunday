import SwiftUI

struct NumberTarget: Identifiable {
  let id = UUID()
  let row: UUID
  let key: String
  let title: String
  let value: Double?
}
struct NativeWorkoutView: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  @State private var target: NumberTarget?
  @State private var movement = false
  @State private var range: String?
  @State private var discard = false
  @State private var finish = false
  var body: some View {
    VStack(spacing: 0) {
      HStack {
        Button {
          dismiss()
        } label: {
          Image(systemName: "chevron.down").frame(width: 36, height: 36)
        }.accessibilityLabel("Minimize workout")
        TimelineView(.periodic(from: .now, by: 1)) { c in
          Text(
            restText(workoutElapsed(store.workout?.value["started_at"].string ?? "", now: c.date))
          )
          .font(.subheadline).monospacedDigit().foregroundStyle(.secondary)
          .accessibilityIdentifier("workout-elapsed")
        }
        Spacer()
        Button("Finish") { finish = true }.disabled(
          store.busy || store.workout?.rows.contains(where: { $0.value["completed"].bool }) != true)
      }.padding(.horizontal, 16).padding(.top, 12)
      if store.dirty {
        HStack {
          Text("Saved on this device").font(.caption2).foregroundStyle(.secondary)
          if !store.busy { Button("Sync") { Task { await store.syncWorkout() } }.font(.caption2) }
        }
      }
      SundayList {
        if let w = store.workout {
          VStack(alignment: .leading, spacing: 8) {
            TextField(
              "Workout name",
              text: Binding(
                get: { store.workout?.value["activity"].string ?? "" },
                set: { text in store.editWorkout { $0.value["activity"] = .string(text) } })
            ).font(.title2.weight(.semibold))
            Text(dateTitle(w.value["date"].string)).font(.subheadline).foregroundStyle(.secondary)
          }.listRowSeparator(.hidden)
          ForEach(w.groups, id: \.self) { group in
            let rows = w.rows.filter { $0.group == group }
            HStack {
              Text(rows.first?.value["exercise"].string ?? "").font(.headline).foregroundStyle(
                SundayPalette(night: store.night).accent)
              Spacer()
              Menu {
                Button("Rep range") { range = group }
                Button("Remove exercise", role: .destructive) {
                  store.editWorkout { $0.rows.removeAll { $0.group == group } }
                }
              } label: {
                Image(systemName: "ellipsis").frame(width: 32, height: 36)
              }.accessibilityLabel("Exercise options")
            }.listRowSeparator(.hidden).padding(.top, 12)
            WorkoutColumnHeader(
              timed: rows.first?.value["tracking_type"].string.contains("duration") == true,
              unit: store.unit
            ).listRowSeparator(.hidden)
            ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
              NativeSetRow(
                row: row, number: index + 1,
                edit: { key, title, value in
                  target = NumberTarget(row: row.id, key: key, title: title, value: value)
                }
              )
              .listRowSeparator(.hidden).listRowInsets(
                EdgeInsets(top: 0, leading: 20, bottom: 0, trailing: 20)
              )
              .swipeActions {
                Button("Delete set", role: .destructive) {
                  if store.rest?.rowID == row.id { store.skipRest() }
                  store.editWorkout { $0.rows.removeAll { $0.id == row.id } }
                }
              }
            }
            if let offer = w.suggestion(group) {
              VStack(alignment: .leading, spacing: 8) {
                Text(
                  offer.up
                    ? "Top of your range last time. Try \(displayNumber(offer.weight)) \(offer.unit) × \(Int(offer.reps))?"
                    : "Below \(Int(offer.reps)) reps. Try \(displayNumber(offer.weight)) \(offer.unit) for the remaining sets?"
                ).font(.subheadline)
                HStack {
                  Button("Apply") { store.editWorkout { $0.decide(offer, accept: true) } }
                  Button("Dismiss") { store.editWorkout { $0.decide(offer, accept: false) } }
                }
              }.listRowSeparator(.hidden)
            }
            Button("+ Add Set (\(restText(rows.last?.value["rest_seconds"].double ?? 120)))") {
              store.editWorkout { $0.addSet(group: group) }
            }.font(.subheadline).foregroundStyle(.secondary).frame(maxWidth: .infinity)
              .listRowSeparator(.hidden)
          }
          Button("Add Exercise") { movement = true }.frame(maxWidth: .infinity).padding(
            .vertical, 15
          ).listRowSeparator(.hidden)
          Button("Discard workout", role: .destructive) { discard = true }.font(.subheadline).frame(
            maxWidth: .infinity
          ).padding(.vertical, 15).listRowSeparator(.hidden)
        }
      }.listStyle(.plain).buttonStyle(SundayButtonStyle()).scrollContentBackground(.hidden)
        .scrollDismissesKeyboard(.interactively)
    }
    .task { await store.loadMovements() }
    .sheet(item: $target) { t in
      NativeNumberPad(
        title: t.title, value: t.value,
        timer: ["rest_seconds", "duration_seconds"].contains(t.key),
        decimal: ["weight", "distance"].contains(t.key)
      ) { value in
        store.editWorkout { w in
          w.set(t.row, t.key, value.map(J.number) ?? .null)
          if t.key == "weight" { w.set(t.row, "weight_unit", .string(store.unit)) }
          if t.key == "distance" {
            w.set(t.row, "distance_unit", .string(store.metric ? "km" : "mi"))
          }
        }
      }.presentationDetents([.height(350)]).presentationDragIndicator(.visible)
    }
    .sheet(isPresented: $movement) {
      NativeMovementPicker { m in store.editWorkout { $0.addMovement(m, metric: store.metric) } }
        .sundaySheet()
    }
    .sheet(isPresented: Binding(get: { range != nil }, set: { if !$0 { range = nil } })) {
      if let range {
        NativeRepRange(
          config: store.workout?.rows.first { $0.group == range }?.value["rep_range"] ?? .null
        ) { config in
          store.editWorkout { w in
            for i in w.rows.indices where w.rows[i].group == range {
              w.rows[i].value["rep_range"] = config
            }
          }
        }.sundaySheet()
      }
    }
    .confirmationDialog("Discard this workout?", isPresented: $discard, titleVisibility: .visible) {
      Button("Discard workout", role: .destructive) {
        store.run { try await store.finishWorkout(discard: true) }
      }
    } message: {
      Text("Your completed workout history stays unchanged.")
    }
    .confirmationDialog("Finish workout?", isPresented: $finish, titleVisibility: .visible) {
      Button("Save completed workout") { store.run { try await store.finishWorkout() } }
    } message: {
      Text("Only checked sets will be logged.")
    }
  }
}
struct WorkoutColumnHeader: View {
  var timed: Bool
  var unit: String
  var body: some View {
    HStack(spacing: 8) {
      Text("Set").frame(width: 25)
      Text("Previous").frame(maxWidth: .infinity)
      Text(timed ? "Distance" : unit).frame(width: 70)
      Text(timed ? "Time" : "Reps").frame(width: 62)
      Image(systemName: "checkmark").frame(width: 32)
    }.font(.caption).foregroundStyle(.secondary).padding(.vertical, 3)
  }
}
struct NativeSetRow: View {
  @EnvironmentObject var store: NativeStore
  let row: WorkoutRow
  let number: Int
  let edit: (String, String, Double?) -> Void
  private var value: J { row.value }
  private var timed: Bool { value["tracking_type"].string.contains("duration") }
  private var prior: J? {
    WorkoutDraft.best(
      value, workouts: store.state["workouts"].array, unit: store.unit, movements: store.movements,
      today: store.today)
  }
  private var label: String { value["exercise"].string + " set \(number)" }
  private var distance: Double? {
    value["distance"].double.map {
      WorkoutDraft.convertDistance(
        $0, from: value["distance_unit"].string, to: store.metric ? "km" : "mi")
    }
  }
  private var weight: Double? {
    value["weight"].double.map {
      WorkoutDraft.convert($0, from: value["weight_unit"].string, to: store.unit)
    }
  }
  var body: some View {
    VStack(spacing: 0) {
      HStack(spacing: 8) {
        Text("\(number)").font(.subheadline).frame(width: 25).foregroundStyle(
          value["completed"].bool ? .green : .primary)
        Button {
          if let prior {
            store.editWorkout { w in
              for key in [
                "weight", "weight_unit", "reps", "duration_seconds", "distance", "distance_unit",
              ] where !prior[key].isNull { w.set(row.id, key, prior[key]) }
            }
          }
        } label: {
          Text(previousText).font(.caption).foregroundStyle(.secondary).lineLimit(2).frame(
            maxWidth: .infinity, minHeight: 40)
        }.buttonStyle(SundayButtonStyle()).disabled(prior == nil).accessibilityLabel(
          "Apply previous to " + label)
        if value["tracking_type"].string == "reps" || value["tracking_type"].string == "duration" {
          Text("—").foregroundStyle(.tertiary).frame(width: 70)
        } else {
          entry(timed ? "distance" : "weight", timed ? distance : weight, width: 70)
        }
        entry(
          timed ? "duration_seconds" : "reps", value[timed ? "duration_seconds" : "reps"].double,
          width: 62)
        Button {
          let required = timed ? "duration_seconds" : "reps"
          if !value["completed"].bool && value[required].isNull {
            edit(required, label + (timed ? " time" : " reps"), nil)
            return
          }
          store.toggleSet(row.id)
        } label: {
          Image(systemName: "checkmark").font(
            .system(size: 19, weight: value["completed"].bool ? .semibold : .regular)
          ).foregroundStyle(value["completed"].bool ? .green : .secondary).frame(
            width: 32, height: 42
          ).contentShape(Rectangle())
        }.buttonStyle(SundayButtonStyle()).accessibilityLabel("Complete " + label)
          .accessibilityValue(
            value["completed"].bool ? "1" : "0")
      }
      TimelineView(.periodic(from: .now, by: 1)) { c in
        let rest = store.rest
        let active = rest?.rowID == row.id && (rest?.remaining(c.date) ?? 0) > 0
        VStack(spacing: 4) {
          if active, let rest {
            HStack {
              Button("−10s") { store.adjustRest(-10) }
              Spacer()
              Text(restText(rest.remaining(c.date))).monospacedDigit()
              Spacer()
              Button("+10s") { store.adjustRest(10) }
              Button("Skip") { store.skipRest() }.padding(.leading, 8)
            }.font(.caption)
            ProgressView(
              value: min(rest.duration, rest.remaining(c.date)), total: max(1, rest.duration)
            ).scaleEffect(x: 1, y: 0.65)
          } else {
            HStack {
              Rectangle().fill(SundayPalette(night: store.night).line).frame(height: 1)
              Button(restText(value["rest_seconds"].double ?? 120)) {
                edit("rest_seconds", label + " rest time", value["rest_seconds"].double ?? 120)
              }.font(.caption).frame(width: 55)
              Rectangle().fill(SundayPalette(night: store.night).line).frame(height: 1)
            }
          }
        }.frame(height: 42)
      }
    }
  }
  private func entry(_ key: String, _ number: Double?, width: Double) -> some View {
    Button {
      edit(
        key,
        label + " "
          + (key == "weight"
            ? "weight in " + store.unit : key == "duration_seconds" ? "time" : key),
        number)
    } label: {
      Text(key == "duration_seconds" ? restText(number ?? 0) : displayNumber(number)).font(
        .system(size: 18)
      ).monospacedDigit().frame(width: width, height: 35).background(
        SundayPalette(night: store.night).surface.opacity(value["completed"].bool ? 0 : 1),
        in: RoundedRectangle(cornerRadius: 7))
    }.buttonStyle(SundayButtonStyle()).accessibilityLabel(label + " " + key).accessibilityValue(
      number.map { displayNumber($0) } ?? "Empty")
  }
  private var previousText: String {
    guard let prior else { return "—" }
    if timed { return restText(prior["duration_seconds"].double ?? 0) }
    if prior["weight"].isNull { return displayNumber(prior["reps"].double) + " reps" }
    return displayNumber(prior["weight"].double) + " " + store.unit + " × "
      + displayNumber(prior["reps"].double)
  }
}
struct NativeWorkoutHistory: View {
  @EnvironmentObject var store: NativeStore
  let workout: J
  @State private var edit = false
  var body: some View {
    VStack {
      SheetHeader(title: "Workout")
      Page(title: workout["activity"].string) {
        Text(dateTitle(workout["day"].string)).foregroundStyle(.secondary)
        ForEach(Array(workout["sets"].array.enumerated()), id: \.offset) { _, r in
          HStack {
            Text(r["exercise"].string)
            Spacer()
            Text(
              displayNumber(
                r["weight"].double.map {
                  WorkoutDraft.convert($0, from: r["weight_unit"].string, to: store.unit)
                }) + " " + store.unit + " × " + displayNumber(r["reps"].double)
            ).font(.caption)
          }
        }
        Button("Save as template") { edit = true }
      }
    }.sheet(isPresented: $edit) {
      NativeTemplateEditor(routine: [
        "id": .string(UUID().uuidString), "name": workout["activity"], "sets": workout["sets"],
        "revision": 0,
      ]).sundaySheet()
    }
  }
}
