import SwiftUI

struct NativeProgramsView: View {
  @EnvironmentObject var store: NativeStore
  @State private var edit: J?
  @State private var activate: J?
  @State private var delete: J?
  var body: some View {
    VStack {
      SheetHeader(title: "Programs")
      SundayList {
        Button("New program") {
          edit = [
            "id": .string(UUID().uuidString), "name": "", "mode": "flexible", "steps": [],
            "revision": 0, "reset_days": 7,
          ]
        }
        ForEach(store.training["programs"].array, id: \.["id"].string) { p in
          VStack(alignment: .leading, spacing: 12) {
            HStack {
              Text(p["name"].string).font(.headline)
              if store.training["program_state"]["program_id"] == p["id"] {
                Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
              }
              Spacer()
              Menu {
                Button("Edit program") { edit = p }
                Button("Delete program", role: .destructive) { delete = p }
              } label: {
                Image(systemName: "ellipsis").frame(width: 32, height: 32)
              }
            }
            Text(description(p)).font(.subheadline).foregroundStyle(.secondary)
            HStack {
              Button(
                store.training["program_state"]["program_id"] == p["id"]
                  ? "Schedule and progress" : "Use program"
              ) { activate = p }.accessibilityIdentifier("activate-" + p["id"].string)
              if store.training["program_state"]["program_id"] == p["id"] {
                Button("Disable") {
                  store.change(
                    "program_activate",
                    [
                      "program_id": .null,
                      "expected_revision": store.training["program_state"]["revision"],
                    ])
                }
              }
            }.font(.subheadline)
          }.padding(.vertical, 8)
        }
      }.listStyle(.plain).scrollContentBackground(.hidden)
    }.sheet(isPresented: Binding(get: { edit != nil }, set: { if !$0 { edit = nil } })) {
      if let edit { NativeProgramEditor(program: edit).sundaySheet() }
    }
    .sheet(isPresented: Binding(get: { activate != nil }, set: { if !$0 { activate = nil } })) {
      if let activate { NativeProgramActivation(program: activate).sundaySheet() }
    }
    .confirmationDialog(
      "Delete program?",
      isPresented: Binding(get: { delete != nil }, set: { if !$0 { delete = nil } }),
      titleVisibility: .visible
    ) {
      Button("Delete program", role: .destructive) {
        if let delete {
          store.change(
            "program_delete", ["id": delete["id"], "expected_revision": delete["revision"]])
        }
        delete = nil
      }
    } message: {
      Text("Your workout history will remain.")
    }
  }
  private func description(_ p: J) -> String {
    let count = p["steps"].array.count
    if p["mode"].string == "flexible" {
      return p["reset_days"].isNull
        ? "\(count) workouts · flexible sequence"
        : "\(count) workouts every \(p["reset_days"].int) days"
    }
    return p["mode"].string == "weekly" ? "Weekly schedule" : "\(count)-day repeating cycle"
  }
}
struct ProgramStep: Identifiable {
  var id = UUID()
  var routineID: String
}
struct NativeProgramEditor: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let program: J
  @State private var name = ""
  @State private var mode = "flexible"
  @State private var reset = true
  @State private var days = "7"
  @State private var notes = ""
  @State private var steps: [ProgramStep] = []
  var body: some View {
    VStack {
      HStack {
        Button("Cancel") { dismiss() }
        Spacer()
        Text("Program").font(.headline)
        Spacer()
        Button("Save") { save() }.disabled(store.busy || name.isEmpty || steps.isEmpty)
      }.padding(20)
      SundayList {
        Section {
          TextField("Program name", text: $name)
          Picker("Schedule", selection: $mode) {
            Text("Flexible sequence").tag("flexible")
            Text("Repeating day cycle").tag("cycle")
            Text("Days of the week").tag("weekly")
          }
        }
        if mode == "flexible" {
          Section {
            Toggle("Reset after a set number of days", isOn: $reset)
            if reset {
              TextField("Number of days", text: $days).keyboardType(.numberPad)
              Text(
                "Aim to complete every workout within this period. Each reset returns to the first workout, even if some were missed."
              ).font(.caption).foregroundStyle(.secondary)
            } else {
              Text("Move to the next workout whenever you train. Choose rest days as you go.").font(
                .caption
              ).foregroundStyle(.secondary)
            }
          }
        }
        Section {
          ForEach(Array(steps.enumerated()), id: \.element.id) { index, step in
            Picker(
              mode == "weekly"
                ? ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][
                  index % 7] : "\(index+1)",
              selection: Binding(
                get: { steps.first { $0.id == step.id }?.routineID ?? "" },
                set: { value in
                  if let i = steps.firstIndex(where: { $0.id == step.id }) {
                    steps[i].routineID = value
                  }
                })
            ) {
              if mode != "flexible" { Text("Rest day").tag("") }
              ForEach(store.training["routines"].array, id: \.["id"].string) { r in
                Text(r["name"].string).tag(r["id"].string)
              }
            }
          }.onDelete { if mode != "weekly" { steps.remove(atOffsets: $0) } }.onMove {
            if mode != "weekly" { steps.move(fromOffsets: $0, toOffset: $1) }
          }
          if mode != "weekly" {
            Button("Add \(mode=="flexible" ? "workout":"day")") {
              steps.append(
                ProgramStep(routineID: store.training["routines"].array.first?["id"].string ?? ""))
            }
          }
        } header: {
          HStack {
            Text(mode == "flexible" ? "Workout order" : "Schedule")
            Spacer()
            if mode != "weekly" { EditButton() }
          }
        }
        Section("Coaching notes") { TextField("Optional notes", text: $notes, axis: .vertical) }
      }.scrollContentBackground(.hidden).scrollDismissesKeyboard(.interactively)
    }.onAppear {
      name = program["name"].string
      mode = program["mode"].string
      reset = !program["reset_days"].isNull
      days = program["reset_days"].string.nonempty ?? "7"
      notes = program["coaching_notes"].string
      steps = program["steps"].array.map { ProgramStep(routineID: $0["routine_id"].string) }
    }
    .onChange(of: mode) { _, value in
      if value == "weekly" {
        steps = Array((steps + Array(repeating: ProgramStep(routineID: ""), count: 7)).prefix(7))
          .map { ProgramStep(routineID: $0.routineID) }
      } else if value == "flexible" {
        steps.removeAll { $0.routineID.isEmpty }
      }
    }
  }
  private func save() {
    guard !reset || mode != "flexible" || ((Int(days) ?? 0) > 0 && (Int(days) ?? 0) <= 365) else {
      store.error = "Choose a reset period from 1 to 365 days."
      return
    }
    store.run {
      _ = try await store.action(
        "program_save",
        [
          "id": program["id"], "expected_revision": program["revision"], "name": .string(name),
          "mode": .string(mode),
          "reset_days": mode == "flexible" && reset ? .number(Double(Int(days) ?? 7)) : .null,
          "steps": .array(
            steps.map { ["routine_id": $0.routineID.isEmpty ? .null : .string($0.routineID)] }),
          "coaching_notes": .string(notes),
        ])
      dismiss()
    }
  }
}
struct NativeProgramActivation: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let program: J
  @State private var start = Date()
  @State private var anchor = Date()
  @State private var index = 0
  @State private var completed = Set<Int>()
  var period: Int { program["reset_days"].int }
  private var resetDay: Date {
    let elapsed = max(
      0,
      Calendar.current.dateComponents(
        [.day], from: anchor, to: max(start, dateFromDay(store.today))
      ).day ?? 0)
    return Calendar.current.date(
      byAdding: .day, value: (elapsed / max(1, period) + 1) * period, to: anchor) ?? anchor
  }
  var body: some View {
    VStack {
      SheetHeader(title: "Schedule and progress")
      SundayForm {
        Section {
          Text(program["name"].string).font(.headline)
          DatePicker("Start using program", selection: $start, displayedComponents: .date)
        }
        if program["mode"].string == "flexible", period > 0 {
          Section("Reset schedule") {
            DatePicker(
              "Period begins", selection: $anchor, in: ...start, displayedComponents: .date)
            Text("Repeats every \(period) days. Next reset: \(dateTitle(dayString(resetDay))).")
              .font(.subheadline)
            Text(
              "This date controls resets. Starting today can still join a period that began earlier."
            ).font(.caption).foregroundStyle(.secondary)
          }
        }
        if program["mode"].string != "weekly" {
          Section {
            Picker("Next workout", selection: $index) {
              ForEach(Array(program["steps"].array.enumerated()), id: \.offset) { i, step in
                Text(stepName(step)).tag(i)
              }
            }
          }
        }
        if program["mode"].string == "flexible", period > 0, dayString(start) <= store.today {
          Section("Already completed this period") {
            ForEach(Array(program["steps"].array.enumerated()), id: \.offset) { i, step in
              Button {
                if completed.contains(i) { completed.remove(i) } else { completed.insert(i) }
                if completed.contains(index) {
                  index = program["steps"].array.indices.first { !completed.contains($0) } ?? 0
                }
              } label: {
                HStack {
                  Text(stepName(step))
                  Spacer()
                  Image(systemName: completed.contains(i) ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(
                      completed.contains(i) ? SundayPalette(night: store.night).accent : .secondary)
                }.frame(maxWidth: .infinity).padding(.vertical, 4)
              }.accessibilityLabel("Already completed " + stepName(step))
                .accessibilityValue(completed.contains(i) ? "Completed" : "Not completed")
            }
            Text("These mark program progress only. They don’t create workout history.").font(
              .caption
            ).foregroundStyle(.secondary)
          }
        }
      }.scrollContentBackground(.hidden)
      Button(
        store.training["program_state"]["program_id"] == program["id"]
          ? "Save schedule" : "Make active"
      ) { save() }.disabled(store.busy).buttonStyle(.borderedProminent)
        .padding(.horizontal, 20).padding(.bottom, 16)
    }.onAppear {
      start = dateFromDay(store.today)
      anchor = start
      let current = store.training["program_state"]
      if current["program_id"] == program["id"] {
        start = dateFromDay(current["start_date"].string)
        anchor = dateFromDay(current["reset_anchor_date"].string)
        index = store.training["scheduled_workout"]["index"].int
        completed = Set(store.training["scheduled_workout"]["completed_indices"].array.map(\.int))
      }
    }
  }
  private func stepName(_ step: J) -> String {
    store.training["routines"].array.first { $0["id"] == step["routine_id"] }?["name"].string
      ?? "Rest day"
  }
  private func save() {
    store.run {
      _ = try await store.action(
        "program_activate",
        [
          "program_id": program["id"], "program_revision": program["revision"],
          "expected_revision": store.training["program_state"]["revision"],
          "start_date": .string(dayString(start)),
          "reset_anchor_date": .string(dayString(min(start, anchor))),
          "start_index": .number(Double(index)),
          "completed_indices": .array(completed.sorted().map { .number(Double($0)) }),
        ])
      dismiss()
    }
  }
}
