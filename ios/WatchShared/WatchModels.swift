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
    var calorieProgress: WatchProgress?
    var proteinProgress: WatchProgress?
    var sleepProgress: WatchProgress?
    var sleepGoal: String?
    var suggestedRoutine: String?
    var timeZone: String?
    var foodBudget: String?
    var sharedAllowance: String?
}

struct WatchProgress: Codable, Equatable {
    var actual: Double
    var planned: Double?
}

struct WatchLift: Codable, Equatable {
    var id: String
    var title: String
    var completed: Int
    var total: Int
    var exercise: String?
    var detail: String?
    var nextToken: String?
    var restSet: String?
    var restEnd: Double?
    var restDuration: Double?
    var rows: [WatchSetRow]?
}

struct WatchDashboard: Codable, Equatable {
    var revision: Double = 0
    var today: WatchToday?
    var workout: WatchLift?
    var library: [WatchRoutine]?
    var receipt: WatchReceipt?
    var catalogID: String?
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

