import SwiftUI

@main
struct SundayApp: App {
    @UIApplicationDelegateAdaptor(SundayAppDelegate.self) var appDelegate
    var body: some Scene {
        WindowGroup { SundayWebContainer().ignoresSafeArea() }
    }
}

private struct SundayWebContainer: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> SundayController { SundayController() }
    func updateUIViewController(_ controller: SundayController, context: Context) {}
}
