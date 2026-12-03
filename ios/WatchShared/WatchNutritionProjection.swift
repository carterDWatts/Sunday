import Foundation

extension WatchDashboard {
    var nutritionRecord: WatchNutritionRecord {
        WatchNutritionRecord(revision: revision, nutrition: today.map {
            WatchNutrition(account: $0.account, day: $0.day, timeZone: $0.timeZone,
                           calories: $0.calories, protein: $0.protein,
                           calorieFraction: $0.calorieProgress?.actual, proteinFraction: $0.proteinProgress?.actual,
                           dark: $0.dark, calorieGoal: $0.calorieGoal, proteinGoal: $0.proteinGoal)
        })
    }
}
