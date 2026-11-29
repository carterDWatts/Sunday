import XCTest
import AVFoundation
import Speech
@testable import Sunday
final class VoiceTests: XCTestCase {
    func testGeneratedCharacterAudioDecodes() throws {
        for name in ["sunny","moon"] {
            guard let url=Bundle(for:Self.self).url(forResource:name,withExtension:"wav") else { throw XCTSkip("Optional local voice fixtures are not included in public source") }
            let file=try AVAudioFile(forReading:url)
            XCTAssertEqual(file.processingFormat.sampleRate,24000)
            XCTAssertGreaterThan(file.length,24000)
            let pcm=try XCTUnwrap(AVAudioPCMBuffer(pcmFormat:file.processingFormat,frameCapacity:AVAudioFrameCount(file.length)))
            try file.read(into:pcm)
            XCTAssertGreaterThan(pcm.frameLength,24000)
        }
    }
    func testRecordedUtteranceRecognition() throws {
        guard SFSpeechRecognizer.authorizationStatus() == .authorized else { throw XCTSkip("Speech permission requires an unlocked simulator") }
        let recognizer=try XCTUnwrap(SFSpeechRecognizer(locale:Locale(identifier:"en-US")))
        guard recognizer.isAvailable else { throw XCTSkip("Simulator speech recognizer unavailable") }
        guard let url=Bundle(for:Self.self).url(forResource:"input",withExtension:"wav") else { throw XCTSkip("Optional local speech recording is not included in public source") }
        let request=SFSpeechURLRecognitionRequest(url:url)
        request.requiresOnDeviceRecognition=recognizer.supportsOnDeviceRecognition
        let complete=expectation(description:"Recorded speech recognized")
        var finalText="",failure:Error?
        let task=recognizer.recognitionTask(with:request) { result,error in
            if let result, result.isFinal { finalText=result.bestTranscription.formattedString;complete.fulfill() }
            else if let error { failure=error;complete.fulfill() }
        }
        defer { task.cancel() }
        wait(for:[complete],timeout:25)
        XCTAssertNil(failure)
        XCTAssertTrue(finalText.lowercased().contains("one short greeting"),finalText)
    }
    func testThinkingPausesAndFloorControl() {
        XCTAssertEqual(voicePause("I want"),3)
        XCTAssertEqual(voicePause("Yes"),1)
        XCTAssertEqual(voicePause("What is the"),3)
        XCTAssertTrue(keepListeningCommand("I'm not done"))
        XCTAssertFalse(keepListeningCommand("Keep listening to the radio"))
    }
    func testEchoIsIgnoredButStopCanInterrupt() {
        var echo=PlaybackEcho()
        echo.record("Your next workout is chest and shoulders.")
        XCTAssertTrue(echo.suppressDuringPlayback("next workout is chest",final:false))
        XCTAssertFalse(echo.suppressDuringPlayback("stop",final:true))
        XCTAssertFalse(echo.suppressDuringPlayback("Actually I trained legs yesterday",final:true))
        var interruption=PlaybackInterruption()
        XCTAssertTrue(interruption.accept("stop",guarded:true,final:false))
        XCTAssertFalse(interruption.accept("Your",guarded:true,final:false))
    }
    func testRecognitionRolloverKeepsEarlierWords() {
        var draft=DictationDraft()
        draft.update("I had chicken and rice for lunch today")
        draft.restart(preserving:true)
        draft.update("with a little salsa")
        XCTAssertEqual(draft.text,"I had chicken and rice for lunch today with a little salsa")
        draft.restart(preserving:false)
        XCTAssertEqual(draft.text,"")
    }
}
