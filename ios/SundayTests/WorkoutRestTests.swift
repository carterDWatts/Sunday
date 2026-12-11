import XCTest
import UserNotifications
import AVFAudio
@testable import Sunday

@MainActor private final class TestNotifications:WorkoutNotificationClient {
    var authorization:UNAuthorizationStatus = .authorized
    var grants=true
    var requests:[UNNotificationRequest]=[]
    var prompts=0
    var additions=0
    var fails=false
    var duringAuthorization:(() async -> Void)?
    var duringAdd:(() async -> Void)?
    func status() async -> UNAuthorizationStatus { authorization }
    func authorize() async -> Bool { prompts+=1;await duringAuthorization?();authorization=grants ? .authorized : .denied;return grants }
    func add(_ request:UNNotificationRequest) async throws {
        additions+=1
        if fails { throw URLError(.unknown) }
        await duringAdd?();requests=[request]
    }
    func cancel() { requests=[] }
}

final class WorkoutRestTests:XCTestCase {
    func workout(end:Double=Date().timeIntervalSince1970+120) -> LockWorkout {
        .init(account:"account",id:"workout",title:"Push",started:Date().timeIntervalSince1970-30,dark:false,sets:[
            .init(token:"one",exercise:"Bench",detail:"100 lb × 8",completed:true,valid:true,rest:120),
            .init(token:"two",exercise:"Row",detail:"80 lb × 8",completed:false,valid:true,rest:120)
        ],restEnd:end,restDuration:120,restSet:"one")
    }
    @MainActor func testDeadlineReplacementCancellationAndNoDuplicateSchedule() async {
        let client=TestNotifications(),scheduler=WorkoutRestScheduler(client:client)
        var w=workout()
        await scheduler.sync(w)
        XCTAssertEqual(client.requests.count,1)
        let request=client.requests[0]
        XCTAssertEqual(request.identifier,WorkoutRestNotice.identifier)
        XCTAssertEqual(request.content.title,"Rest complete")
        XCTAssertEqual(request.content.body,"Row is up next.")
        XCTAssertNil(request.content.sound, "A notification must never play a second bell on the ringer route")
        XCTAssertEqual((request.trigger as? UNTimeIntervalNotificationTrigger)?.timeInterval ?? 0,120,accuracy:1)
        await scheduler.sync(w);XCTAssertEqual(client.additions,1)
        w.restEnd!+=10;await scheduler.sync(w)
        XCTAssertEqual(client.requests.count,1);XCTAssertEqual(client.additions,2)
        XCTAssertEqual(client.requests[0].content.userInfo["restEnd"] as? Double,w.restEnd)
        w.restEnd!-=10;await scheduler.sync(w)
        XCTAssertEqual(client.requests[0].content.userInfo["restEnd"] as? Double,w.restEnd)
        w.restEnd=nil;await scheduler.sync(w);XCTAssertTrue(client.requests.isEmpty)
        await scheduler.sync(workout());await scheduler.sync(nil);XCTAssertTrue(client.requests.isEmpty)
    }
    @MainActor func testPermissionOnlyForAnActiveRestAndDenialDoesNotRepeat() async {
        let client=TestNotifications(),scheduler=WorkoutRestScheduler(client:client)
        client.authorization = .notDetermined;client.grants=false
        await scheduler.sync(nil,requestPermission:true);XCTAssertEqual(client.prompts,0)
        let w=workout();await scheduler.sync(w,requestPermission:true)
        XCTAssertEqual(client.prompts,1);XCTAssertTrue(client.requests.isEmpty)
        await scheduler.sync(w,requestPermission:true);await scheduler.sync(workout(),requestPermission:true)
        XCTAssertEqual(client.prompts,1)
    }
    @MainActor func testCancelWhilePermissionPromptIsOpenCannotLeaveAnAlert() async {
        let client=TestNotifications(),scheduler=WorkoutRestScheduler(client:client)
        client.authorization = .notDetermined
        client.duringAuthorization={ await scheduler.sync(nil) }
        await scheduler.sync(workout(),requestPermission:true)
        XCTAssertEqual(client.prompts,1);XCTAssertEqual(client.additions,0);XCTAssertTrue(client.requests.isEmpty)
    }
    @MainActor func testLatestDeadlineWinsEvenWhenChangedDuringNotificationAdd() async {
        let client=TestNotifications(),scheduler=WorkoutRestScheduler(client:client),first=workout()
        var next=first;next.restEnd!+=10
        client.duringAdd={ client.duringAdd=nil;await scheduler.sync(next) }
        await scheduler.sync(first)
        XCTAssertEqual(client.requests.count,1)
        XCTAssertEqual(client.requests[0].content.userInfo["restEnd"] as? Double,next.restEnd)
        XCTAssertEqual(client.additions,2)
    }
    @MainActor func testExpiredUnknownOrUncheckedSourceAndFailureRetry() async {
        let client=TestNotifications(),scheduler=WorkoutRestScheduler(client:client)
        await scheduler.sync(workout(end:Date().timeIntervalSince1970-1));XCTAssertTrue(client.requests.isEmpty)
        var w=workout();w.restSet="missing";await scheduler.sync(w);XCTAssertTrue(client.requests.isEmpty)
        w.restSet="two";await scheduler.sync(w);XCTAssertTrue(client.requests.isEmpty)
        w.restSet="one";client.fails=true;await scheduler.sync(w);XCTAssertTrue(client.requests.isEmpty)
        client.fails=false;await scheduler.sync(w);XCTAssertEqual(client.requests.count,1)
    }
    @MainActor func testWebExpiryDoesNotRaceBackgroundDeliveryButFinishingCancels() async throws {
        let client=TestNotifications(),scheduler=WorkoutRestScheduler(client:client)
        var w=workout(end:Date().timeIntervalSince1970+0.05)
        await scheduler.sync(w)
        try await Task.sleep(for:.milliseconds(100))
        w.restEnd=nil;await scheduler.sync(w)
        XCTAssertEqual(client.requests.count,1,"Let iOS deliver an already-due alert")
        await scheduler.sync(nil);XCTAssertTrue(client.requests.isEmpty)
    }
    func testBellFollowsHeadphonesAndNeverFallsBackToSpeakerDuringThatRest() {
        for headphones: AVAudioSession.Port in [.bluetoothA2DP, .bluetoothHFP, .headphones, .bluetoothLE, .usbAudio] {
            var route = RestBellRoute()
            XCTAssertTrue(route.allows([.builtInSpeaker]))
            XCTAssertTrue(route.allows([headphones]))
            XCTAssertFalse(route.allows([headphones, .builtInSpeaker]))
            XCTAssertFalse(route.allows([]))
            XCTAssertFalse(route.allows([.builtInSpeaker]))
            XCTAssertTrue(route.allows([headphones]))
        }
    }

