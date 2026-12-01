import Foundation

struct WatchToday: Codable, Equatable {
    let account: String
    let day: String
    let dark: Bool
    let calories: String
    let protein: String
    let sleep: String?
    let calorieGoal: String?
    let proteinGoal: String?
    let meals: [String]
    let lifting: String?
    let run: String?
}

struct WatchLift: Codable, Equatable {
    let id: String
    let title: String
    let completed: Int
    let total: Int
    let exercise: String?
    let detail: String?
    let nextToken: String?
    let restSet: String?
    let restEnd: Double?
    let restDuration: Double?
}

struct WatchDashboard: Codable, Equatable {
    var revision: Double = 0
    var today: WatchToday?
    var workout: WatchLift?
}

struct WatchCommand: Codable {
    enum Action: String, Codable {
        case refresh, complete, less, more, skip, food
    }
    var action: Action
    var account: String?
    var workoutID: String?
    var token: String?
    var restEnd: Double?
    var foodID: UUID?
    var foodText: String?
}

struct WatchReply: Codable {
    var dashboard: WatchDashboard
    var error: String?
}

