import ActivityKit
import AppIntents
import Foundation

struct WorkoutActivityAttributes: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        var title: String
        var exercise: String
        var detail: String
        var setToken: String?
        var restEnd: Date?
        var restStart: Date?
        var started: Date
        var dark: Bool
    }
    var workoutID: String
}

struct LockWorkout: Codable {
    struct Set: Codable {
        var token: String
        var exercise: String
        var detail: String
        var completed: Bool
        var valid: Bool
        var rest: Double
    }
    var account: String
    var id: String
    var title: String
    var started: Double
    var dark: Bool
    var sets: [Set]
    var restEnd: Double?
    var restDuration: Double?
    var restSet: String?
    var content: WorkoutActivityAttributes.ContentState {
        let next=sets.first { !$0.completed }
        let end=restEnd.flatMap { $0 > Date().timeIntervalSince1970 ? Date(timeIntervalSince1970:$0) : nil }
        return .init(title:title,exercise:next?.exercise ?? "All sets complete",detail:next?.detail ?? "Finish in Sunday",setToken:next?.valid == true ? next?.token : nil,restEnd:end,restStart:end.map { $0.addingTimeInterval(-(restDuration ?? 120)) },started:Date(timeIntervalSince1970:started),dark:dark)
    }
}
struct LockWorkoutAction: Codable {
    var id: String
    var account: String
    var workoutID: String
    var action: String
    var setToken: String?
    var restEnd: Double?
    var restDuration: Double?
    var restSet: String?
}
extension Notification.Name {
    static let sundayWorkoutChanged = Notification.Name("SundayWorkoutChanged")
}
@MainActor enum WorkoutActivityStore {
    static let snapshotKey="sunday.lockWorkout"
    static let queueKey="sunday.lockWorkout.actions"
    static var snapshot: LockWorkout? {
        get { UserDefaults.standard.data(forKey:snapshotKey).flatMap { try? JSONDecoder().decode(LockWorkout.self,from:$0) } }
        set { UserDefaults.standard.set(try? JSONEncoder().encode(newValue),forKey:snapshotKey); NotificationCenter.default.post(name: .sundayWorkoutChanged, object: nil) }
    }
    static var actions: [LockWorkoutAction] {
        get { UserDefaults.standard.data(forKey:queueKey).flatMap { try? JSONDecoder().decode([LockWorkoutAction].self,from:$0) } ?? [] }
        set { UserDefaults.standard.set(try? JSONEncoder().encode(newValue),forKey:queueKey) }
    }
    static func updateActivity(requestRestPermission:Bool=false) async {
        await WorkoutRestScheduler.shared.sync(snapshot,requestPermission:requestRestPermission)
        guard let w=snapshot else {
            for activity in Activity<WorkoutActivityAttributes>.activities { await activity.end(nil,dismissalPolicy:.immediate) }
            return
        }
        let content=ActivityContent(state:w.content,staleDate:nil)
        for activity in Activity<WorkoutActivityAttributes>.activities where activity.attributes.workoutID != w.id { await activity.end(nil,dismissalPolicy:.immediate) }
        if let activity=Activity<WorkoutActivityAttributes>.activities.first(where:{$0.attributes.workoutID==w.id}) { await activity.update(content) }
        else if ActivityAuthorizationInfo().areActivitiesEnabled { _ = try? Activity.request(attributes:WorkoutActivityAttributes(workoutID:w.id),content:content,pushType:nil) }
    }
    static func record(workoutID:String,action:String,token:String?) -> Bool {
        guard var w=snapshot,w.id==workoutID else { return false }
        if action=="complete" {
            guard let token,let index=w.sets.firstIndex(where:{$0.token==token}),!w.sets[index].completed,w.sets[index].valid else { return false }
            w.sets[index].completed=true
            w.restDuration=w.sets[index].rest
            w.restEnd=w.sets[index].rest>0 ? Date().timeIntervalSince1970+w.sets[index].rest : nil
            w.restSet=token
        } else if action=="skip" { w.restEnd=nil;w.restDuration=nil;w.restSet=nil }
        else if action=="more" || action=="less" {
            guard let end=w.restEnd,end>Date().timeIntervalSince1970 else { return false }
            let delta:Double=action=="more" ? 10 : -10
            w.restEnd=max(Date().timeIntervalSince1970,end+delta);w.restDuration=max(1,(w.restDuration ?? 120)+delta)
        } else { return false }
        snapshot=w
        var queue=actions;queue.append(.init(id:UUID().uuidString,account:w.account,workoutID:w.id,action:action,setToken:token,restEnd:w.restEnd,restDuration:w.restDuration,restSet:w.restSet));actions=queue
        NotificationCenter.default.post(name:Notification.Name("SundayWorkoutAction"),object:nil)
        return true
    }
    static func perform(workoutID:String,action:String,token:String?) async {
        if record(workoutID:workoutID,action:action,token:token) { await updateActivity() }
    }
}
struct WorkoutControlIntent: LiveActivityIntent {
    static var title: LocalizedStringResource="Update workout"
    static var openAppWhenRun=false
    @Parameter(title:"Workout") var workoutID:String
    @Parameter(title:"Action") var action:String
    @Parameter(title:"Set") var token:String
    init() {}
    init(_ id:String,_ action:String,_ token:String="") { workoutID=id;self.action=action;self.token=token }
    @MainActor func perform() async throws -> some IntentResult {
        await WorkoutActivityStore.perform(workoutID:workoutID,action:action,token:token.isEmpty ? nil : token)
        return .result()
    }
}
