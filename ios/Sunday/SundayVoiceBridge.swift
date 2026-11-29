import Foundation
import WebKit
import UIKit
import Combine

/// The web app owns authenticated chat and saved turns; native code owns the microphone and audio.
@MainActor final class SundayVoiceBridge {
    private weak var webView: WKWebView?
    private let voice = LiveVoice()
    private var subscriptions = Set<AnyCancellable>()
    private var session: String?
    private var background: NSObjectProtocol?

    init(webView: WKWebView) {
        self.webView = webView
        voice.onUtterance = { [weak self] text in self?.emit(["type":"utterance", "text":text]) }
        voice.onSpeech = { [weak self] in
            self?.voice.silencePlayback()
            self?.voice.userBeganSpeaking()
            self?.emit(["type":"interrupt"])
        }
        voice.onClipFinished = { [weak self] in self?.emit(["type":"clipFinished"]) }
        voice.onError = { [weak self] message in self?.emit(["type":"error", "message":message]) }
        let changes: [AnyPublisher<Void,Never>] = [
            voice.$active.map { _ in () }.eraseToAnyPublisher(), voice.$ready.map { _ in () }.eraseToAnyPublisher(),
            voice.$speaking.map { _ in () }.eraseToAnyPublisher(), voice.$transcript.map { _ in () }.eraseToAnyPublisher(),
            voice.$muted.map { _ in () }.eraseToAnyPublisher(), voice.$inputLevel.map { _ in () }.eraseToAnyPublisher()
        ]
        Publishers.MergeMany(changes).receive(on: DispatchQueue.main).sink { [weak self] in self?.publish() }.store(in: &subscriptions)
        background = NotificationCenter.default.addObserver(forName: UIApplication.didEnterBackgroundNotification, object: nil, queue: .main) { [weak self] _ in
            Task { @MainActor in self?.stop() }
        }
    }
    deinit { if let background { NotificationCenter.default.removeObserver(background) } }
    func handle(_ body: [String:Any]) {
        guard let command = body["command"] as? String, let id = body["session"] as? String, id.count <= 100 else { return }
        if command == "start" {
            stop(); session = id
            #if DEBUG
            if ProcessInfo.processInfo.environment["SUNDAY_VOICE_UI_TEST"] == "1" {
                emit(["type":"state","active":true,"ready":true,"speaking":false,"muted":false,"transcript":"","level":0]); return
            }
            #endif
            voice.start(); return
        }
        guard id == session else { return }
        #if DEBUG
        if ProcessInfo.processInfo.environment["SUNDAY_VOICE_UI_TEST"] == "1" {
            if command == "stop" { stop() }
            if command == "mute" { emit(["type":"state","active":true,"ready":true,"speaking":false,"muted":body["muted"] as? Bool ?? false,"transcript":"","level":0]) }
            return
        }
        #endif
        switch command {
        case "stop": stop()
        case "mute": voice.setMuted(body["muted"] as? Bool ?? false)
        case "thinking": voice.prepareReply()
        case "finished": voice.finishReplyAudio()
        case "silence": voice.silencePlayback()
        case "audio":
            guard let audio = body["audio"] as? String, audio.count <= 7_000_000,
                  let text = body["text"] as? String, text.count <= 1000,
                  let url = URL(string:"data:audio/wav;base64," + audio) else { return }
            voice.play(url,text:text)
        default: break
        }
    }
    func stop() {
        voice.stop()
        emit(["type":"ended"])
        session = nil
    }
    private func publish() {
        #if DEBUG
        if ProcessInfo.processInfo.environment["SUNDAY_VOICE_UI_TEST"] == "1" { return }
        #endif
        emit(["type":"state","active":voice.active,"ready":voice.ready,"speaking":voice.speaking,
              "muted":voice.muted,"transcript":voice.transcript,"level":voice.inputLevel])
    }
    private func emit(_ fields: [String:Any]) {
        guard let session, let webView else { return }
        var body=fields; body["session"]=session
        guard let data=try? JSONSerialization.data(withJSONObject:body), let json=String(data:data,encoding:.utf8) else { return }
        webView.evaluateJavaScript("window.SundayVoice?.receive(\(json))",completionHandler:nil)
    }
}
