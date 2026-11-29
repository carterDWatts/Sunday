import XCTest
@testable import Sunday

final class WorkoutActivityTests: XCTestCase {
    @MainActor func seed() {
        WorkoutActivityStore.actions=[]
        WorkoutActivityStore.snapshot = .init(account:"test",id:"workout",title:"Upper",started:Date().timeIntervalSince1970,dark:true,sets:[
            .init(token:"a",exercise:"Bench",detail:"100 lb × 8 reps",completed:false,valid:true,rest:0),
            .init(token:"b",exercise:"Row",detail:"80 lb × 10 reps",completed:false,valid:true,rest:120),
            .init(token:"c",exercise:"Curl",detail:"Enter values in Sunday",completed:false,valid:false,rest:120)])
    }
    @MainActor func testSupersetCompletionRestAndDuplicateTap() async {
        seed()
        await WorkoutActivityStore.perform(workoutID:"workout",action:"complete",token:"a")
        XCTAssertTrue(WorkoutActivityStore.snapshot!.sets[0].completed)
        XCTAssertNil(WorkoutActivityStore.snapshot!.restEnd)
        XCTAssertEqual(WorkoutActivityStore.snapshot!.content.setToken,"b")
        await WorkoutActivityStore.perform(workoutID:"workout",action:"complete",token:"a")
        XCTAssertEqual(WorkoutActivityStore.actions.count,1)
        await WorkoutActivityStore.perform(workoutID:"workout",action:"complete",token:"b")
        let end=WorkoutActivityStore.snapshot!.restEnd!
        await WorkoutActivityStore.perform(workoutID:"workout",action:"more",token:nil)
        XCTAssertEqual(WorkoutActivityStore.snapshot!.restEnd!,end+10,accuracy:0.01)
        await WorkoutActivityStore.perform(workoutID:"workout",action:"less",token:nil)
        XCTAssertEqual(WorkoutActivityStore.snapshot!.restEnd!,end,accuracy:0.01)
        await WorkoutActivityStore.perform(workoutID:"workout",action:"skip",token:nil)
        XCTAssertNil(WorkoutActivityStore.snapshot!.restEnd)
        XCTAssertNil(WorkoutActivityStore.snapshot!.content.setToken)
        await WorkoutActivityStore.perform(workoutID:"workout",action:"complete",token:"c")
        XCTAssertFalse(WorkoutActivityStore.snapshot!.sets[2].completed)
        WorkoutActivityStore.snapshot=nil;WorkoutActivityStore.actions=[];await WorkoutActivityStore.updateActivity()
    }
    @MainActor func testWrongWorkoutCannotChangeDataAndQueueSurvivesSerialization() async {
        seed()
        await WorkoutActivityStore.perform(workoutID:"other",action:"complete",token:"a")
        XCTAssertTrue(WorkoutActivityStore.actions.isEmpty)
        await WorkoutActivityStore.perform(workoutID:"workout",action:"complete",token:"b")
        let encoded=try! JSONEncoder().encode(WorkoutActivityStore.actions)
        let recovered=try! JSONDecoder().decode([LockWorkoutAction].self,from:encoded)
        XCTAssertEqual(recovered.first?.setToken,"b")
        XCTAssertEqual(recovered.first?.account,"test")
        XCTAssertTrue(WorkoutActivityStore.snapshot!.sets[1].completed)
        WorkoutActivityStore.snapshot=nil;WorkoutActivityStore.actions=[];await WorkoutActivityStore.updateActivity()
    }
}
