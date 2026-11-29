import XCTest
import UserNotifications
import AudioToolbox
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
        XCTAssertNotNil(request.content.sound)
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
    func testSoundOnceInForegroundAndNeverLateAfterBackground() {
        let notice=WorkoutRestNotice(workout(end:100))!
        var gate=WorkoutRestSoundGate(current:notice,foreground:true)
        XCTAssertTrue(gate.take(notice,now:100));XCTAssertFalse(gate.take(notice,now:100.2))
        var later=workout(end:200);gate.current=WorkoutRestNotice(later)
        gate.setForeground(false,now:150);XCTAssertFalse(gate.take(gate.current!,now:200))
        gate.setForeground(true,now:201);XCTAssertFalse(gate.take(gate.current!,now:201))
        later.restEnd=300;gate.current=WorkoutRestNotice(later)
        XCTAssertFalse(gate.take(notice,now:100),"An old timer callback cannot sound after adjustment")
        gate.current=nil;XCTAssertFalse(gate.take(WorkoutRestNotice(later)!,now:300),"Skipping cancels foreground audio")
    }
    func testBundledChimeCanBeLoadedBySystemAudio() throws {
        let url=try XCTUnwrap(Bundle.main.url(forResource:"rest-complete",withExtension:"wav"))
        var sound:SystemSoundID=0
        XCTAssertEqual(AudioServicesCreateSystemSoundID(url as CFURL,&sound),kAudioServicesNoError)
        AudioServicesDisposeSystemSoundID(sound)
    }
}
