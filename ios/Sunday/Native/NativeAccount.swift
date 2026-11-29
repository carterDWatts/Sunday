import SwiftUI

struct NativeAccountView: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  @State private var record: RecordKind?
  @State private var signOut = false
  @State private var key = ""
  var body: some View {
    NavigationStack {
      SundayList {
        Section("Your data") {
          NavigationLink("Food log") { NativeFoodLog() }
          NavigationLink("Meals & groceries") { NativeMealsPantry() }
          NavigationLink("Body goals") { NativeGoalsView() }
        }
        Section("Preferences") {
          Picker(
            "Appearance",
            selection: Binding(
              get: { store.night ? "evil-winter" : "sunday" },
              set: { store.change("settings", ["theme": .string($0)]) })
          ) {
            Text("Sunday Morning").tag("sunday")
            Text("Sunday Night").tag("evil-winter")
          }
          Picker(
            "Units",
            selection: Binding(
              get: { store.metric ? "metric" : "imperial" },
              set: { store.change("settings", ["unit_system": .string($0)]) })
          ) {
            Text("Imperial").tag("imperial")
            Text("Metric").tag("metric")
          }
          Button("Daily targets") { record = .targets }
          Button("Workout goals") { record = .workoutGoals }
          Button("Profile & shopping") { record = .profile }
          Toggle(
            "Save agreed chat changes automatically",
            isOn: Binding(
              get: { store.settings["chat_auto_save"].bool },
              set: { store.change("settings", ["chat_auto_save": .bool($0)]) }))
        }
        Section("Access") {
          Text(store.state["account"]["username"].string).foregroundStyle(.secondary)
          Button("Create agent connection key") {
            store.run {
              key = try await store.api.request("/api/agent-key", body: [:])["key"].string
            }
          }
          if !key.isEmpty { Text(key).font(.caption.monospaced()).textSelection(.enabled) }
          Button("Sign out", role: .destructive) { signOut = true }
        }
        Section {
          LabeledContent(
            "Version",
            value:
              "\(Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0.2.0") (\(Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "5"))"
          )
        }
      }.navigationTitle("Account").toolbar {
        ToolbarItem(placement: .cancellationAction) {
          Button {
            dismiss()
          } label: {
            Image(systemName: "xmark")
          }.accessibilityLabel("Close")
        }
      }.sheet(item: $record) { kind in
        NativeRecordForm(kind: kind, record: store.settings).sundaySheet()
      }.confirmationDialog("Sign out?", isPresented: $signOut) {
        Button("Sign out", role: .destructive) {
          store.run {
            try await store.signOut()
            dismiss()
          }
        }
      }
    }
  }
}
enum RecordKind: String, Identifiable {
  case daily, scan, targets, profile, workoutGoals, food
  var id: String { rawValue }
  var title: String {
    switch self {
    case .daily: return "Daily totals"
    case .scan: return "Body scan"
    case .targets: return "Daily targets"
    case .profile: return "Profile & shopping"
    case .workoutGoals: return "Workout goals"
    case .food: return "Food entry"
    }
  }
}
struct RecordField: Identifiable {
  let key: String
  let title: String
  var numeric = false
  var id: String { key }
}
struct NativeRecordForm: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let kind: RecordKind
  let record: J
  @State private var values: [String: String] = [:]
  @State private var date = Date()
  private var fields: [RecordField] {
    switch kind {
    case .daily:
      return [
        .init(key: "calories", title: "Calories", numeric: true),
        .init(key: "protein_g", title: "Protein (g)", numeric: true),
        .init(key: "weight_lb", title: "Weight (\(store.unit))", numeric: true),
        .init(key: "sleep_hours", title: "Sleep (hours)", numeric: true),
      ]
    case .scan:
      return [
        .init(key: "total_mass_lb", title: "Weight (\(store.unit))", numeric: true),
        .init(key: "body_fat_fraction", title: "Body fat (%)", numeric: true),
        .init(key: "lean_mass_lb", title: "Lean mass (\(store.unit))", numeric: true),
        .init(key: "fat_mass_lb", title: "Fat mass (\(store.unit))", numeric: true),
        .init(key: "bone_mass_lb", title: "Bone mass (\(store.unit))", numeric: true),
        .init(key: "visceral_fat_lb", title: "Visceral fat (\(store.unit))", numeric: true),
        .init(key: "visceral_volume_cm3", title: "Visceral volume (cm³)", numeric: true), // gitleaks:allow -- UI schema key, not a credential
        .init(key: "bmd_g_cm2", title: "Bone density (g/cm²)", numeric: true),
        .init(key: "creatine_g_day", title: "Creatine (g/day)", numeric: true),
        .init(key: "time_text", title: "Time"),
        .init(key: "food_hydration", title: "Food & hydration"),
        .init(key: "recent_exercise", title: "Recent exercise"),
        .init(key: "creatine_changes", title: "Creatine changes"),
        .init(key: "report_reference", title: "Report reference"),
        .init(key: "location", title: "Location"), .init(key: "notes", title: "Notes"),
      ]
    case .targets:
      return [
        .init(key: "tdee", title: "TDEE (cal/day)", numeric: true),
        .init(key: "calorie_offset", title: "Calorie offset", numeric: true),
        .init(key: "protein_goal_g", title: "Protein target (g)", numeric: true),
        .init(key: "sleep_goal_hours", title: "Sleep target (hours)", numeric: true),
        .init(key: "calorie_reserve", title: "Calories reserved for extras", numeric: true),
      ]
    case .profile:
      return [
        .init(key: "display_name", title: "Name"), .init(key: "timezone", title: "Timezone"),
        .init(key: "office_area", title: "Office area"),
        .init(key: "home_area", title: "Home area"),
        .init(key: "retailer", title: "Preferred retailer"),
        .init(key: "shopping_day", title: "Shopping day"),
        .init(key: "dietary_restrictions", title: "Dietary restrictions"),
        .init(key: "delivery_notes", title: "Delivery notes"),
      ]
    case .workoutGoals:
      return [
        .init(key: "workout_sessions_goal", title: "Sessions per week", numeric: true),
        .init(key: "workout_goal_notes", title: "Notes"),
      ]
    case .food:
      return [
        .init(key: "description", title: "Food"), .init(key: "quantity_text", title: "Amount"),
        .init(key: "calories", title: "Calories", numeric: true),
        .init(key: "protein_g", title: "Protein (g)", numeric: true),
        .init(key: "notes", title: "Notes"),
      ]
    }
  }
  var body: some View {
    VStack {
      SheetHeader(title: kind.title)
      SundayForm {
        if [.daily, .scan].contains(kind) {
          DatePicker("Date", selection: $date, displayedComponents: .date)
        }
        if kind == .daily {
          Text("These replace the day’s totals; they are not extra meals.").font(.caption)
        }
        ForEach(fields) { field in
          VStack(alignment: .leading, spacing: 5) {
            Text(field.title).font(.caption).foregroundStyle(.secondary)
            TextField(
              field.title,
              text: Binding(get: { values[field.key] ?? "" }, set: { values[field.key] = $0 }),
              axis: .vertical
            ).keyboardType(field.numeric ? .numbersAndPunctuation : .default).accessibilityLabel(
              field.title)
          }
        }
        if kind == .targets, let tdee = Double(values["tdee"] ?? ""),
          let offset = Double(values["calorie_offset"] ?? "")
        {
          Text("Daily target: \(displayNumber(tdee+offset)) cal")
        }
        Button("Save") { save() }.disabled(store.busy)
      }
    }.onAppear {
      date = dateFromDay(record["day"].string.nonempty ?? store.today)
      for f in fields {
        if let number = record[f.key].double {
          values[f.key] = inputNumber(
            number
              * (f.key == "body_fat_fraction"
                ? 100 : store.metric && f.key.hasSuffix("_lb") ? 1 / 2.2046226218488 : 1))
        } else {
          values[f.key] = record[f.key].string
        }
      }
    }
  }
  private func save() {
    var args: J = [:]
    for field in fields {
      let text = values[field.key] ?? ""
      if field.numeric {
        if let number = Double(text) {
          args[field.key] = .number(
            number
              * (field.key == "body_fat_fraction"
                ? 0.01 : store.metric && field.key.hasSuffix("_lb") ? 2.2046226218488 : 1))
        } else if text.isEmpty {
          args[field.key] = .null
        } else {
          store.error = "Enter a number for \(field.title)."
          return
        }
      } else {
        if field.key != "shopping_day" || !text.isEmpty { args[field.key] = .string(text) }
      }
    }
    let action: String
    switch kind {
    case .daily:
      action = "daily_update"
      args["date"] = .string(dayString(date))
    case .scan:
      action = "scan_save"
      args["id"] = record["id"].isNull ? .string(UUID().uuidString) : record["id"]
      args["expected_scan"] = record.object.isEmpty ? .null : record
      args["day"] = .string(dayString(date))
    case .targets, .profile:
      action = "settings"
      if kind == .targets && record["tdee"].isNull && record["calorie_offset"].isNull
        && args["tdee"].isNull && args["calorie_offset"].isNull
      {
        var fields = args.object
        fields.removeValue(forKey: "tdee")
        fields.removeValue(forKey: "calorie_offset")
        args = .object(fields)
      }
    case .workoutGoals: action = "workout_preferences"
    case .food:
      action = "nutrition_edit"
      args["id"] = record["id"]
      args["expected_entry"] = record
    }
    let payload = args
    store.run {
      _ = try await store.action(action, payload)
      dismiss()
    }
  }
}
struct NativeFoodLog: View {
  @EnvironmentObject var store: NativeStore
  @State private var edit: J?
  var body: some View {
    SundayList {
      ForEach(days, id: \.self) { day in
        Section(dateTitle(day)) {
          ForEach(
            store.state["nutrition"].array.filter { $0["day"].string == day }, id: \.["id"].string
          ) { r in
            Button {
              edit = r
            } label: {
              VStack(alignment: .leading, spacing: 5) {
                Text(r["description"].string).foregroundStyle(.primary)
                Text(
                  displayNumber(r["calories"].double) + " cal · "
                    + displayNumber(r["protein_g"].double) + " g protein"
                ).font(.caption).foregroundStyle(.secondary)
              }
            }
          }
        }
      }
    }.listStyle(.plain).navigationTitle("Food log").sheet(
      isPresented: Binding(get: { edit != nil }, set: { if !$0 { edit = nil } })
    ) { if let edit { NativeRecordForm(kind: .food, record: edit).sundaySheet() } }
  }
  private var days: [String] {
    Array(Set(store.state["nutrition"].array.map { $0["day"].string })).sorted(by: >)
  }
}
struct NativeMealsPantry: View {
  @EnvironmentObject var store: NativeStore
  @State private var tab = 0
  @State private var search = ""
  @State private var recipe: J?
  @State private var new = false
  var body: some View {
    SundayList {
      Picker("Collection", selection: $tab) {
        Text("Meals").tag(0)
        Text("Groceries").tag(1)
        Text("Variations").tag(2)
      }.pickerStyle(.segmented)
      if tab == 0 {
        Button("Add recipe") { new = true }
        ForEach(
          store.state["recipes"].array.filter {
            search.isEmpty || $0["name"].string.localizedCaseInsensitiveContains(search)
          }, id: \.["recipe_id"].string
        ) { r in
          Button {
            recipe = r
          } label: {
            VStack(alignment: .leading, spacing: 5) {
              Text(r["name"].string)
              Text(
                displayNumber(r["calories"].double) + " cal · " + displayNumber(r["protein"].double)
                  + " g protein"
              ).font(.caption).foregroundStyle(.secondary)
            }
          }
        }
      }
      if tab == 1 {
        ForEach(
          store.state["inventory"].array.filter {
            (($0["quantity"].double ?? 0) > 0 || $0["pantry_available"].bool)
              && (search.isEmpty || $0["name"].string.localizedCaseInsensitiveContains(search))
          }, id: \.["item_id"].string
        ) { r in
          HStack {
            VStack(alignment: .leading) {
              Text(r["name"].string)
              Text(r["location"].string).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            Text(displayNumber(r["quantity"].double) + " " + r["unit"].string).font(.subheadline)
              .foregroundStyle(.secondary)
          }
        }
      }
      if tab == 2 {
        ForEach(store.state["meal_variations"].array, id: \.["id"].string) { r in
          Button {
            recipe = r["recipe"].merging(["_variation_id": r["id"]])
          } label: {
            Text(r["recipe"]["name"].string)
          }
        }
      }
    }.listStyle(.plain).searchable(text: $search).navigationTitle("Meals & groceries").sheet(
      isPresented: Binding(get: { recipe != nil }, set: { if !$0 { recipe = nil } })
    ) { if let recipe { NativeRecipeView(recipe: recipe).sundaySheet() } }.sheet(isPresented: $new)
    { NativeRecipeEditor(recipe: [:]).sundaySheet() }
  }
}
struct NativeRecipeView: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let recipe: J
  @State private var portions = "1"
  @State private var cooked = "1"
  @State private var date = Date()
  @State private var slot = "dinner"
  @State private var edit = false
  var body: some View {
    VStack {
      SheetHeader(title: "Recipe")
      Page(title: recipe["name"].string) {
        Text(
          displayNumber(recipe["calories"].double) + " cal · "
            + displayNumber(recipe["protein"].double) + " g protein"
        ).foregroundStyle(.secondary)
        DisclosureGroup("Ingredients") {
          ForEach(Array(recipe["ingredients"].array.enumerated()), id: \.offset) { _, r in
            Text(
              r["name"].string + " · " + displayNumber(r["quantity"].double) + " "
                + r["unit"].string
            ).frame(maxWidth: .infinity, alignment: .leading).padding(.vertical, 3)
          }
        }
        Text(recipe["instructions"].string).lineSpacing(5)
        if !recipe["nutrition_note"].string.isEmpty {
          DisclosureGroup("Nutrition details") {
            Text(recipe["nutrition_note"].string).font(.caption)
          }
        }
        DisclosureGroup("Log or plan this meal") {
          VStack(spacing: 12) {
            DatePicker("Date", selection: $date, displayedComponents: .date)
            TextField("Servings eaten / planned", text: $portions).keyboardType(.decimalPad)
            TextField("Servings cooked", text: $cooked).keyboardType(.decimalPad)
            Button("Log meal") { log() }
            Picker("Meal", selection: $slot) {
              ForEach(["breakfast", "lunch", "dinner", "snack", "backup"], id: \.self) {
                Text($0.capitalized).tag($0)
              }
            }
            Button("Plan meal") { plan() }
          }.padding(.top, 12)
        }
        if !isVariation { Button("Edit recipe") { edit = true } }
      }
    }.onAppear {
      date = dateFromDay(recipe["_plan"]["date"].string.nonempty ?? store.today)
      if !recipe["_plan"].isNull {
        slot = recipe["_plan"]["slot"].string
        portions = recipe["_plan"]["servings"].string
        cooked = portions
      }
    }.sheet(isPresented: $edit) { NativeRecipeEditor(recipe: recipe).sundaySheet() }
  }
  private var cleanRecipe: J { .object(recipe.object.filter { !$0.key.hasPrefix("_") }) }
  private var isVariation: Bool {
    !recipe["_variation_id"].isNull || !recipe["_plan"]["recipe_override"].isNull
  }
  private func log() {
    let day = dayString(date)
    var args: J = [
      "event_id": .string(UUID().uuidString), "recipe_id": recipe["recipe_id"],
      "date": .string(day), "eaten": .numeric(portions), "prepared": .numeric(cooked),
    ]
    let existing = recipe["_plan"]
    if existing["status"].string == "planned" && existing["date"].string == day {
      args["plan_slot"] = existing["slot"]
      args["expected_plan"] = existing
      let payload = args
      store.run {
        _ = try await store.action("meal", payload)
        dismiss()
      }
    } else if isVariation {
      // Plan and consume the variation in one transaction, preserving its recipe snapshot.
      let old = store.state["plans"].array.flatMap { $0["meals"].array }.first {
        $0["date"].string == day && $0["slot"].string == slot
      }
      if let old, old["status"].string == "planned" {
        store.error =
          "That meal slot is already planned. Choose another slot or log the planned meal from Today."
        return
      }
      args["plan_slot"] = .string(slot)
      let plan: J = [
        "date": .string(day), "slot": .string(slot), "recipe_id": recipe["recipe_id"],
        "recipe_override": cleanRecipe, "servings": .numeric(portions), "status": "planned",
        "expected_slot": old ?? .null,
      ]
      let changes: J = [
        "changes": [["action": "plan_slot", "args": plan], ["action": "meal", "args": args]]
      ]
      store.run {
        _ = try await store.action("batch_update", changes)
        dismiss()
      }
    } else {
      let payload = args
      store.run {
        _ = try await store.action("meal", payload)
        dismiss()
      }
    }
  }
  private func plan() {
    let day = dayString(date)
    let old = store.state["plans"].array.flatMap { $0["meals"].array }.first {
      $0["date"].string == day && $0["slot"].string == slot
    }
    store.run {
      _ = try await store.action(
        "plan_slot",
        [
          "date": .string(day), "slot": .string(slot), "recipe_id": recipe["recipe_id"],
          "recipe_override": isVariation ? cleanRecipe : .null, "servings": .numeric(portions),
          "status": "planned", "expected_slot": old ?? .null,
        ])
      dismiss()
    }
  }
}
struct NativeRecipeEditor: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let recipe: J
  @State private var name = ""
  @State private var calories = ""
  @State private var protein = ""
  @State private var servings = "1"
  @State private var instructions = ""
  @State private var ingredients: [WorkoutRow] = []
  @State private var ingredientNutrition = false
  var body: some View {
    VStack {
      SheetHeader(title: recipe.object.isEmpty ? "New recipe" : "Edit recipe")
      SundayForm {
        TextField("Name", text: $name)
        Toggle("Calculate nutrition from ingredients", isOn: $ingredientNutrition)
        if !ingredientNutrition {
          TextField("Calories per serving", text: $calories).keyboardType(.decimalPad)
          TextField("Protein per serving (g)", text: $protein).keyboardType(.decimalPad)
        }
        TextField("Recipe servings", text: $servings).keyboardType(.decimalPad)
        Section("Ingredients") {
          ForEach($ingredients) { $row in
            VStack(alignment: .leading) {
              HStack {
                TextField("Ingredient", text: binding($row, "name"))
                TextField("Amount", text: binding($row, "quantity", numeric: true)).keyboardType(
                  .decimalPad
                ).frame(width: 65)
                TextField("Unit", text: binding($row, "unit")).frame(width: 60)
              }
              if ingredientNutrition { NativeIngredientNutrition(ingredient: $row.value) }
            }
          }.onDelete { ingredients.remove(atOffsets: $0) }
          Button("Add ingredient") {
            ingredients.append(
              WorkoutRow(value: ["name": "", "quantity": 1, "unit": "g", "state": ""]))
          }
        }
        Section("Instructions") {
          TextField("Steps", text: $instructions, axis: .vertical).lineLimit(5...15)
        }
        Button("Save recipe") { save() }.disabled(store.busy || name.isEmpty || ingredients.isEmpty)
      }
    }.onAppear {
      name = recipe["name"].string
      calories = recipe["calories"].string
      protein = recipe["protein"].string
      servings = recipe["yield"].string.nonempty ?? "1"
      instructions = recipe["instructions"].string
      ingredients = recipe["ingredients"].array.map { WorkoutRow(value: $0) }
      ingredientNutrition =
        recipe["nutrition_basis"].string == "ingredients_v1"
        || ingredients.contains { !$0.value["nutrition"].isNull }
    }
  }
  private func binding(_ row: Binding<WorkoutRow>, _ key: String, numeric: Bool = false) -> Binding<
    String
  > {
    Binding(
      get: { row.wrappedValue.value[key].string },
      set: { row.wrappedValue.value[key] = numeric ? .numeric($0) : .string($0) })
  }
  private func save() {
    let id =
      recipe["recipe_id"].string.nonempty
      ?? String((store.state["recipes"].array.map { $0["recipe_id"].int }.max() ?? 0) + 1)
    store.run {
      _ = try await store.action(
        "recipe_save",
        [
          "recipe_id": .string(id),
          "expected_revision": recipe["revision"].isNull ? 0 : recipe["revision"],
          "name": .string(name), "calories": .numeric(calories), "protein": .numeric(protein),
          "yield": .numeric(servings),
          "ingredients": .array(
            ingredients.map { row in
              ingredientNutrition
                ? row.value : .object(row.value.object.filter { $0.key != "nutrition" })
            }), "instructions": .string(instructions),
        ])
      dismiss()
    }
  }
}
struct NativeGoalsView: View {
  @EnvironmentObject var store: NativeStore
  @State private var edit: J?
  var body: some View {
    SundayList {
      Button("Add goal") { edit = [:] }
      ForEach(store.state["goals"].array, id: \.["id"].string) { g in
        Button {
          edit = g
        } label: {
          VStack(alignment: .leading, spacing: 7) {
            Text(g["title"].string).font(.headline)
            Text(
              displayNumber(
                g["current"]["value"].double.map {
                  $0 * (store.metric && g["unit"].string == "lb" ? 1 / 2.2046226218488 : 1)
                }) + " / "
                + displayNumber(
                  g["target"].double.map {
                    $0 * (store.metric && g["unit"].string == "lb" ? 1 / 2.2046226218488 : 1)
                  }) + " " + (g["unit"].string == "lb" ? store.unit : g["unit"].string)
            ).font(.subheadline)
            if let progress = g["progress_percent"].double {
              ProgressView(value: progress, total: 100)
            }
            Text(g["status"].string.capitalized).font(.caption).foregroundStyle(.secondary)
          }
        }
      }
    }.listStyle(.plain).navigationTitle("Body goals").sheet(
      isPresented: Binding(get: { edit != nil }, set: { if !$0 { edit = nil } })
    ) { if let edit { NativeGoalEditor(goal: edit).sundaySheet() } }
  }
}
struct NativeGoalEditor: View {
  @EnvironmentObject var store: NativeStore
  @Environment(\.dismiss) var dismiss
  let goal: J
  @State private var title = ""
  @State private var metric = "weight_lb"
  @State private var target = ""
  @State private var exercise = ""
  @State private var reps = "8"
  @State private var plan = ""
  @State private var status = "active"
  @State private var deadline = Date()
  @State private var hasDeadline = false
  var body: some View {
    VStack {
      SheetHeader(title: "Body goal")
      SundayForm {
        TextField("Name", text: $title)
        Picker("Measure", selection: $metric) {
          ForEach(
            [
              ("weight_lb", "Weight"), ("body_fat_pct", "Body fat"), ("lean_mass_lb", "Lean mass"),
              ("fat_mass_lb", "Fat mass"), ("strength_weight", "Working weight"),
              ("strength_e1rm", "Estimated 1RM"),
            ], id: \.0
          ) { key, label in Text(label).tag(key) }
        }
        TextField(metric == "body_fat_pct" ? "Target (%)" : "Target (\(store.unit))", text: $target)
          .keyboardType(.decimalPad)
        if metric.hasPrefix("strength") {
          TextField("Exercise", text: $exercise)
          if metric == "strength_weight" {
            TextField("Target reps", text: $reps).keyboardType(.numberPad)
          }
        }
        Toggle("Target date", isOn: $hasDeadline)
        if hasDeadline { DatePicker("Date", selection: $deadline, displayedComponents: .date) }
        TextField("Plan", text: $plan, axis: .vertical)
        Picker("Status", selection: $status) {
          ForEach(["active", "paused", "achieved", "archived"], id: \.self) {
            Text($0.capitalized).tag($0)
          }
        }
        Button("Save goal") { save() }.disabled(store.busy)
      }
    }.onAppear {
      title = goal["title"].string
      metric = goal["metric"].string.nonempty ?? "weight_lb"
      target =
        goal["target"].double.map {
          displayNumber($0 * (store.metric && metric != "body_fat_pct" ? 1 / 2.2046226218488 : 1))
        } ?? ""
      exercise = goal["exercise"].string
      reps = goal["target_reps"].string.nonempty ?? "8"
      plan = goal["plan"].string
      status = goal["status"].string.nonempty ?? "active"
      hasDeadline = !goal["target_date"].string.isEmpty
      if hasDeadline { deadline = dateFromDay(goal["target_date"].string) }
    }
  }
  private func save() {
    guard let value = Double(target), value > 0 else {
      store.error = "Enter a positive target."
      return
    }
    store.run {
      _ = try await store.action(
        "goal_save",
        [
          "id": goal["id"].isNull ? .string(UUID().uuidString) : goal["id"],
          "expected_revision": goal["revision"].isNull ? 0 : goal["revision"],
          "title": .string(title), "metric": .string(metric),
          "target": .number(
            value * (store.metric && metric != "body_fat_pct" ? 2.2046226218488 : 1)),
          "exercise": .string(exercise), "target_reps": .numeric(reps),
          "target_date": hasDeadline ? .string(dayString(deadline)) : .null, "plan": .string(plan),
          "status": .string(status),
        ])
      dismiss()
    }
  }
}

