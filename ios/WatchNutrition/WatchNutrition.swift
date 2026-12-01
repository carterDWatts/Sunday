import Foundation

// The complication shares daily totals only. Workouts, meals and messages stay in the app.
struct WatchNutrition: Codable, Equatable {
    let account: String
    let day: String
    let timeZone: String?
    let calories: String
    let protein: String
    let calorieFraction: Double?
    let proteinFraction: Double?
    let dark: Bool

    func endOfDay(containing date: Date) -> Date? {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone.flatMap(TimeZone.init(identifier:)) ?? .current
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        guard let year = parts.year, let month = parts.month, let dayNumber = parts.day,
              day == String(format: "%04d-%02d-%02d", year, month, dayNumber) else { return nil }
        return calendar.dateInterval(of: .day, for: date)?.end
    }
}

struct WatchNutritionRecord: Codable {
    static let group = "group.com.carterwatts.sunday.watch-today"
    static let kind = "SundayWatchNutrition"
    static let key = "sunday.today.complication"
    static let destination = URL(string: "sunday-watch://today")!
    let revision: Double
    let nutrition: WatchNutrition?

    static func read(from defaults: UserDefaults?) -> Self? {
        defaults?.data(forKey: key).flatMap { try? JSONDecoder().decode(Self.self, from: $0) }
    }

    // File and background deliveries can arrive after a newer account, day or sign-out.
    func store(in defaults: UserDefaults?) -> Bool {
        guard let defaults else { return false }
        let previous = Self.read(from: defaults)
        guard previous.map({ $0.revision < revision }) ?? true,
              let bytes = try? JSONEncoder().encode(self) else { return false }
        defaults.set(bytes, forKey: Self.key)
        return previous?.nutrition != nutrition
    }
}
