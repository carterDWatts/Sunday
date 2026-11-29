import AuthenticationServices
import SwiftUI

struct SundayPalette {
  let night: Bool
  var background: Color { night ? Color(red: 0.025, green: 0.045, blue: 0.065) : .white }
  var surface: Color { night ? Color(red: 0.065, green: 0.09, blue: 0.115) : Color(white: 0.96) }
  var accent: Color {
    night ? Color(red: 0.65, green: 0.85, blue: 0.94) : Color(red: 0.62, green: 0.46, blue: 0.12)
  }
  var chart: Color {
    night ? Color(red: 0.65, green: 0.85, blue: 0.94) : Color(red: 0.32, green: 0.57, blue: 0.66)
  }
  var ink: Color { night ? Color(red: 0.86, green: 0.90, blue: 0.93) : Color(white: 0.08) }
  var line: Color { ink.opacity(0.12) }
}
struct NativeRoot: View {
  @StateObject private var store = NativeStore()
  @State private var tab = 0
  @State private var account = false
  @State private var keyboardVisible = false
  @Environment(\.scenePhase) private var scenePhase
  var body: some View {
    let palette = SundayPalette(night: store.night)
    Group {
      if store.loading {
        VStack(spacing: 20) {
          SundayCharacter(night: store.night, thinking: true).frame(width: 72, height: 72)
          Text("Sunday").font(.title2.weight(.semibold))
        }.frame(maxWidth: .infinity, maxHeight: .infinity)
      } else if !store.authenticated {
        NativeLoginView()
      } else {
        VStack(spacing: 0) {
          HStack {
            Text("Sunday").font(.title3.weight(.semibold))
            Spacer()
            Button {
              account = true
            } label: {
              Image(systemName: "person.crop.circle").font(.title3)
            }.accessibilityLabel("Account")
          }.padding(.horizontal, 20).padding(.vertical, 12)
          TabView(selection: $tab) {
            NativeChatView().tag(0)
            NativeTodayView().tag(1)
            NativeTrainView().tag(2)
            NativeStatsView().tag(3)
          }.tabViewStyle(.page(indexDisplayMode: .never))
          if store.workout != nil {
            Button {
              store.workoutOpen = true
            } label: {
              HStack {
                Text(store.workout?.value["activity"].string ?? "Workout").lineLimit(1)
                Spacer()
                TimelineView(.periodic(from: .now, by: 1)) { c in
                  Text(
                    store.rest.map { restText($0.remaining(c.date)) }
                      ?? restText(
                        workoutElapsed(store.workout?.value["started_at"].string ?? "", now: c.date)
                      )
                  )
                  .monospacedDigit()
                }
                Image(systemName: "chevron.up")
              }.font(.subheadline).padding(12).background(palette.surface)
            }.accessibilityLabel("Resume workout")
          }
          if tab != 0 || !keyboardVisible {
            HStack {
              ForEach(
                Array(
                  [
                    ("bubble.left", "Chat"), ("calendar", "Today"), ("dumbbell", "Train"),
                    ("chart.xyaxis.line", "Stats"),
                  ].enumerated()), id: \.offset
              ) { index, item in
                Button {
                  withAnimation(.easeOut(duration: 0.18)) { tab = index }
                } label: {
                  VStack(spacing: 7) {
                    Image(systemName: item.0).font(.system(size: 21, weight: .regular))
                    Capsule().fill(tab == index ? palette.accent : .clear).frame(
                      width: 15, height: 3)
                  }.frame(maxWidth: .infinity).frame(height: 45).foregroundStyle(
                    tab == index ? palette.ink : palette.ink.opacity(0.45))
                }.accessibilityLabel(item.1).accessibilityAddTraits(tab == index ? .isSelected : [])
              }
            }.padding(.horizontal, 20).padding(.top, 5).background(palette.background)
          }
        }
      }
    }
    .environmentObject(store).buttonStyle(SundayButtonStyle()).tint(palette.accent).foregroundStyle(
      palette.ink
    )
    .background(palette.background)
    .preferredColorScheme(store.night ? .dark : .light)
    .sheet(isPresented: $account) { NativeAccountView().environmentObject(store).sundaySheet() }
    .sheet(isPresented: $store.workoutOpen) {
      NativeWorkoutView().environmentObject(store).sundaySheet()
    }
    .alert(
      "Couldn’t complete that",
      isPresented: Binding(get: { store.error != nil }, set: { if !$0 { store.error = nil } })
    ) {
      Button("OK") { store.error = nil }
    } message: {
      Text(store.error ?? "")
    }
    .overlay(alignment: .top) {
      if store.pending != nil && !store.busy {
        Button("A save needs confirmation · Retry") {
          store.run { _ = try await store.retryMutation() }
        }.font(.caption).padding(12).background(palette.surface, in: Capsule()).padding(.top, 52)
      }
    }
    .task {
      await store.bootstrap()
      while !Task.isCancelled {
        await store.poll()
        try? await Task.sleep(for: .seconds(3))
      }
    }
    .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillShowNotification))
    { _ in keyboardVisible = true }
    .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillHideNotification))
    { _ in keyboardVisible = false }
    .onChange(of: tab) { _, _ in
      NotificationCenter.default.post(name: .nativeVoiceStop, object: nil)
      Task { await store.refresh() }
    }
    .onChange(of: scenePhase) { _, phase in
      if phase == .active {
        Task {
          await store.refresh()
          await store.poll()
        }
      } else {
        store.persist()
        NotificationCenter.default.post(name: .nativeVoiceStop, object: nil)
      }
    }
  }
}
/// Lists and forms use the same palette as the surrounding page and sheets.
struct SundayList<Content: View>: View {
  @EnvironmentObject var store: NativeStore
  @ViewBuilder var content: Content
  var body: some View {
    List { content.listRowBackground(SundayPalette(night: store.night).background) }
      .scrollContentBackground(.hidden)
      .background(SundayPalette(night: store.night).background)
  }
}
struct SundayForm<Content: View>: View {
  @EnvironmentObject var store: NativeStore
  @ViewBuilder var content: Content
  var body: some View {
    Form { content.listRowBackground(SundayPalette(night: store.night).surface) }
      .scrollContentBackground(.hidden)
      .background(SundayPalette(night: store.night).background)
  }
}
struct Page<Content: View>: View {
  let title: String
  @ViewBuilder var content: Content
  var body: some View {
    ScrollView {
      VStack(alignment: .leading, spacing: 22) {
        if !title.isEmpty { Text(title).font(.largeTitle.weight(.semibold)) }
        content
      }.padding(.horizontal, 20).padding(.top, 16).padding(.bottom, 28)
    }.scrollDismissesKeyboard(.interactively)
  }
}
/// Keep lightweight controls tappable across their entire layout, including icon whitespace.
struct SundayButtonStyle: ButtonStyle {
  func makeBody(configuration: Configuration) -> some View {
    configuration.label.contentShape(Rectangle()).opacity(configuration.isPressed ? 0.65 : 1)
  }
}
struct SheetHeader: View {
  let title: String
  @Environment(\.dismiss) var dismiss
  var body: some View {
    HStack {
      Text(title).font(.headline)
      Spacer()
      Button {
        dismiss()
      } label: {
        Image(systemName: "xmark").font(.body).frame(width: 44, height: 44).contentShape(
          Rectangle())
      }.accessibilityLabel("Close").accessibilityIdentifier("sheet-close")
    }.padding(.horizontal, 20).padding(.top, 26).padding(.bottom, 8)
  }
}
extension View {
  func sundaySheet() -> some View { modifier(SundaySheetStyle()) }
}
private struct SundaySheetStyle: ViewModifier {
  @Environment(\.colorScheme) var colorScheme
  func body(content: Content) -> some View {
    content.buttonStyle(SundayButtonStyle()).tint(SundayPalette(night: colorScheme == .dark).accent)
      .presentationDragIndicator(.visible).presentationCornerRadius(24)
      .presentationBackground(SundayPalette(night: colorScheme == .dark).background)
      .background(BackdropDismiss()).presentationDetents([.fraction(0.9), .large])
  }
}
/// The same outside-tap dismissal behavior applies to every sheet.
struct BackdropDismiss: UIViewControllerRepresentable {
  @Environment(\.dismiss) var dismiss
  func makeUIViewController(context: Context) -> BackdropController {
    let c = BackdropController()
    c.close = { dismiss() }
    return c
  }
  func updateUIViewController(_ c: BackdropController, context: Context) {}
}
final class BackdropController: UIViewController, UIGestureRecognizerDelegate {
  var close: (() -> Void)?
  private weak var gestureView: UIView?
  private var tap: UITapGestureRecognizer?
  private weak var sheet: UIPresentationController?
  override func viewDidAppear(_ animated: Bool) {
    super.viewDidAppear(animated)
    guard tap == nil else { return }
    var host: UIViewController? = parent
    while let current = host {
      if let presentation = current.presentationController, presentation.containerView != nil {
        sheet = presentation
        break
      }
      host = current.parent
    }
    guard let container = sheet?.containerView else { return }
    let tap = UITapGestureRecognizer(target: self, action: #selector(outside))
    tap.delegate = self
    tap.cancelsTouchesInView = false
    container.addGestureRecognizer(tap)
    self.tap = tap
    gestureView = container
  }
  func gestureRecognizer(_ gestureRecognizer: UIGestureRecognizer, shouldReceive touch: UITouch)
    -> Bool
  {
    guard
      let presented = sheet?.presentedView
    else { return false }
    return !presented.bounds.contains(touch.location(in: presented))
  }
  @objc private func outside() { close?() }
  deinit { if let tap { gestureView?.removeGestureRecognizer(tap) } }
}
@MainActor
final class NativeLoginCoordinator: NSObject, ObservableObject,
  ASWebAuthenticationPresentationContextProviding
{
  var session: ASWebAuthenticationSession?
  func signIn(_ store: NativeStore) {
    do {
      let attempt = try LoginAttempt()
      session = ASWebAuthenticationSession(
        url: attempt.startURL, callbackURLScheme: AppConfiguration.callbackScheme
      ) { [weak self] url, error in
        Task { @MainActor in
          self?.session = nil
          guard let url, let code = attempt.code(from: url) else {
            if error != nil && (error as? ASWebAuthenticationSessionError)?.code != .canceledLogin {
              store.error = "Sign-in couldn’t finish. Try again."
            }
            return
          }
          do {
            _ = try await store.api.request(
              "/auth/native/exchange",
              body: ["code": .string(code), "verifier": .string(attempt.verifier)])
            await store.refresh()
            await store.poll()
          } catch { store.error = error.localizedDescription }
        }
      }
      session?.presentationContextProvider = self
      session?.start()
    } catch { store.error = error.localizedDescription }
  }
  func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
    UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap(\.windows)
      .first(where: \.isKeyWindow) ?? ASPresentationAnchor()
  }
}
struct NativeLoginView: View {
  @EnvironmentObject var store: NativeStore
  @StateObject var login = NativeLoginCoordinator()
  var body: some View {
    VStack(spacing: 24) {
      SundayCharacter(night: store.night, thinking: false).frame(width: 100, height: 100)
      Text("Sunday").font(.largeTitle.weight(.semibold))
      Text("Your food, training, and a little company.").foregroundStyle(.secondary)
      Button("Sign in") { login.signIn(store) }.buttonStyle(.borderedProminent)
      Button("Try connection again") { Task { await store.refresh() } }
    }.padding(30).frame(maxWidth: .infinity, maxHeight: .infinity)
  }
}
extension Notification.Name {
  static let nativeVoiceStop = Notification.Name("SundayNativeVoiceStop")
}
