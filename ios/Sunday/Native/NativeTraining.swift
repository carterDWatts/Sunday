import SwiftUI
import UniformTypeIdentifiers

struct NativeTrainView: View {
  @EnvironmentObject var store: NativeStore
  @State private var preview: J?
  @State private var edit: J?
  @State private var programs = false
  @State private var folderName = ""
  @State private var folderPrompt = false
  @State private var delete: J?
  var body: some View {
    Page(title: "Start workout") {
      Button {
        store.run { try await store.startWorkout(nil) }
      } label: {
        Text("Start empty workout").frame(maxWidth: .infinity).padding(.vertical, 11)
      }.buttonStyle(.bordered).disabled(store.workout != nil)
      HStack {
        Text("Programs").font(.title2.weight(.semibold))
        Spacer()
        Button("Manage") { programs = true }
      }
      if !store.training["program_state"]["program_id"].isNull {
        Button {
          programs = true
        } label: {
          Label(store.training["scheduled_workout"]["program_name"].string, systemImage: "repeat")
            .frame(maxWidth: .infinity, alignment: .leading)
        }
      } else {
        Text("Choose a program to plan your next workout.").font(.subheadline).foregroundStyle(
          .secondary)
      }
      HStack {
        Text("My workouts").font(.title2.weight(.semibold))
        Spacer()
        Button {
          edit = ["id": .string(UUID().uuidString), "name": "", "sets": [], "revision": 0]
        } label: {
          Image(systemName: "plus").frame(width: 44, height: 44)
        }.accessibilityLabel("New template")
        Button {
          folderPrompt = true
        } label: {
          Image(systemName: "folder.badge.plus").frame(width: 44, height: 44)
        }.accessibilityLabel("New folder")
      }
      if !store.templateDrafts.isEmpty {
        ForEach(store.templateDrafts.keys.sorted(), id: \.self) { id in
          if let draft = store.templateDrafts[id] {
            Button {
              edit = draft.payload
            } label: {
              HStack {
                Text("Draft: " + (draft.value["name"].string.nonempty ?? "New template"))
                Spacer()
                Image(systemName: "pencil")
              }.font(.subheadline)
            }
            .contextMenu {
              Button("Discard draft", role: .destructive) {
                store.templateDrafts.removeValue(forKey: id)
                store.persist()
              }
            }
          }
        }
      }
      ForEach(store.training["library"]["folders"].array, id: \.["id"].string) { folder in
        VStack(alignment: .leading, spacing: 12) {
          HStack {
            Label(
              folder["name"].string + " (\(folder["routine_ids"].array.count))",
              systemImage: "folder"
            ).font(.headline)
            Spacer()
            Menu {
              Button("Rename folder") {
                folderName = folder["name"].string
                editFolder = folder
                folderPrompt = true
              }
              if store.training["library"]["folders"].array.count > 1 {
                Button("Remove folder", role: .destructive) { removeFolder(folder) }
              }
            } label: {
              Image(systemName: "ellipsis").frame(width: 32, height: 32)
            }
          }.contentShape(Rectangle()).dropDestination(for: String.self) { items, _ in
            guard let id = items.first else { return false }
            move(id, to: folder["id"].string, before: nil)
            return true
          }
          LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 12) {
            ForEach(folder["routine_ids"].array, id: \.self) { id in
              if let routine = store.training["routines"].array.first(where: { $0["id"] == id }) {
                NativeTemplateTile(
                  routine: routine, open: { preview = routine }, edit: { edit = routine },
                  delete: { delete = routine },
                  move: { destination in move(routine["id"].string, to: destination, before: nil) }
                )
                .contentShape(Rectangle()).draggable(routine["id"].string)
                .dropDestination(for: String.self) { items, _ in
                  guard let id = items.first else { return false }
                  move(id, to: folder["id"].string, before: routine["id"].string)
                  return true
                }
              }
            }
          }
        }.padding(.vertical, 8)
      }
    }.refreshable { await store.refresh() }
      .sheet(isPresented: Binding(get: { preview != nil }, set: { if !$0 { preview = nil } })) {
        if let preview { NativeWorkoutPreview(routine: preview).sundaySheet() }
      }
      .sheet(isPresented: Binding(get: { edit != nil }, set: { if !$0 { edit = nil } })) {
        if let edit { NativeTemplateEditor(routine: edit).sundaySheet() }
      }
      .sheet(isPresented: $programs) { NativeProgramsView().sundaySheet() }
      .alert(editFolder == nil ? "New folder" : "Rename folder", isPresented: $folderPrompt) {
        TextField("Folder name", text: $folderName)
        Button("Cancel", role: .cancel) {
          editFolder = nil
          folderName = ""
        }
        Button("Save") { saveFolder() }
      } message: {
        Text("Keep related workouts together.")
      }
      .confirmationDialog(
        "Delete template?",
        isPresented: Binding(get: { delete != nil }, set: { if !$0 { delete = nil } }),
        titleVisibility: .visible
      ) {
        Button("Delete template", role: .destructive) {
          if let delete {
            store.change(
              "routine_delete", ["id": delete["id"], "expected_revision": delete["revision"]])
          }
          delete = nil
        }
      } message: {
        Text("Completed workouts stay in your history.")
      }
  }
  @State private var editFolder: J?
  private func saveFolder() {
    var folders = store.training["library"]["folders"].array
    if let editFolder, let i = folders.firstIndex(where: { $0["id"] == editFolder["id"] }) {
      folders[i]["name"] = .string(folderName)
    } else {
      folders.append([
        "id": .string(UUID().uuidString), "name": .string(folderName), "routine_ids": [],
      ])
    }
    saveLayout(folders)
    editFolder = nil
    folderName = ""
  }
  private func removeFolder(_ folder: J) {
    var folders = store.training["library"]["folders"].array.filter { $0["id"] != folder["id"] }
    guard !folders.isEmpty else { return }
    folders[0]["routine_ids"] = .array(
      folders[0]["routine_ids"].array + folder["routine_ids"].array)
    saveLayout(folders)
  }
  private func move(_ id: String, to destination: String, before: String?) {
    guard id != before else { return }
    var folders = store.training["library"]["folders"].array
    for i in folders.indices {
      var ids = folders[i]["routine_ids"].array.filter { $0.string != id }
      if folders[i]["id"].string == destination {
        let pos = before.flatMap { b in ids.firstIndex { $0.string == b } } ?? ids.count
        ids.insert(.string(id), at: pos)
      }
      folders[i]["routine_ids"] = .array(ids)
    }
    saveLayout(folders)
  }
  private func saveLayout(_ folders: [J]) {
    store.change(
      "training_library",
      ["folders": .array(folders), "expected_revision": store.training["library"]["revision"]])
  }
}
struct NativeTemplateTile: View {
  @EnvironmentObject var store: NativeStore
  let routine: J
  let open: () -> Void
  let edit: () -> Void
  let delete: () -> Void
  let move: (String) -> Void
  private var names: [String] {
    routine["sets"].array.reduce(into: []) {
      if !$0.contains($1["exercise"].string) { $0.append($1["exercise"].string) }
    }
  }
  var body: some View {
    Button(action: open) {
      VStack(alignment: .leading, spacing: 9) {
        Text(routine["name"].string).font(.headline).lineLimit(2).padding(.trailing, 22)
        Text(names.joined(separator: ", ")).font(.subheadline).foregroundStyle(.secondary)
          .lineLimit(3)
        Spacer(minLength: 0)
      }.frame(maxWidth: .infinity, alignment: .leading).frame(height: 118).padding(14).background(
        RoundedRectangle(cornerRadius: 16).stroke(SundayPalette(night: store.night).line)
      ).contentShape(Rectangle())
    }.buttonStyle(SundayButtonStyle())
      .overlay(alignment: .topTrailing) {
        Menu {
          Button("Start workout", action: open)
          Button("Edit template", action: edit)
          Menu("Move to folder") {
            ForEach(store.training["library"]["folders"].array, id: \.["id"].string) { f in
              Button(f["name"].string) { move(f["id"].string) }
            }
          }
          Button("Delete template", role: .destructive, action: delete)
        } label: {
          Image(systemName: "ellipsis").frame(width: 36, height: 38)
        }.accessibilityLabel("Options for " + routine["name"].string)
      }
  }
}
struct NativeWorkoutPreview: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let routine: J
  var body: some View {
    VStack(spacing: 0) {
      SheetHeader(title: "Workout")
      Page(title: routine["name"].string) {
        ForEach(WorkoutDraft(routine).groups, id: \.self) { group in
          let rows = WorkoutDraft(routine).rows.filter { $0.group == group }
          VStack(alignment: .leading, spacing: 7) {
            Text(rows.first?.value["exercise"].string ?? "").font(.headline)
            Text("\(rows.count) sets").font(.subheadline).foregroundStyle(.secondary)
          }
        }
        Button("Start workout") {
          store.run {
            dismiss()
            try await Task.sleep(for: .milliseconds(250))
            try await store.startWorkout(routine["id"].string)
          }
        }.buttonStyle(.borderedProminent).disabled(store.workout != nil)
        if store.workout != nil {
          Text("Resume or discard your current workout first.").font(.caption)
        }
      }
    }
  }
}
struct NativeTemplateEditor: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  @State private var draft: WorkoutDraft
  @State private var baseline: J = .null
  @State private var ready = false
  @State private var movement = false
  @State private var range: String?
  @State private var restRow: UUID?
  init(routine: J) { _draft = State(initialValue: WorkoutDraft(routine)) }
  var body: some View {
    VStack(spacing: 0) {
      HStack {
        Button("Cancel") { dismiss() }
        Spacer()
        Text("Template").font(.headline)
        Spacer()
        Button("Save") { save() }.disabled(
          store.busy || draft.rows.isEmpty
            || draft.value["name"].string.trimmingCharacters(in: .whitespaces).isEmpty)
      }.padding(20)
      SundayList {
        TextField(
          "Template name",
          text: Binding(
            get: { draft.value["name"].string }, set: { draft.value["name"] = .string($0) })
        ).font(.title2.weight(.semibold)).listRowSeparator(.hidden)
        ForEach(draft.groups, id: \.self) { group in
          Section {
            ForEach(draft.rows.filter { $0.group == group }) { row in
              HStack {
                Text(
                  "\((draft.rows.filter{$0.group==group}.firstIndex(where:{$0.id==row.id}) ?? 0)+1)"
                ).frame(width: 25)
                Text(
                  "Last: " + displayNumber(row.value["weight"].double) + " "
                    + row.value["weight_unit"].string + " × "
                    + displayNumber(row.value["reps"].double)
                ).font(.subheadline).foregroundStyle(.secondary)
                Spacer()
                Button(restText(row.value["rest_seconds"].double ?? 120)) { restRow = row.id }.font(
                  .subheadline)
              }.swipeActions {
                Button("Delete", role: .destructive) { draft.rows.removeAll { $0.id == row.id } }
              }
            }
            Button("Add set") { draft.addSet(group: group) }
          } header: {
            HStack {
              Text(draft.rows.first { $0.group == group }?.value["exercise"].string ?? "")
              Spacer()
              Button("Rep range") { range = group }
            }
          }
        }
        Button("Add Exercise") { movement = true }
        Section {
          Text("Starting weights and reps come from your last completed run of this template.")
            .font(.caption).foregroundStyle(.secondary)
        }
        Section("Coaching notes") {
          TextField(
            "Notes",
            text: Binding(
              get: { draft.value["coaching_notes"].string },
              set: { draft.value["coaching_notes"] = .string($0) }), axis: .vertical)
        }
      }.listStyle(.plain).scrollContentBackground(.hidden)
    }.onAppear {
      if !ready {
        baseline = draft.payload
        ready = true
      }
    }
    .onChange(of: draft) { _, updated in
      guard ready else { return }
      let id = updated.value["id"].string
      if updated.payload == baseline
        || (updated.value["name"].string.isEmpty && updated.rows.isEmpty)
      {
        store.templateDrafts.removeValue(forKey: id)
      } else {
        store.templateDrafts[id] = updated
      }
      store.persist()
    }.sheet(isPresented: $movement) {
      NativeMovementPicker { m in draft.addMovement(m, metric: store.metric) }.sundaySheet()
    }
    .sheet(isPresented: Binding(get: { range != nil }, set: { if !$0 { range = nil } })) {
      if let range {
        NativeRepRange(config: draft.rows.first { $0.group == range }?.value["rep_range"] ?? .null)
        { config in
          for i in draft.rows.indices where draft.rows[i].group == range {
            draft.rows[i].value["rep_range"] = config
          }
        }.sundaySheet()
      }
    }
    .sheet(isPresented: Binding(get: { restRow != nil }, set: { if !$0 { restRow = nil } })) {
      if let restRow {
        NativeNumberPad(
          title: "Rest time",
          value: draft.rows.first { $0.id == restRow }?.value["rest_seconds"].double, timer: true
        ) { value in draft.set(restRow, "rest_seconds", .number(value ?? 0)) }.presentationDetents([
          .height(350)
        ]).presentationDragIndicator(.visible)
      }
    }
  }
  private func save() {
    store.run {
      _ = try await store.action(
        "routine_save", draft.payload.merging(["expected_revision": draft.value["revision"]]))
      store.templateDrafts.removeValue(forKey: draft.value["id"].string)
      store.persist()
      dismiss()
    }
  }
}
struct NativeMovementPicker: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let selected: (J) -> Void
  @State private var search = ""
  @State private var part = ""
  @State private var category = ""
  @State private var create = false
  var body: some View {
    NavigationStack {
      SundayList {
        HStack {
          Picker("Body part", selection: $part) {
            Text("Any body part").tag("")
            ForEach(
              [
                "arms", "back", "chest", "shoulders", "core", "legs", "glutes", "hips", "full_body",
              ], id: \.self
            ) { Text($0.replacingOccurrences(of: "_", with: " ").capitalized).tag($0) }
          }
          Picker("Category", selection: $category) {
            Text("Any category").tag("")
            ForEach(
              ["weight_reps", "reps", "duration", "distance_duration", "assisted_reps"], id: \.self
            ) { Text($0.replacingOccurrences(of: "_", with: " ").capitalized).tag($0) }
          }
        }.font(.subheadline).labelsHidden().pickerStyle(.menu)
        ForEach(filtered, id: \.["id"].string) { m in
          Button {
            selected(m)
            dismiss()
          } label: {
            VStack(alignment: .leading, spacing: 4) {
              Text(m["name"].string).foregroundStyle(.primary)
              Text(
                m["body_parts"].array.map {
                  $0.string.replacingOccurrences(of: "_", with: " ").capitalized
                }.joined(separator: ", ")
              )
              .font(.caption).foregroundStyle(.secondary)
            }.frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
          }
        }
      }.listStyle(.plain).searchable(text: $search, prompt: "Exercise or muscle").navigationTitle(
        "Add exercise"
      ).navigationBarTitleDisplayMode(.inline).toolbar {
        ToolbarItem(placement: .cancellationAction) {
          Button {
            dismiss()
          } label: {
            Image(systemName: "xmark")
          }.accessibilityLabel("Close")
        }
        ToolbarItem(placement: .primaryAction) { Button("New") { create = true } }
      }.task { await store.loadMovements() }.sheet(isPresented: $create) {
        NativeMovementForm { m in
          selected(m)
          dismiss()
        }.sundaySheet()
      }
    }
  }
  private var filtered: [J] {
    store.movements.filter { m in
      (part.isEmpty || m["body_parts"].array.contains(.string(part)))
        && (category.isEmpty || m["tracking_type"].string == category)
        && (search.isEmpty
          || ([m["name"].string] + m["aliases"].array.map(\.string)
            + m["primary_muscles"].array.map(\.string) + m["secondary_muscles"].array.map(\.string)
            + m["search_terms"].array.map(\.string)).joined(separator: " ")
            .localizedCaseInsensitiveContains(search))
    }
  }
}
struct NativeMovementForm: View {
  @EnvironmentObject var store: NativeStore
  let selected: (J) -> Void
  @State private var name = ""
  @State private var part = "chest"
  @State private var type = "weight_reps"
  var body: some View {
    VStack {
      SheetHeader(title: "New exercise")
      SundayForm {
        TextField("Exercise name", text: $name)
        Picker("Body part", selection: $part) {
          ForEach(
            ["arms", "back", "chest", "shoulders", "core", "legs", "glutes", "hips", "full_body"],
            id: \.self
          ) { Text($0.replacingOccurrences(of: "_", with: " ").capitalized).tag($0) }
        }
        Picker("Tracking", selection: $type) {
          ForEach(
            ["weight_reps", "reps", "duration", "distance_duration", "assisted_reps"], id: \.self
          ) { Text($0.replacingOccurrences(of: "_", with: " ").capitalized).tag($0) }
        }
        Button("Add exercise") {
          store.run {
            let m = try await store.action(
              "movement_save",
              [
                "name": .string(name), "body_parts": [.string(part)],
                "tracking_type": .string(type),
              ])
            selected(m)
          }
        }.disabled(name.isEmpty || store.busy)
      }
    }
  }
}
struct NativeNumberPad: View {
  let title: String
  let value: Double?
  var timer = false
  var decimal = false
  let commit: (Double?) -> Void
  @Environment(\.dismiss) var dismiss
  @State private var digits = ""
  @State private var edited = false
  var result: Double? {
    if !edited { return value }
    if digits.isEmpty { return nil }
    if timer {
      let n = Int(digits) ?? 0
      return Double(min(3600, (n / 100) * 60 + n % 100))
    }
    return Double(digits)
  }
  var body: some View {
    VStack(spacing: 10) {
      HStack {
        Text(title).font(.subheadline)
        Spacer()
        Button("Done") { dismiss() }
      }
      Text(timer ? restText(result ?? 0) : displayNumber(result)).font(.title2).monospacedDigit()
      LazyVGrid(columns: Array(repeating: GridItem(.flexible()), count: 3), spacing: 8) {
        ForEach(
          [
            "1", "2", "3", "4", "5", "6", "7", "8", "9", decimal && !timer ? "." : "", "0",
            "delete",
          ], id: \.self
        ) { key in
          Button {
            if !edited {
              digits = ""
              edited = true
            }
            if key == "delete" {
              if !digits.isEmpty { digits.removeLast() }
            } else if !key.isEmpty && digits.count < 7 && !(key == "." && digits.contains(".")) {
              digits += key
            }
          } label: {
            Group { if key == "delete" { Image(systemName: "delete.left") } else { Text(key) } }
              .font(.title2).frame(maxWidth: .infinity).frame(height: 43).contentShape(Rectangle())
          }.buttonStyle(SundayButtonStyle()).accessibilityLabel(
            key == "delete" ? "Delete digit" : key)
        }
      }
    }.padding(20).onDisappear { commit(result) }
  }
}
struct NativeRepRange: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let config: J
  let save: (J) -> Void
  @State private var low = "8"
  @State private var high = "12"
  @State private var step = "5"
  var body: some View {
    VStack {
      SheetHeader(title: "Rep range")
      SundayForm {
        TextField("Minimum reps", text: $low).keyboardType(.numberPad)
        TextField("Maximum reps", text: $high).keyboardType(.numberPad)
        TextField("Weight increment (\(store.unit))", text: $step).keyboardType(.decimalPad)
        Text(
          "Increase only after every set reaches the top of the range. You choose whether to apply each suggestion."
        ).font(.caption)
        Button("Save range") {
          guard let l = Int(low), let h = Int(high), l > 0, h >= l, h <= 100,
            let increment = Double(step), increment > 0
          else {
            store.error = "Enter a valid range and a positive weight increment."
            return
          }
          save([
            "min": .number(Double(l)), "max": .number(Double(h)), "increment": .number(increment),
            "unit": .string(store.unit),
          ])
          dismiss()
        }
        Button("Remove range", role: .destructive) {
          save(.null)
          dismiss()
        }
      }
    }.onAppear {
      if !config.isNull {
        low = config["min"].string
        high = config["max"].string
        step = displayNumber(
          config["increment"].double.map {
            WorkoutDraft.convert($0, from: config["unit"].string, to: store.unit)
          })
      }
    }
  }
}
