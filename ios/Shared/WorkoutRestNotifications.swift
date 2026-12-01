import Foundation
import UserNotifications

struct WorkoutRestNotice: Equatable {
    static let identifier = RestNotificationID.request
    let account: String
    let workoutID: String
    let setToken: String
    let end: Double
    let body: String
    var key: String { "\(account):\(workoutID):\(setToken):\(end)" }

    init?(_ workout: LockWorkout?) {
        guard let w=workout,let end=w.restEnd,end.isFinite,
              let token=w.restSet,w.sets.contains(where:{$0.token==token && $0.completed}) else { return nil }
        account=w.account;workoutID=w.id;setToken=token;self.end=end
        body=w.sets.first(where:{!$0.completed}).map { "\($0.exercise) is up next." } ?? "All sets complete. Finish your workout in Sunday."
    }
    func request(now:Date=Date()) -> UNNotificationRequest {
        let content=UNMutableNotificationContent()
        content.title="Rest complete"
        content.body=body
        content.sound=UNNotificationSound(named:UNNotificationSoundName("rest-complete.wav"))
        content.threadIdentifier=RestNotificationID.thread
        content.userInfo=["account":account,"workoutID":workoutID,"setToken":setToken,"restEnd":end,"restKey":key]
        return UNNotificationRequest(identifier:Self.identifier,content:content,trigger:UNTimeIntervalNotificationTrigger(timeInterval:max(0.1,end-now.timeIntervalSince1970),repeats:false))
    }
}

struct WorkoutRestSoundGate {
    var current:WorkoutRestNotice?
    var foreground=false
    private var played=Set<String>()
    init(current:WorkoutRestNotice?=nil,foreground:Bool=false) { self.current=current;self.foreground=foreground }
    mutating func setForeground(_ active:Bool,now:Double=Date().timeIntervalSince1970) {
        foreground=active
        if active,let current,current.end<=now { played.insert(current.key) }
    }
    mutating func take(_ notice:WorkoutRestNotice,now:Double=Date().timeIntervalSince1970) -> Bool {
        guard foreground,current?.key==notice.key,!played.contains(notice.key),now>=notice.end,now-notice.end<2 else { return false }
        played.insert(notice.key);return true
    }
}

@MainActor protocol WorkoutNotificationClient {
    func status() async -> UNAuthorizationStatus
    func authorize() async -> Bool
    func add(_ request:UNNotificationRequest) async throws
    func cancel()
}
@MainActor struct SystemWorkoutNotifications: WorkoutNotificationClient {
    let center=UNUserNotificationCenter.current()
    func status() async -> UNAuthorizationStatus { await center.notificationSettings().authorizationStatus }
    func authorize() async -> Bool { (try? await center.requestAuthorization(options:[.alert,.sound])) ?? false }
    func add(_ request:UNNotificationRequest) async throws { try await center.add(request) }
    func cancel() { center.removePendingNotificationRequests(withIdentifiers:[WorkoutRestNotice.identifier]) }
}

// A single replacement notification follows the deadline, including lock-screen edits.
// Serialize async authorization/add operations so an old deadline cannot win a race.
@MainActor final class WorkoutRestScheduler {
    static let shared=WorkoutRestScheduler(client:SystemWorkoutNotifications())
    private let client:any WorkoutNotificationClient
    private var desired:WorkoutRestNotice?
    private var active:LockWorkout?
    private var applied:WorkoutRestNotice?
    private var initialized=false
    private var busy=false
    private var mayPrompt=false
    private var permissionWasRequested=false
    init(client:any WorkoutNotificationClient) { self.client=client }

    func sync(_ workout:LockWorkout?,requestPermission:Bool=false) async {
        active=workout
        if workout==nil { initialized=false }
        desired=WorkoutRestNotice(workout).flatMap { $0.end>Date().timeIntervalSince1970 ? $0 : nil }
        mayPrompt = mayPrompt || (requestPermission && desired != nil)
        guard !busy else { return }
        busy=true
        defer { busy=false }
        while !initialized || desired != applied {
            let plan=desired
            // Let a due notification finish delivery when the web clock expires.
            // Finishing/discarding or explicitly skipping a future rest still cancels.
            if plan==nil,let previous=applied,previous.end<=Date().timeIntervalSince1970,
               active?.id==previous.workoutID,active?.sets.contains(where:{$0.token==previous.setToken && $0.completed})==true {
                applied=nil;initialized=true;continue
            }
            client.cancel()
            guard let plan else { applied=nil;initialized=true;continue }
            var status=await client.status()
            if status == .notDetermined && mayPrompt && !permissionWasRequested {
                permissionWasRequested=true
                status=await client.authorize() ? .authorized : .denied
            }
            guard desired == plan else { continue }
            if [.authorized,.provisional,.ephemeral].contains(status),plan.end>Date().timeIntervalSince1970 {
                do { try await client.add(plan.request()) }
                catch { initialized=false;return }
            }
            applied=plan;initialized=true
        }
    }
}
