import Charts
import SwiftUI

struct NativeTodayView: View {
  @EnvironmentObject var store: NativeStore
  @State private var recipe: J?
  @State private var routine: J?
  @State private var daily = false
  private var meals: [J] {
    store.state["plans"].array.flatMap { $0["meals"].array }.filter {
      $0["date"].string == store.today && $0["status"].string == "planned"
    }
  }
  private func recipeFor(_ meal: J) -> J {
    meal["recipe_override"].isNull
      ? store.state["recipes"].array.first { $0["recipe_id"] == meal["recipe_id"] } ?? [:]
      : meal["recipe_override"]
  }
  var body: some View {
    SundayList {
      VStack(alignment: .leading, spacing: 8) {
        Text("Today").font(.largeTitle.weight(.semibold))
        Text(dateTitle(store.today)).foregroundStyle(.secondary)
      }.listRowSeparator(.hidden)
      Button {
        daily = true
      } label: {
        DailySummary(meals: meals)
      }.buttonStyle(SundayButtonStyle()).listRowSeparator(.hidden).padding(.vertical, 12)
        .accessibilityLabel(
          "Edit daily totals")
      ForEach(meals, id: \.["slot"].string) { meal in
        let r = recipeFor(meal)
        Button {
          recipe = r.merging(["_plan": meal])
        } label: {
          HStack(spacing: 12) {
            Image(systemName: "fork.knife").foregroundStyle(
              SundayPalette(night: store.night).accent
            ).frame(width: 26)
            VStack(alignment: .leading, spacing: 5) {
              Text(r["name"].string).font(.headline)
              Text(
                displayNumber((r["calories"].double ?? 0) * (meal["servings"].double ?? 1))
                  + " cal · "
                  + displayNumber((r["protein"].double ?? 0) * (meal["servings"].double ?? 1))
                  + " g protein"
              ).font(.subheadline).foregroundStyle(.secondary)
            }
            Spacer()
          }.padding(.vertical, 10)
        }.buttonStyle(SundayButtonStyle())
          .swipeActions(edge: .leading, allowsFullSwipe: true) {
            Button {
              consume(meal, eaten: true)
            } label: {
              Label("Eaten", systemImage: "checkmark")
            }.tint(.green)
          }
          .swipeActions(edge: .trailing, allowsFullSwipe: true) {
            Button(role: .destructive) {
              consume(meal, eaten: false)
            } label: {
              Label("Remove", systemImage: "minus.circle")
            }
          }
          .accessibilityAction(named: "Mark eaten") { consume(meal, eaten: true) }
          .accessibilityAction(named: "Remove from today") { consume(meal, eaten: false) }
      }
      ForEach(
        store.state["inventory"].array.filter {
          $0["state"].string == "prepared" && ($0["quantity"].double ?? 0) > 0
        }, id: \.["item_id"].string
      ) { item in
        HStack {
          VStack(alignment: .leading) {
            Text(item["name"].string)
            Text(displayNumber(item["quantity"].double) + " servings ready").font(.caption)
              .foregroundStyle(.secondary)
          }
          Spacer()
          Button("Eat") {
            store.change(
              "meal",
              [
                "event_id": .string(UUID().uuidString), "mode": "leftover",
                "batch_id": item["item_id"], "date": .string(store.today), "eaten": 1,
              ])
          }
        }
      }
      if !store.training["scheduled_workout"].isNull { scheduled }
      VStack(alignment: .leading, spacing: 16) {
        Text("Progress").font(.title2.weight(.semibold))
        NativeProgressCharts()
      }.listRowSeparator(.hidden).padding(.top, 16)
    }.listStyle(.plain).scrollContentBackground(.hidden).refreshable { await store.refresh() }
      .sheet(isPresented: Binding(get: { recipe != nil }, set: { if !$0 { recipe = nil } })) {
        if let recipe { NativeRecipeView(recipe: recipe).sundaySheet() }
      }
      .sheet(isPresented: Binding(get: { routine != nil }, set: { if !$0 { routine = nil } })) {
        if let routine { NativeWorkoutPreview(routine: routine).sundaySheet() }
      }
      .sheet(isPresented: $daily) {
        NativeRecordForm(
          kind: .daily,
          record: store.state["daily"].array.first { $0["day"].string == store.today } ?? [:]
        ).sundaySheet()
      }
  }
  private var scheduled: some View {
    let planned = store.training["scheduled_workout"]
    return HStack(spacing: 12) {
      Button {
        routine = store.training["routines"].array.first { $0["id"] == planned["routine_id"] }
      } label: {
        HStack(spacing: 12) {
          Image(systemName: planned["status"].string == "rest" ? "pause" : "dumbbell").frame(
            width: 26
          ).foregroundStyle(SundayPalette(night: store.night).accent)
          VStack(alignment: .leading, spacing: 5) {
            Text(planned["name"].string).font(.headline)
            Text(planned["program_name"].string).font(.caption).foregroundStyle(.secondary)
            if let days = planned["days_remaining"].double {
              Text(
                "\(planned["period_completed"].int) of \(planned["length"].int) workouts · \(Int(days)) days left"
              ).font(.caption).foregroundStyle(.secondary)
            }
            if !planned["next_name"].string.isEmpty {
              Text("Next: " + planned["next_name"].string).font(.caption).foregroundStyle(
                .secondary)
            }
          }
          Spacer()
        }
      }.buttonStyle(SundayButtonStyle()).disabled(
        planned["status"].string == "rest" || planned["routine_id"].isNull)
      Menu {
        if planned["mode"].string == "flexible" {
          Button(planned["status"].string == "rest" ? "Train today" : "Rest today") {
            store.change(
              "program_rest",
              [
                "rest": .bool(planned["status"].string != "rest"),
                "expected_revision": store.training["program_state"]["revision"],
              ])
          }
        }
      } label: {
        Image(systemName: "ellipsis").frame(width: 34, height: 40)
      }.accessibilityLabel("Workout schedule options")
    }.padding(.vertical, 14)
  }
  private func consume(_ meal: J, eaten: Bool) {
    guard !store.busy, store.pending == nil else { return }
    let prior = store.state
    let r = recipeFor(meal)
    var plans = store.state["plans"].array
    for i in plans.indices {
      var rows = plans[i]["meals"].array
      for j in rows.indices where rows[j] == meal {
        rows[j]["status"] = .string(eaten ? "cooked" : "skipped")
      }
      plans[i]["meals"] = .array(rows)
    }
    store.state["plans"] = .array(plans)
    if eaten {
      var daily = store.state["daily"].array
      let index = daily.firstIndex { $0["day"].string == store.today } ?? daily.count
      if index == daily.count { daily.append(["day": .string(store.today)]) }
      for (field, source) in [("calories", "calories"), ("protein_g", "protein")] {
        daily[index][field] = .number(
          (daily[index][field].double ?? 0) + (r[source].double ?? 0)
            * (meal["servings"].double ?? 1))
      }
      store.state["daily"] = .array(daily)
    }
    let args: J =
      eaten
      ? [
        "event_id": .string(UUID().uuidString), "date": meal["date"], "plan_slot": meal["slot"],
        "recipe_id": meal["recipe_id"], "expected_plan": meal, "prepared": meal["servings"],
        "eaten": meal["servings"],
      ] : ["date": meal["date"], "slot": meal["slot"], "status": "skipped", "expected_slot": meal]
    store.run {
      do { _ = try await store.action(eaten ? "meal" : "plan_slot", args) } catch {
        store.state = prior
        throw error
      }
    }
  }
}
struct ChartPoint: Identifiable {
  var id: String
  var day: Date
  var value: Double
  var detail: String = ""
}
struct NativeChart: View {
  let title: String
  let unit: String
  let points: [ChartPoint]
  var target: Double? = nil
  var bars = false
  var zero = false
  @State private var selection: Date?
  @EnvironmentObject var store: NativeStore
  var selected: ChartPoint? {
    guard let selection else { return nil }
    return points.min {
      abs($0.day.timeIntervalSince(selection)) < abs($1.day.timeIntervalSince(selection))
    }
  }
  var domain: ClosedRange<Double> {
    let values = points.map(\.value) + (target.map { [$0] } ?? [])
    let low = values.min() ?? 0
    let high = values.max() ?? 1
    let margin = max((high - low) * 0.25, abs(high) * 0.08, unit == "%" ? 5 : unit == "g" ? 20 : 5)
    return (zero ? 0 : max(0, low - margin))...max(1, high + margin)
  }
  private var accent: Color { SundayPalette(night: store.night).chart }
  private var readout: String {
    guard let selected else { return "" }
    let suffix = selected.detail.isEmpty ? "" : " · " + selected.detail
    return dateTitle(dayString(selected.day)) + " · " + displayNumber(selected.value) + " " + unit
      + suffix
  }
  var body: some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack {
        Text(title).font(.headline)
        Spacer()
        Text(unit).font(.caption).foregroundStyle(.secondary)
      }
      if selected != nil {
        Text(readout).font(.caption).foregroundStyle(.secondary).accessibilityIdentifier(
          "chart-readout-" + title)
      }
      if points.isEmpty {
        Text("No measurements yet.").font(.subheadline).foregroundStyle(.secondary).frame(
          height: 110)
      } else {
        plot
      }
    }.padding(.vertical, 7)
  }
  private var plot: some View {
    Chart { marks }
      .chartYScale(domain: domain)
      .chartXAxis {
        AxisMarks(values: .automatic(desiredCount: 3)) { _ in
          AxisValueLabel(format: .dateTime.month(.abbreviated).day())
          AxisGridLine()
        }
      }
      .chartXSelection(value: $selection)
      .chartGesture { proxy in SpatialTapGesture().onEnded { proxy.selectXValue(at: $0.location.x) }
      }
      .frame(height: 165)
      .accessibilityLabel(title + " chart in " + unit).accessibilityIdentifier("chart-" + title)
  }
  @ChartContentBuilder private var marks: some ChartContent {
    ForEach(points) { point in
      if bars {
        BarMark(x: .value("Date", point.day, unit: .day), y: .value(title, point.value))
          .cornerRadius(3).foregroundStyle(accent.opacity(0.65))
      } else {
        LineMark(x: .value("Date", point.day), y: .value(title, point.value)).foregroundStyle(
          accent)
        PointMark(x: .value("Date", point.day), y: .value(title, point.value)).foregroundStyle(
          accent)
      }
    }
    if let target {
      RuleMark(y: .value("Goal", target)).lineStyle(StrokeStyle(lineWidth: 1, dash: [4, 4]))
        .foregroundStyle(Color.gray)
    }
    if let selected {
      RuleMark(x: .value("Selected", selected.day)).foregroundStyle(Color.gray.opacity(0.4))
      PointMark(x: .value("Date", selected.day), y: .value(title, selected.value)).symbolSize(70)
        .foregroundStyle(accent)
    }
  }

}
struct NativeProgressCharts: View {
  @EnvironmentObject var store: NativeStore
  @State private var metric = "weight_lb"
  var body: some View {
    VStack(alignment: .leading, spacing: 12) {
      Picker("Progress measurement", selection: $metric) {
        Text("Weight").tag("weight_lb")
        Text("Calories").tag("calories")
        Text("Protein").tag("protein_g")
      }.pickerStyle(.segmented)
      NativeChart(
        title: metric == "weight_lb" ? "Weight" : metric == "calories" ? "Calories" : "Protein",
        unit: metric == "weight_lb" ? store.unit : metric == "calories" ? "cal" : "g",
        points: store.state["daily"].array.compactMap { row in
          guard let value = row[metric].double else { return nil }
          return ChartPoint(
            id: row["day"].string, day: dateFromDay(row["day"].string),
            value: metric == "weight_lb" && store.metric ? value / 2.2046226218488 : value)
        },
        target: metric == "calories"
          ? store.settings["calorie_goal"].double
          : metric == "protein_g" ? store.settings["protein_goal_g"].double : nil,
        zero: metric != "weight_lb")
    }
  }
}
struct NativeStatsView: View {
  @EnvironmentObject var store: NativeStore
  @State private var section = 0
  @State private var calendar = false
  @State private var scan = false
  @State private var editScan: J?
  var body: some View {
    Page(title: "Stats") {
      Picker("Stats section", selection: $section) {
        Text("Nutrition").tag(0)
        Text("Body").tag(1)
        Text("Weights").tag(2)
      }.pickerStyle(.segmented)
      if section == 0 {
        ForEach(
          [
            ("Calories", "calories", "cal"), ("Protein", "protein_g", "g"),
            ("Sleep", "sleep_hours", "h"),
          ], id: \.0
        ) { title, key, unit in
          NativeChart(
            title: title, unit: unit,
            points: store.state["daily"].array.suffix(28).compactMap { r in
              r[key].double.map {
                ChartPoint(id: r["day"].string, day: dateFromDay(r["day"].string), value: $0)
              }
            },
            target: store.settings[
              key == "calories"
                ? "calorie_goal" : key == "protein_g" ? "protein_goal_g" : "sleep_goal_hours"
            ].double, bars: true, zero: true)
        }
      }
      if section == 1 {
        Button("Add body scan") { scan = true }
        ForEach(
          [
            ("Weight", "total_mass_lb"), ("Body fat", "body_fat_fraction"),
            ("Lean mass", "lean_mass_lb"), ("Fat mass", "fat_mass_lb"),
            ("Bone mass", "bone_mass_lb"), ("Visceral fat", "visceral_fat_lb"),
          ], id: \.1
        ) { title, key in
          NativeChart(
            title: title, unit: key == "body_fat_fraction" ? "%" : store.unit,
            points: store.state["scans"].array.compactMap { r in
              r[key].double.map {
                ChartPoint(
                  id: r["id"].string, day: dateFromDay(r["day"].string),
                  value: $0
                    * (key == "body_fat_fraction" ? 100 : store.metric ? 1 / 2.2046226218488 : 1))
              }
            }, bars: true)
        }
        ForEach(store.state["scans"].array.reversed(), id: \.["id"].string) { r in
          Button {
            editScan = r
          } label: {
            HStack {
              Text(dateTitle(r["day"].string))
              Spacer()
              Text("View scan").foregroundStyle(.secondary)
            }.font(.subheadline)
          }
        }
      }
      if section == 2 {
        HStack {
          Spacer()
          Button("Calendar") { calendar = true }
        }
        ForEach(exercises, id: \.self) { name in
          NativeChart(title: name, unit: "Estimated 1RM · " + store.unit, points: strength(name))
        }
      }
    }.refreshable { await store.refresh() }.sheet(isPresented: $calendar) {
      NativeCalendarView().sundaySheet()
    }.sheet(isPresented: Binding(get: { editScan != nil }, set: { if !$0 { editScan = nil } })) {
      if let editScan { NativeRecordForm(kind: .scan, record: editScan).sundaySheet() }
    }.sheet(isPresented: $scan) { NativeRecordForm(kind: .scan, record: [:]).sundaySheet() }
  }
  private var exercises: [String] {
    Array(
      Set(store.state["workouts"].array.flatMap { $0["sets"].array.map { $0["exercise"].string } })
    ).sorted()
  }
  private func strength(_ name: String) -> [ChartPoint] {
    var days: [String: ChartPoint] = [:]
    for w in store.state["workouts"].array {
      for r in w["sets"].array where r["exercise"].string == name {
        guard let weight = r["weight"].double, let reps = r["reps"].double, weight > 0, reps > 0,
          reps <= 12, !r["set_type"].string.lowercased().contains("warm"),
          !name.lowercased().contains("assisted")
        else { continue }
        let value =
          WorkoutDraft.convert(weight, from: r["weight_unit"].string, to: store.unit)
          * (reps == 1 ? 1 : 1 + reps / 30)
        let day = w["day"].string
        if (days[day]?.value ?? 0) < value {
          days[day] = ChartPoint(
            id: day, day: dateFromDay(day), value: value,
            detail: displayNumber(
              WorkoutDraft.convert(weight, from: r["weight_unit"].string, to: store.unit)) + " "
              + store.unit + " × " + displayNumber(reps))
        }
      }
    }
    return days.values.sorted { $0.day < $1.day }
  }
}
struct NativeCalendarView: View {
  @EnvironmentObject var store: NativeStore
  @State private var day = Date()
  @State private var history: J?
  var body: some View {
    VStack(spacing: 0) {
      SheetHeader(title: "Workout calendar")
      ScrollView {
        VStack(alignment: .leading, spacing: 18) {
          NativeCalendarGrid(selected: $day)
          Text(dateTitle(dayString(day))).font(.headline)
          ForEach(
            store.state["workouts"].array.filter { $0["day"].string == dayString(day) },
            id: \.["id"].string
          ) { w in
            Button {
              history = w
            } label: {
              Label(w["activity"].string, systemImage: "checkmark.circle")
            }
          }
          ForEach(
            store.training["program_calendar"].array.filter { w in
              let d = dayString(day)
              return d >= w["from"].string && (w["until"].isNull || d < w["until"].string)
            }, id: \.["id"].string
          ) { w in
            VStack(alignment: .leading, spacing: 6) {
              Text(w["name"].string).font(.headline)
              if w["mode"].string == "flexible" {
                if w["reset_days"].int > 0 {
                  Text(
                    "Complete all \(w["steps"].array.count) workouts within \(w["reset_days"].int) days."
                  )
                } else {
                  Text("Work through the sequence at your pace.")
                }
              } else {
                let steps = w["steps"].array
                if !steps.isEmpty {
                  let elapsed =
                    Calendar.current.dateComponents(
                      [.day], from: dateFromDay(w["anchor_date"].string),
                      to: dateFromDay(dayString(day))
                    ).day ?? 0
                  let index =
                    w["mode"].string == "weekly"
                    ? (Calendar.current.component(.weekday, from: day) + 5) % 7
                    : (elapsed + w["start_index"].int) % steps.count
                  Text(steps[max(0, index) % steps.count].string)
                }
              }
            }.font(.subheadline).foregroundStyle(.secondary)
          }
        }.padding(20)
      }
    }.sheet(isPresented: Binding(get: { history != nil }, set: { if !$0 { history = nil } })) {
      if let history { NativeWorkoutHistory(workout: history).sundaySheet() }
    }
  }
}