struct NativeIngredientNutrition: View {
  @Binding var ingredient: J
  private func field(_ key: String, numeric: Bool = false) -> Binding<String> {
    Binding(
      get: { ingredient["nutrition"][key].string },
      set: { text in
        var nutrition = ingredient["nutrition"]
        nutrition[key] = numeric ? .numeric(text) : .string(text)
        nutrition["basis_unit"] = ingredient["unit"]
        if nutrition["estimated"].isNull { nutrition["estimated"] = true }
        ingredient["nutrition"] = nutrition
      })
  }
  var body: some View {
    DisclosureGroup("Ingredient nutrition") {
      TextField("Calories", text: field("calories", numeric: true)).keyboardType(.decimalPad)
      TextField("Protein (g)", text: field("protein_g", numeric: true)).keyboardType(.decimalPad)
      TextField(
        "Per amount (\(ingredient["unit"].string))", text: field("basis_quantity", numeric: true)
      ).keyboardType(.decimalPad)
      TextField("Label or estimate source", text: field("source"))
      Toggle(
        "Estimated",
        isOn: Binding(
          get: {
            ingredient["nutrition"]["estimated"].isNull || ingredient["nutrition"]["estimated"].bool
          },
          set: { flag in
            var n = ingredient["nutrition"]
            n["estimated"] = .bool(flag)
            ingredient["nutrition"] = n
          }))
      if ingredient["quantity"].isNull {
        TextField("Assumed amount", text: field("assumed_quantity", numeric: true)).keyboardType(
          .decimalPad)
        TextField("Portion assumption", text: field("assumption"))
      }
    }.font(.subheadline)
  }
}