    @MainActor func testBellUpdatesDeadlineSkipsAndFinishesBothStrikesAfterWebExpiry() async throws {
        let bell = WorkoutRestBell()
        var w = workout()
        bell.update(w)
        let initial = try XCTUnwrap(bell.player)
        let session = AVAudioSession.sharedInstance()
        XCTAssertEqual(session.category, .playback)
        XCTAssertTrue(session.categoryOptions.contains(.mixWithOthers))
        XCTAssertFalse(session.categoryOptions.contains(.defaultToSpeaker))
        bell.update(w)
        XCTAssertTrue(initial === bell.player)
        w.restEnd! += 10
        bell.update(w)
        let replacement = try XCTUnwrap(bell.player)
        XCTAssertFalse(replacement === initial)
        w.restEnd = nil
        bell.update(w)
        XCTAssertNil(bell.player)
        w.restEnd = Date().timeIntervalSince1970 + 5
        bell.update(w)
        w.restEnd = Date().timeIntervalSince1970
        bell.update(w)
        let playing = try XCTUnwrap(bell.player)
        XCTAssertTrue((0.7...1.0).contains(playing.duration))
        for _ in 0..<15 where playing.currentTime == 0 {
            try await Task.sleep(for: .milliseconds(10))
        }
        XCTAssertGreaterThan(playing.currentTime, 0)
        w.restEnd = nil
        bell.update(w)
        XCTAssertTrue(bell.player === playing, "Clearing an expired timer must let the second strike ring")
        try await Task.sleep(for: .seconds(2))
        XCTAssertNil(bell.player)
        w.restEnd = Date().timeIntervalSince1970 - 5
        bell.update(w)
        XCTAssertNil(bell.player, "Opening an expired workout must be silent")
    }
}
