import SwiftUI

/// Human-readable receipts share the same renderer for a single change and a grouped change.
struct NativeChangeReview: View {
  @EnvironmentObject var store: NativeStore
  let proposal: J
  private var changes: [J] {
    proposal["action"].string == "batch_update" ? proposal["args"]["changes"].array : [proposal]
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 16) {
      ForEach(Array(changes.enumerated()), id: \.offset) { _, change in
        let args = change["args"]
        VStack(alignment: .leading, spacing: 7) {
          Text(title(change)).font(.headline)
          ForEach(Array(lines(change).enumerated()), id: \.offset) { _, text in
            Text(text).font(.subheadline)
          }
          ForEach(Array(args["sets"].array.enumerated()), id: \.offset) { index, row in
            Text("\(index + 1). " + row["exercise"].string + " · " + setText(row)).font(.caption)
          }
          ForEach(Array(args["ingredients"].array.enumerated()), id: \.offset) { _, row in
            Text(
              row["name"].string + " · " + displayNumber(row["quantity"].double) + " "
                + row["unit"].string
            ).font(.caption)
          }
          ForEach(Array(args["steps"].array.enumerated()), id: \.offset) { index, step in
            Text("\(index + 1). " + routineName(step["routine_id"].string)).font(.subheadline)
          }
          ForEach(Array(args["meals"].array.enumerated()), id: \.offset) { _, meal in
            Text(
              dateTitle(meal["date"].string) + " · " + meal["slot"].string.capitalized + " · "
                + recipeName(meal["recipe_id"].string)
            ).font(.subheadline)
          }
          if !args["instructions"].string.isEmpty {
            Text(args["instructions"].string).font(.subheadline)
          }
        }.frame(maxWidth: .infinity, alignment: .leading)
      }
    }
  }
  private func title(_ change: J) -> String {
    let a = change["args"]
    return a["name"].string.nonempty ?? a["title"].string.nonempty ?? a["description"].string
      .nonempty ?? a["activity"].string.nonempty ?? [
        "goal_save": "Body goal", "health_log": "Daily totals", "profile_update": "Profile",
        "scan_save": "Body scan", "nutrition_edit": "Food entry", "plan_slot": "Planned meal",
        "program_activate": "Program schedule", "program_rest": "Rest day",
        "grocery_plan": "Meal plan", "nutrition_preferences": "Nutrition targets",
        "workout_preferences": "Workout goals", "meal": "Meal", "count": "Stock count",
        "stock_change": "Stock update", "pantry_confirm": "Pantry",
        "run_receive": "Groceries received", "report_order": "Order",
        "routine_delete": "Delete template", "program_delete": "Delete program",
        "training_library": "Workout folders",
      ][change["action"].string] ?? "Proposed change"
  }
  private func recipeName(_ id: String) -> String {
    store.state["recipes"].array.first { $0["recipe_id"].string == id }?["name"].string ?? "Recipe"
  }
  private func routineName(_ id: String) -> String {
    if id.isEmpty { return "Rest day" }
    return changes.first {
      $0["action"].string == "routine_save" && $0["args"]["id"].string == id
    }?["args"]["name"].string ?? store.training["routines"].array.first { $0["id"].string == id }?[
      "name"
    ].string ?? "Workout"
  }
  private func setText(_ row: J) -> String {
    if let seconds = row["duration_seconds"].double { return restText(seconds) }
    let reps = displayNumber(row["reps"].double) + " reps"
    guard let weight = row["weight"].double else { return reps }
    return displayNumber(
      WorkoutDraft.convert(weight, from: row["weight_unit"].string.nonempty ?? "lb", to: store.unit)
    ) + " " + store.unit + " × " + reps
  }
  private func lines(_ change: J) -> [String] {
    let a = change["args"]
    var lines: [String] = []
    if !a["date"].string.isEmpty { lines.append(dateTitle(a["date"].string)) }
    if !a["day"].string.isEmpty { lines.append(dateTitle(a["day"].string)) }
    if !a["recipe_id"].isNull { lines.append(recipeName(a["recipe_id"].string)) }
    if let v = a["calories"].double { lines.append(displayNumber(v) + " cal") }
    if let v = a["protein_g"].double ?? a["protein"].double {
      lines.append(displayNumber(v) + " g protein")
    }
    let labels = [
      "tdee": "TDEE", "calorie_offset": "Calorie offset", "calorie_goal": "Daily calories",
      "protein_goal_g": "Protein target (g)", "sleep_goal_hours": "Sleep target (hours)",
      "calorie_reserve": "Calories for extras", "workout_sessions_goal": "Sessions per week",
      "servings": "Servings", "eaten": "Servings eaten", "prepared": "Servings cooked",
      "quantity": "Quantity", "sleep_hours": "Sleep (hours)",
      "duration_minutes": "Duration (minutes)",
    ]
    for key in labels.keys.sorted() where !a[key].isNull {
      lines.append(labels[key]! + ": " + a[key].string)
    }
    for (key, label) in [
      ("weight_lb", "Weight"), ("total_mass_lb", "Weight"), ("lean_mass_lb", "Lean mass"),
      ("fat_mass_lb", "Fat mass"),
    ] {
      if let v = a[key].double {
        lines.append(
          label + ": " + displayNumber(store.metric ? v / 2.2046226218488 : v) + " " + store.unit)
      }
    }
    if let v = a["body_fat_fraction"].double {
      lines.append("Body fat: " + displayNumber(v * 100) + "%")
    }
    if let v = a["target"].double {
      lines.append(
        "Target: "
          + displayNumber(
            store.metric && a["metric"].string != "body_fat_pct" ? v / 2.2046226218488 : v) + " "
          + (a["metric"].string == "body_fat_pct" ? "%" : store.unit))
    }
    if let days = a["reset_days"].double {
      lines.append("Complete the sequence every \(Int(days)) days.")
    }
    if !a["start_date"].string.isEmpty {
      lines.append("Starts " + dateTitle(a["start_date"].string))
    }
    if !a["reset_anchor_date"].string.isEmpty {
      lines.append("Reset period begins " + dateTitle(a["reset_anchor_date"].string))
    }
    if !a["completed_indices"].array.isEmpty {
      lines.append("\(a["completed_indices"].array.count) workouts already completed this period")
    }
    for key in [
      "slot", "quantity_text", "coaching_notes", "workout_goal_notes", "notes", "plan",
      "nutrition_note", "display_name", "dietary_restrictions", "delivery_notes", "retailer",
      "home_area", "office_area", "timezone", "status",
    ] where !a[key].string.isEmpty { lines.append(a[key].string) }
    return lines
  }
}