struct DailySummary: View {
  @EnvironmentObject var store: NativeStore
  let meals: [J]
  private func forecast(_ key: String, _ actual: Double) -> Double {
    guard key != "sleep_hours" else { return actual }
    return meals.reduce(actual) { sum, m in
      let r =
        m["recipe_override"].isNull
        ? store.state["recipes"].array.first { $0["recipe_id"] == m["recipe_id"] } ?? [:]
        : m["recipe_override"]
      return sum + (r[key == "calories" ? "calories" : "protein"].double ?? 0)
        * (m["servings"].double ?? 1)
    }
  }
  var body: some View {
    HStack(alignment: .top, spacing: 12) {
      ForEach(
        [
          ("Calories", "calories", "calorie_goal", "cal"),
          ("Protein", "protein_g", "protein_goal_g", "g"),
          ("Sleep", "sleep_hours", "sleep_goal_hours", "h"),
        ], id: \.0
      ) { label, key, target, unit in
        let row = store.state["daily"].array.first { $0["day"].string == store.today } ?? [:]
        let actual = row[key].double ?? 0
        let total = forecast(key, actual)
        let goal = store.settings[target].double ?? 0
        VStack(alignment: .leading, spacing: 6) {
          Text(label).font(.caption).foregroundStyle(.secondary)
          Text(displayNumber(actual) + " " + unit).font(.headline).monospacedDigit()
          if goal > 0 {
            GeometryReader { g in
              ZStack(alignment: .leading) {
                Capsule().fill(.primary.opacity(0.08))
                Capsule().fill(SundayPalette(night: store.night).chart.opacity(0.3)).frame(
                  width: g.size.width * min(1, total / goal))
                Capsule().fill(SundayPalette(night: store.night).chart).frame(
                  width: g.size.width * min(1, actual / goal))
              }
            }.frame(height: 4)
          }
          if !meals.isEmpty && key != "sleep_hours" {
            Text(displayNumber(total) + " projected").font(.caption2).foregroundStyle(.secondary)
          }
          if goal > 0 {
            Text(
              key == "protein_g" && total >= goal
                ? "Goal met"
                : displayNumber(abs(goal - total)) + " " + unit
                  + (total > goal ? " over" : key == "protein_g" ? " short" : " left")
            ).font(.caption2).foregroundStyle(.secondary)
          }
        }.frame(maxWidth: .infinity, alignment: .leading)
      }
    }
  }
}
