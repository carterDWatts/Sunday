import UIKit
import WebKit
import AuthenticationServices
import SafariServices
import Network

@MainActor
final class SundayController: UIViewController, WKNavigationDelegate, WKUIDelegate,
    WKScriptMessageHandler, ASWebAuthenticationPresentationContextProviding {
    private var webView: WKWebView!
    private var workoutBridge: SundayWorkoutBridge?
    private var voiceBridge: SundayVoiceBridge?
    private var authSession: ASWebAuthenticationSession?
    private var replyReader: UIView?
    private let progress = UIActivityIndicatorView(style: .medium)
    private let retryStack = UIStackView()
    private let networkMonitor = NWPathMonitor()
    private var failedLoad = false
    private var isDark = UserDefaults.standard.bool(forKey: "winterTheme")
    private var themeColor: UIColor { isDark ? UIColor(red: 0.04, green: 0.08, blue: 0.11, alpha: 1) : .white }
    override var preferredStatusBarStyle: UIStatusBarStyle { isDark ? .lightContent : .darkContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.limitsNavigationsToAppBoundDomains = true
        config.applicationNameForUserAgent = "SundayiOS/0.1"
        config.allowsInlineMediaPlayback = true
        config.userContentController.add(WeakMessageHandler(self), name: "sunday")
        // Only this app's exact origin can call the native bridge.
        let script = """
        if (location.origin === new URL('\(AppConfiguration.origin.absoluteString)').origin) {
          window.sundayNativeBodySpec = true;
          window.sundayNativeWatch = true;
          window.sundayNativeWorkoutSync = true;
          window.sundayNativeVoice = true;
          window.sundayNativeReplyNotifications = true;
          window.sundayNativeRestAlerts = true;
          const update = () => window.webkit.messageHandlers.sunday.postMessage({action:'theme',dark:document.documentElement.dataset.theme==='evil-winter'});
          new MutationObserver(update).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
          update();
        }
        """
        config.userContentController.addUserScript(WKUserScript(source: script, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        webView = SundayWebView(frame: .zero, configuration: config)
        SundayWatchPhone.shared.webView = webView
        SundayWatchPhone.shared.refreshToday = { [weak webView] in
            webView?.evaluateJavaScript("if (typeof data !== 'undefined' && data) void refreshNavigation().then(() => publishWatchToday())", completionHandler: nil)
        }
        SundayReplyNotifications.shared.webView = webView
        SundayReplyNotifications.shared.showLocalReply = { [weak self] text in self?.showNotificationReply(text) }
        voiceBridge = SundayVoiceBridge(webView: webView)
        workoutBridge = SundayWorkoutBridge(webView: webView)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.isOpaque = false
        webView.scrollView.contentInsetAdjustmentBehavior = .never
        webView.scrollView.keyboardDismissMode = .interactive
        webView.inputAssistantItem.leadingBarButtonGroups = []
        webView.inputAssistantItem.trailingBarButtonGroups = []
        webView.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(webView)
        NSLayoutConstraint.activate([
            webView.topAnchor.constraint(equalTo: view.topAnchor),
            webView.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: view.trailingAnchor)
        ])
        progress.translatesAutoresizingMaskIntoConstraints = false
        progress.hidesWhenStopped = true
        view.addSubview(progress)
        NSLayoutConstraint.activate([progress.centerXAnchor.constraint(equalTo: view.centerXAnchor), progress.centerYAnchor.constraint(equalTo: view.centerYAnchor)])
        let title = UILabel()
        title.text = "Couldn’t connect to Sunday"
        title.font = .preferredFont(forTextStyle: .headline)
        title.textAlignment = .center
        title.numberOfLines = 0
        let detail = UILabel()
        detail.text = "Check your connection and try again."
        detail.font = .preferredFont(forTextStyle: .body)
        detail.textAlignment = .center
        detail.numberOfLines = 0
        let retry = UIButton(type: .system)
        retry.setTitle("Try again", for: .normal)
        retry.addTarget(self, action: #selector(loadSunday), for: .touchUpInside)
        retryStack.axis = .vertical
        retryStack.spacing = 12
        [title, detail, retry].forEach { retryStack.addArrangedSubview($0) }
        retryStack.translatesAutoresizingMaskIntoConstraints = false
        retryStack.isHidden = true
        view.addSubview(retryStack)
        NSLayoutConstraint.activate([
            retryStack.centerXAnchor.constraint(equalTo: view.centerXAnchor), retryStack.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            retryStack.leadingAnchor.constraint(greaterThanOrEqualTo: view.leadingAnchor, constant: 28),
            retryStack.trailingAnchor.constraint(lessThanOrEqualTo: view.trailingAnchor, constant: -28)
        ])
        applyAppearance()
        networkMonitor.pathUpdateHandler = { [weak self] path in
            guard path.status == .satisfied else { return }
            Task { @MainActor in if self?.failedLoad == true { self?.loadSunday() } }
        }
        networkMonitor.start(queue: DispatchQueue(label: "Sunday.connection"))
        NotificationCenter.default.addObserver(self, selector: #selector(resume), name: UIApplication.didBecomeActiveNotification, object: nil)
        loadSunday()
        SundayReplyNotifications.shared.deliver()
    }

    deinit { networkMonitor.cancel(); NotificationCenter.default.removeObserver(self) }

    @objc private func loadSunday() {
        voiceBridge?.stop()
        failedLoad = false
        retryStack.isHidden = true
        webView.isHidden = false
        progress.startAnimating()
        var request = URLRequest(url: AppConfiguration.origin)
        request.timeoutInterval = 30
        webView.load(request)
    }
    // A cold WebView can be offline or still loading its shell. Keep the delivered
    // reply readable until the conversation acknowledges that exact turn.
    private func showNotificationReply(_ text: String?) {
        guard let text else { dismissReplyReader(); return }
        if let reader = replyReader, let body = reader.viewWithTag(1) as? UITextView {
            if body.text != text { body.text = text }
            return
        }
        let reader = UIView()
        reader.backgroundColor = themeColor
        let body = UITextView()
        body.tag = 1
        body.isEditable = false
        body.backgroundColor = .clear
        body.font = .preferredFont(forTextStyle: .body)
        body.adjustsFontForContentSizeCategory = true
        body.text = text
        let close = UIButton(type: .close)
        close.accessibilityLabel = "Close reply"
        close.addTarget(self, action: #selector(closeLocalReply), for: .touchUpInside)
        for item in [reader, body, close] { item.translatesAutoresizingMaskIntoConstraints = false }
        view.addSubview(reader)
        reader.addSubview(body)
        reader.addSubview(close)
        let safe = reader.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            reader.topAnchor.constraint(equalTo: view.topAnchor), reader.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            reader.leadingAnchor.constraint(equalTo: view.leadingAnchor), reader.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            close.topAnchor.constraint(equalTo: safe.topAnchor, constant: 8), close.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -14),
            close.heightAnchor.constraint(equalToConstant: 44), close.widthAnchor.constraint(equalToConstant: 44),
            body.topAnchor.constraint(equalTo: close.bottomAnchor), body.bottomAnchor.constraint(equalTo: safe.bottomAnchor),
            body.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 16), body.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -16)
        ])
        replyReader = reader
    }

    @objc private func closeLocalReply() { SundayReplyNotifications.shared.dismissReader() }

    private func dismissReplyReader() { replyReader?.removeFromSuperview(); replyReader = nil }

    @objc private func resume() {
        if failedLoad { loadSunday(); return }
        workoutBridge?.deliver()
        SundayWatchPhone.shared.deliver()
        SundayReplyNotifications.shared.deliver()
        // Resume polling without replacing the document or interrupting a draft.
        webView?.evaluateJavaScript("if(typeof syncChat==='function' && typeof data!=='undefined' && data){void syncChat();void refreshNavigation();}", completionHandler: nil)
    }
    private func applyAppearance() {
        overrideUserInterfaceStyle = isDark ? .dark : .light
        view.backgroundColor = themeColor
        webView.backgroundColor = themeColor
        webView.scrollView.backgroundColor = themeColor
        setNeedsStatusBarAppearanceUpdate()
    }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let url = message.frameInfo.request.url,
              AppConfiguration.isInternal(url), let body = message.body as? [String: Any] else { return }
        switch body["action"] as? String {
        case "chatNotifications": SundayReplyNotifications.shared.handle(body)
        case "watchLibrary": SundayWatchPhone.shared.receiveLibrary(body)
        case "watchToday": SundayWatchPhone.shared.receiveToday(body["snapshot"])
        case "voice": voiceBridge?.handle(body)
        case "workout": workoutBridge?.handle(body)
        case "bodyspec":
            if let address = body["url"] as? String { connectBodySpec(address) }
        case "signIn": voiceBridge?.stop(); signIn()
        case "theme":
            isDark = body["dark"] as? Bool ?? false
            UserDefaults.standard.set(isDark, forKey: "winterTheme")
            applyAppearance()
        default: break
        }
    }
    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor { view.window! }
    private func connectBodySpec(_ address: String) {
        guard authSession == nil, let url = URL(string: address),
              AppConfiguration.isInternal(url), url.path == "/auth/bodyspec/authorize",
              url.user == nil, url.password == nil else { return }
        let session = ASWebAuthenticationSession(url: url, callbackURLScheme: AppConfiguration.callbackScheme) { [weak self] callback, error in
            Task { @MainActor in
                guard let self else { return }
                self.authSession = nil
                if (error as? ASWebAuthenticationSessionError)?.code == .canceledLogin { return }
                guard let current = self.webView.url, AppConfiguration.isInternal(current) else { return }
                let fragment = callback.flatMap { url -> String? in
                    guard url.scheme == AppConfiguration.callbackScheme, url.host == "bodyspec" else { return nil }
                    return URLComponents(url: url, resolvingAgainstBaseURL: false)?.percentEncodedFragment
                }
                self.webView.callAsyncJavaScript(
                    "await window.sundayBodySpec.finish(new URLSearchParams(fragment))",
                    arguments: ["fragment": fragment ?? ""], in: nil, in: .page, completionHandler: nil)
            }
        }
        session.presentationContextProvider = self
        authSession = session
        if !session.start() {
            authSession = nil
            webView.evaluateJavaScript("toast('Couldn’t open BodySpec sign-in.', true)")
        }
    }

    private func signIn() {
        guard authSession == nil else { return }
        do {
            let attempt = try LoginAttempt()
            let session = ASWebAuthenticationSession(url: attempt.startURL, callbackURLScheme: AppConfiguration.callbackScheme) { [weak self] url, error in
                Task { @MainActor in
                    guard let self else { return }
                    self.authSession = nil
                    if (error as? ASWebAuthenticationSessionError)?.code == .canceledLogin { return }
                    guard let url, let code = attempt.code(from: url) else { self.showLoginError(); return }
                    await self.completeLogin(code: code, verifier: attempt.verifier)
                }
            }
            session.presentationContextProvider = self
            session.prefersEphemeralWebBrowserSession = false
            authSession = session
            if !session.start() { authSession = nil; showLoginError() }
        } catch { showLoginError() }
    }
    private func completeLogin(code: String, verifier: String) async {
        progress.startAnimating()
        do {
            var request = URLRequest(url: AppConfiguration.origin.appendingPathComponent("auth/native/exchange"))
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.setValue(AppConfiguration.origin.absoluteString, forHTTPHeaderField: "Origin")
            request.httpBody = try JSONSerialization.data(withJSONObject: ["code":code,"verifier":verifier])
            let configuration = URLSessionConfiguration.ephemeral
            configuration.httpCookieAcceptPolicy = .never
            let client = URLSession(configuration: configuration)
            defer { client.invalidateAndCancel() }
            let (_, response) = try await client.data(for: request)
            guard let response = response as? HTTPURLResponse, response.statusCode == 200 else { throw URLError(.userAuthenticationRequired) }
            let headers = response.allHeaderFields.reduce(into: [String:String]()) { result, pair in
                if let key = pair.key as? String, let value = pair.value as? String { result[key] = value }
            }
            let cookies = HTTPCookie.cookies(withResponseHeaderFields: headers, for: AppConfiguration.origin)
            guard let sessionCookie = cookies.first(where: { $0.name == "__Host-sunday" || $0.name == "sunday-dev" }) else { throw URLError(.userAuthenticationRequired) }
            await webView.configuration.websiteDataStore.httpCookieStore.setCookie(sessionCookie)
            loadSunday()
        } catch { progress.stopAnimating(); showLoginError() }
    }
    private func showLoginError() {
        let alert = UIAlertController(title: "Couldn’t sign in", message: "Please try again.", preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default))
        present(alert, animated: true)
    }
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = navigationAction.request.url else { decisionHandler(.cancel); return }
        if AppConfiguration.isInternal(url) { decisionHandler(.allow); return }
        decisionHandler(.cancel)
        guard navigationAction.navigationType == .linkActivated else { return }
        if ["https", "http"].contains(url.scheme ?? "") {
            present(SFSafariViewController(url: url), animated: true)
        } else if ["mailto", "tel"].contains(url.scheme ?? "") { UIApplication.shared.open(url) }
    }
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if navigationAction.targetFrame == nil, let url = navigationAction.request.url, AppConfiguration.isInternal(url) { webView.load(navigationAction.request) }
        return nil
    }
    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) { SundayReplyNotifications.shared.pageSupportsDeliveredReplies = false }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { progress.stopAnimating(); failedLoad = false; SundayReplyNotifications.shared.deliver() }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { failed(error) }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { failed(error) }
    private func failed(_ error: Error) {
        if (error as NSError).code == NSURLErrorCancelled { return }
        progress.stopAnimating(); failedLoad = true; retryStack.isHidden = false; webView.isHidden = true
    }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { loadSunday() }
}

private final class WeakMessageHandler: NSObject, WKScriptMessageHandler {
    weak var delegate: WKScriptMessageHandler?
    init(_ delegate: WKScriptMessageHandler) { self.delegate = delegate }
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        delegate?.userContentController(userContentController, didReceive: message)
    }
}
