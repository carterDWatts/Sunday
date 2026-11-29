import CryptoKit
import Foundation

struct WorkoutRow: Identifiable, Codable, Equatable {
  var id: UUID = UUID()
  var value: J
  var group: String {
    value["exercise_group"].string.nonempty ?? value["movement_id"].string.nonempty
      ?? value["exercise"].string.lowercased()
  }
}
extension String { var nonempty: String? { isEmpty ? nil : self } }
struct WorkoutDraft: Codable, Equatable {
  var value: J
  var rows: [WorkoutRow]
  init(_ value: J) {
    self.value = value
    rows = value["sets"].array.map { WorkoutRow(value: $0) }
  }
  var payload: J { value.merging(["sets": .array(rows.map(\.value))]) }
  var groups: [String] {
    rows.reduce(into: []) { if !$0.contains($1.group) { $0.append($1.group) } }
  }
  mutating func toggle(_ id: UUID) -> Bool {
    guard let i = rows.firstIndex(where: { $0.id == id }) else { return false }
    rows[i].value["completed"] = .bool(!rows[i].value["completed"].bool)
    return rows[i].value["completed"].bool
  }
  mutating func set(_ id: UUID, _ key: String, _ value: J) {
    guard let i = rows.firstIndex(where: { $0.id == id }) else { return }
    rows[i].value[key] = value
  }
  mutating func addSet(group: String) {
    guard let i = rows.lastIndex(where: { $0.group == group }) else { return }
    var row = rows[i].value
    row["completed"] = false
    rows.insert(WorkoutRow(value: row), at: i + 1)
  }
  mutating func addMovement(_ movement: J, metric: Bool) {
    rows.append(
      WorkoutRow(value: [
        "exercise": movement["name"], "movement_id": movement["id"],
        "exercise_group": .string(UUID().uuidString), "tracking_type": movement["tracking_type"],
        "weight": .null, "reps": .null, "weight_unit": .string(metric ? "kg" : "lb"),
        "distance_unit": .string(metric ? "km" : "mi"), "rest_seconds": 120, "completed": false,
      ]))
  }
  static func convert(_ value: Double, from: String, to: String) -> Double {
    value * (from == to ? 1 : from == "kg" ? 2.2046226218488 : 1 / 2.2046226218488)
  }
  static func convertDistance(_ value: Double, from: String, to: String) -> Double {
    let meters = value * (from == "mi" ? 1609.344 : from == "km" ? 1000 : 1)
    return meters / (to == "mi" ? 1609.344 : to == "km" ? 1000 : 1)
  }
  static func best(
    _ exercise: J, workouts: [J], unit: String, movements: [J] = [],
    today: String = dayString(Date())
  ) -> J? {
    func normalized(_ name: String) -> String {
      name.lowercased().split(whereSeparator: { $0.isWhitespace }).joined(separator: " ")
    }
    let movement = movements.first { $0["id"] == exercise["movement_id"] }
    let names = Set(
      ([exercise["exercise"].string] + (movement?["aliases"].array.map(\.string) ?? [])).map(
        normalized))
    let type = exercise["tracking_type"].string
    let rows = workouts.filter { $0["day"].string.isEmpty || $0["day"].string <= today }.flatMap {
      $0["sets"].array
    }.filter { row in
      !row["set_type"].string.lowercased().contains("warm")
        && !row["set_type"].string.lowercased().contains("assist")
        && ((!row["movement_id"].isNull && !exercise["movement_id"].isNull)
          ? row["movement_id"] == exercise["movement_id"]
          : names.contains(normalized(row["exercise"].string)))
    }
    func score(_ r: J) -> Double {
      let reps = r["reps"].double ?? 0
      let weight = convert(
        r["weight"].double ?? 0, from: r["weight_unit"].string.nonempty ?? "lb", to: "lb")
      switch type {
      case "reps": return reps
      case "duration": return r["duration_seconds"].double ?? 0
      case "distance_duration":
        return convertDistance(r["distance"].double ?? 0, from: r["distance_unit"].string, to: "m")
      case "assisted_reps":
        return r["weight"].isNull || reps <= 0 ? -.infinity : -weight + reps * 0.00001
      default: return weight > 0 && reps > 0 ? weight * (reps == 1 ? 1 : 1 + reps / 30) : -.infinity
      }
    }
    return rows.filter { score($0) > -.infinity }.max { score($0) < score($1) }.map { row in
      var r = row
      if let weight = row["weight"].double {
        r["weight"] = .number(
          convert(weight, from: row["weight_unit"].string.nonempty ?? "lb", to: unit))
        r["weight_unit"] = .string(unit)
      }
      return r
    }
  }
  func suggestion(_ group: String) -> ProgressionOffer? {
    let members = rows.filter { $0.group == group }
    guard let first = members.first else { return nil }
    let config = first.value["rep_range"]
    let kind = first.value["tracking_type"].string
    guard ["", "weight_reps", "assisted_reps"].contains(kind),
      let step = config["increment"].double, step > 0
    else { return nil }
    let unit = config["unit"].string
    let low = config["min"].double ?? 8
    let high = config["max"].double ?? 12
    func load(_ r: J) -> Double? {
      r["weight"].double.map {
        Self.convert($0, from: r["weight_unit"].string.nonempty ?? "lb", to: unit)
      }
    }
    func same(_ a: Double?, _ b: Double?) -> Bool {
      guard let a, let b else { return false }
      return abs(a - b) < 0.001
    }
    let done = members.filter { $0.value["completed"].bool }
    var targets: [WorkoutRow]
    let base: Double
    let up: Bool
    if let last = done.last {
      guard let reps = last.value["reps"].double, reps < low, let weight = load(last.value),
        let index = rows.firstIndex(where: { $0.id == last.id })
      else { return nil }
      targets = Array(rows.dropFirst(index + 1)).filter {
        $0.group == group && !$0.value["completed"].bool
      }
      guard !targets.isEmpty, targets.allSatisfy({ same(load($0.value), weight) }) else {
        return nil
      }
      base = weight
      up = false
    } else {
      let previous = value["progression_previous"].array.filter {
        $0["exercise_key"].string == group
      }
      guard previous.count == members.count, let p = previous.first, let weight = load(p),
        previous.allSatisfy({
          $0["completed"].bool && ($0["reps"].double ?? 0) >= high && same(load($0), weight)
        }), members.allSatisfy({ same(load($0.value), weight) })
      else { return nil }
      base = weight
      up = true
      targets = members
    }
    let weight = max(0, base + (up ? 1.0 : -1.0) * (kind == "assisted_reps" ? -1.0 : 1.0) * step)
    guard !same(weight, base) else { return nil }
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys]
    let fingerprint = SHA256.hash(
      data: (try? encoder.encode(J.array(members.map(\.value)))) ?? Data()
    ).map { String(format: "%02x", $0) }.joined()
    guard value["progression_decisions"][group].string != fingerprint else { return nil }
    return ProgressionOffer(
      group: group, up: up, weight: weight, unit: unit, reps: low, max: high,
      targets: targets.map(\.id), fingerprint: fingerprint)
  }
  mutating func decide(_ offer: ProgressionOffer, accept: Bool) {
    var decisions = value["progression_decisions"]
    decisions[offer.group] = .string(offer.fingerprint)
    value["progression_decisions"] = decisions
    if accept {
      for id in offer.targets
      where rows.first(where: { $0.id == id })?.value["completed"].bool == false {
        set(id, "weight", .number(offer.weight))
        set(id, "weight_unit", .string(offer.unit))
        set(id, "reps", .number(offer.reps))
      }
    }
  }
}
struct ProgressionOffer {
  let group: String
  let up: Bool
  let weight: Double
  let unit: String
  let reps: Double
  let max: Double
  let targets: [UUID]
  let fingerprint: String
}
struct RestTimer: Codable, Equatable {
  var rowID: UUID
  var until: Date
  var duration: Double
  func remaining(_ now: Date = Date()) -> Double { max(0, until.timeIntervalSince(now)) }
  mutating func adjust(_ seconds: Double) {
    until = until.addingTimeInterval(seconds)
    duration = max(duration, remaining())
  }
}
