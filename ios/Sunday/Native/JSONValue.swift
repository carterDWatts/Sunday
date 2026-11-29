import Foundation

/// Lossless API boundary. Unknown server fields survive round trips and conflict checks.
enum JSONValue: Codable, Equatable, Hashable {
  case null
  case bool(Bool)
  case number(Double)
  case string(String)
  case array([JSONValue])
  case object([String: JSONValue])
  init(from decoder: Decoder) throws {
    let c = try decoder.singleValueContainer()
    if c.decodeNil() {
      self = .null
    } else if let v = try? c.decode(Bool.self) {
      self = .bool(v)
    } else if let v = try? c.decode(Double.self) {
      self = .number(v)
    } else if let v = try? c.decode(String.self) {
      self = .string(v)
    } else if let v = try? c.decode([JSONValue].self) {
      self = .array(v)
    } else {
      self = .object(try c.decode([String: JSONValue].self))
    }
  }
  func encode(to encoder: Encoder) throws {
    var c = encoder.singleValueContainer()
    switch self {
    case .null: try c.encodeNil()
    case .bool(let v): try c.encode(v)
    case .number(let v): try c.encode(v)
    case .string(let v): try c.encode(v)
    case .array(let v): try c.encode(v)
    case .object(let v): try c.encode(v)
    }
  }
  subscript(_ key: String) -> JSONValue {
    get { object[key] ?? .null }
    set {
      var d = object
      d[key] = newValue
      self = .object(d)
    }
  }
  var object: [String: JSONValue] {
    if case .object(let v) = self { return v }
    return [:]
  }
  var array: [JSONValue] {
    if case .array(let v) = self { return v }
    return []
  }
  var string: String {
    switch self {
    case .string(let v): return v
    case .number(let v): return v == v.rounded() ? String(format: "%.0f", v) : String(v)
    default: return ""
    }
  }
  var double: Double? {
    if case .number(let v) = self { return v }
    return nil
  }
  var int: Int { Int(double ?? Double(string) ?? 0) }
  var bool: Bool {
    if case .bool(let v) = self { return v }
    return false
  }
  var isNull: Bool { self == .null }
  func merging(_ values: [String: JSONValue]) -> JSONValue {
    .object(object.merging(values) { _, b in b })
  }
  static func text(_ value: String) -> JSONValue { .string(value) }
  static func numeric(_ value: String) -> JSONValue { Double(value).map(JSONValue.number) ?? .null }
}
typealias J = JSONValue
extension JSONValue: ExpressibleByStringLiteral, ExpressibleByIntegerLiteral,
  ExpressibleByFloatLiteral, ExpressibleByBooleanLiteral, ExpressibleByDictionaryLiteral,
  ExpressibleByArrayLiteral
{
  init(stringLiteral value: String) { self = .string(value) }
  init(integerLiteral value: Int) { self = .number(Double(value)) }
  init(floatLiteral value: Double) { self = .number(value) }
  init(booleanLiteral value: Bool) { self = .bool(value) }
  init(dictionaryLiteral elements: (String, JSONValue)...) {
    self = .object(Dictionary(uniqueKeysWithValues: elements))
  }
  init(arrayLiteral elements: JSONValue...) { self = .array(elements) }
}
func displayNumber(_ value: Double?) -> String {
  value?.formatted(.number.precision(.fractionLength(0...2))) ?? "—"
}
func restText(_ seconds: Double) -> String {
  let s = max(0, Int(seconds))
  return "\(s / 60):" + String(format: "%02d", s % 60)
}
// Calendar days are local noon so date pickers and charts never shift to the previous day.
func dateFromDay(_ day: String) -> Date {
  let f = DateFormatter()
  f.locale = Locale(identifier: "en_US_POSIX")
  f.dateFormat = "yyyy-MM-dd"
  f.timeZone = .current
  let date = f.date(from: day) ?? Date()
  return Calendar.current.date(bySettingHour: 12, minute: 0, second: 0, of: date) ?? date
}
func dayString(_ date: Date) -> String {
  let f = DateFormatter()
  f.locale = Locale(identifier: "en_US_POSIX")
  f.dateFormat = "yyyy-MM-dd"
  f.timeZone = .current
  return f.string(from: date)
}
func dateTitle(_ day: String) -> String {
  let f = DateFormatter()
  f.dateFormat = "EEEE, MMMM d"
  return f.string(from: dateFromDay(day))
}
func inputNumber(_ value: Double) -> String {
  String(format: "%.4f", locale: Locale(identifier: "en_US_POSIX"), value).replacingOccurrences(
    of: #"\.?0+$"#, with: "", options: .regularExpression)
}

/// Python timestamps include fractional seconds; accept both server and standard ISO-8601 forms.
func workoutElapsed(_ startedAt: String, now: Date = Date()) -> TimeInterval {
  let formatter = ISO8601DateFormatter()
  formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
  var start = formatter.date(from: startedAt)
  if start == nil {
    formatter.formatOptions = [.withInternetDateTime]
    start = formatter.date(from: startedAt)
  }
  return start.map { max(0, now.timeIntervalSince($0)) } ?? 0
}
