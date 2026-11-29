import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

@MainActor final class NativeConversationVoice: ObservableObject {
  let engine = LiveVoice()
  @Published var enabled = false
  @Published var waiting = false
  private weak var store: NativeStore?
  private var generation = UUID()
  private var spoken = Set<String>()
  private var pendingIDs = Set<String>()
  private var clip = 0
  private var queue: [String] = []
  func connect(_ store: NativeStore) {
    self.store = store
    engine.onSpeech = { [weak self] in
      self?.generation = UUID()
      self?.engine.silencePlayback()
      self?.engine.userBeganSpeaking()
      self?.pendingIDs.removeAll()
      self?.waiting = false
    }
    engine.onClipFinished = { [weak self] in self?.clip += 1 }
    engine.onError = { [weak self] error in
      self?.store?.error = error
      self?.stop()
    }
    engine.onUtterance = { [weak self] text in
      guard let self, self.enabled else { return }
      if ["stop", "quiet", "stop talking", "wait", "hold on"].contains(
        text.lowercased().trimmingCharacters(in: .punctuationCharacters))
      {
        self.engine.silencePlayback()
        return
      }
      self.queue.append(text)
      self.pump()
    }
  }
  func start() {
    enabled = true
    engine.start()
  }
  func stop() {
    enabled = false
    generation = UUID()
    engine.stop()
    queue = []
    pendingIDs = []
    waiting = false
  }
  func pump() {
    guard enabled, let store, !store.hasPendingChat, !waiting, !queue.isEmpty else { return }
    let text = queue.removeFirst()
    let id = UUID().uuidString
    pendingIDs.insert(id)
    waiting = true
    engine.prepareReply()
    Task {
      do { _ = try await store.send(text, id: id) } catch {
        store.error = error.localizedDescription
        pendingIDs.remove(id)
        waiting = false
        engine.finishReplyAudio()
      }
    }
  }
  func updated() {
    guard enabled, let store else { return }
    for turn in store.turns
    where pendingIDs.contains(turn["id"].string) && turn["status"].string != "pending"
      && !spoken.contains(turn["id"].string)
    {
      let id = turn["id"].string
      spoken.insert(id)
      pendingIDs.remove(id)
      if turn["status"].string == "complete" && turn["save_error"].string.isEmpty {
        speak(id)
      } else {
        waiting = false
        engine.finishReplyAudio()
      }
    }
    pump()
  }
  private func speak(_ id: String) {
    guard let store else { return }
    let token = generation
    Task {
      do {
        for index in 0..<200 {
          let audio = try await store.api.request(
            "/api/voice/speech", body: ["turn_id": .string(id), "index": .number(Double(index))])
          guard enabled, token == generation else { return }
          let before = clip
          if let url = URL(string: "data:audio/wav;base64," + audio["audio"].string) {
            engine.play(url, text: audio["text"].string)
          }
          while clip == before && enabled && token == generation {
            try await Task.sleep(for: .milliseconds(100))
          }
          guard enabled, token == generation else { return }
          if audio["last"].bool { break }
        }
        waiting = false
        engine.finishReplyAudio()
        pump()
      } catch {
        guard enabled, token == generation else { return }
        waiting = false
        engine.finishReplyAudio()
        store.error = "Voice couldn’t play. Your reply is still in chat."
      }
    }
  }
}
struct NativeChatView: View {
  @EnvironmentObject var store: NativeStore
  @StateObject private var voice = NativeConversationVoice()
  @State private var selectedPhotos: [PhotosPickerItem] = []
  @State private var attachments: [String] = []
  @State private var uploading = false
  @State private var recipe: J?
  @State private var history: J?
  @State private var files = false
  @State private var camera = false
  @State private var atBottom = true
  @FocusState private var focused: Bool
  private let bottom = "conversation-bottom"
  var body: some View {
    VStack(spacing: 0) {
      ScrollViewReader { proxy in
        ScrollView {
          LazyVStack(alignment: .leading, spacing: 26) {
            if store.allTurns.isEmpty {
              Text("What’s on your mind?").font(.title2).padding(.top, 30)
            }
            ForEach(store.allTurns, id: \.["id"].string) { turn in
              VStack(alignment: .leading, spacing: 16) {
                if !turn["attachment_ids"].array.isEmpty {
                  HStack {
                    Spacer(minLength: 35)
                    ForEach(turn["attachment_ids"].array, id: \.self) {
                      NativeAttachment(id: $0.string).frame(maxWidth: 250)
                    }
                  }
                }
                if !turn["user"].string.isEmpty {
                  HStack {
                    Spacer(minLength: 30)
                    Text(turn["user"].string).padding(.horizontal, 16).padding(.vertical, 12)
                      .background(
                        SundayPalette(night: store.night).accent.opacity(0.16),
                        in: RoundedRectangle(cornerRadius: 20)
                      ).textSelection(.enabled)
                  }
                }
                if turn["status"].string == "failed" {
                  Button("Retry message") {
                    store.run {
                      _ = try await store.send(
                        turn["user"].string,
                        attachments: turn["attachment_ids"].array.map(\.string),
                        id: turn["id"].string)
                    }
                  }
                } else if !turn["assistant"].string.isEmpty {
                  Text(
                    (try? AttributedString(
                      markdown: turn["assistant"].string,
                      options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)))
                      ?? AttributedString(turn["assistant"].string)
                  ).textSelection(.enabled).lineSpacing(4).frame(
                    maxWidth: .infinity, alignment: .leading
                  )
                  .environment(
                    \.openURL,
                    OpenURLAction { url in
                      if ["recipe", "plan", "variation"].contains(url.scheme ?? "") {
                        let id = url.absoluteString.replacingOccurrences(of: "recipe:", with: "")
                        recipe = store.recipeReference(id)
                        return .handled
                      }
                      return ["https", "http"].contains(url.scheme ?? "")
                        ? .systemAction : .discarded
                    })
                  ForEach(turn["meal_cards"].array, id: \.["recipe_id"].string) { r in
                    Button {
                      recipe = r
                    } label: {
                      Label(r["name"].string, systemImage: "fork.knife").font(.subheadline)
                    }
                  }
                  ForEach(turn["workout_cards"].array, id: \.["id"].string) { w in
                    Button {
                      history = w
                    } label: {
                      Label(w["activity"].string, systemImage: "dumbbell").font(.subheadline)
                    }
                  }
                  if !turn["shopping_list"].isNull {
                    DisclosureGroup("Shopping list") {
                      ForEach(
                        Array(turn["shopping_list"]["items"].array.enumerated()), id: \.offset
                      ) { _, item in
                        HStack {
                          Text(item["name"].string)
                          Spacer()
                          Text(displayNumber(item["required"].double) + " " + item["unit"].string)
                            .foregroundStyle(.secondary)
                        }.font(.subheadline)
                      }
                    }
                  }
                  if turn["id"] == store.allTurns.last?["id"] && !turn["proposal"].isNull
                    && (!turn["saved"].bool || !turn["save_error"].isNull)
                  {
                    NativeProposal(turn: turn)
                  }
                  if !turn["handoff"].isNull {
                    if turn["handoff"]["stale"].bool {
                      Text("This shopping list is out of date. Ask for a fresh one.")
                        .font(.subheadline).foregroundStyle(.secondary)
                    } else {
                      ShareLink(item: turn["handoff"]["message"].string) {
                        Label("Shopping message", systemImage: "square.and.arrow.up")
                      }
                    }
                  }
                }
                if turn["id"] == store.allTurns.last?["id"] {
                  HStack {
                    Spacer()
                    SundayCharacter(
                      night: store.night, thinking: turn["status"].string == "pending"
                    ).frame(width: 54, height: 54)
                  }
                }
              }.id(turn["id"].string)
            }
            Color.clear.frame(height: 1).id(bottom).onAppear { atBottom = true }.onDisappear {
              atBottom = false
            }
          }.padding(.horizontal, 20).padding(.vertical, 14)
        }.scrollDismissesKeyboard(.interactively)
          .onTapGesture { focused = false }
          .overlay(alignment: .bottomTrailing) {
            if !atBottom {
              Button {
                withAnimation { proxy.scrollTo(bottom, anchor: .bottom) }
              } label: {
                Image(systemName: "arrow.down").frame(width: 38, height: 38).background(
                  SundayPalette(night: store.night).surface, in: Circle())
              }.accessibilityLabel("Scroll to bottom").padding(16)
            }
          }
          .onAppear { proxy.scrollTo(bottom, anchor: .bottom) }
          .onChange(of: store.allTurns) { _, _ in
            if atBottom {
              withAnimation(.easeOut(duration: 0.2)) { proxy.scrollTo(bottom, anchor: .bottom) }
            }
            voice.updated()
          }
          .onChange(of: focused) { _, value in
            if value && atBottom { withAnimation { proxy.scrollTo(bottom, anchor: .bottom) } }
          }
      }
      if voice.enabled {
        NativeVoiceStatus(engine: voice.engine, waiting: voice.waiting, end: voice.stop)
      }
      if !attachments.isEmpty {
        HStack {
          ForEach(attachments, id: \.self) { id in
            HStack {
              Image(systemName: id.hasPrefix("pdf-") ? "doc" : "photo")
              Button {
                attachments.removeAll { $0 == id }
              } label: {
                Image(systemName: "xmark.circle.fill")
              }
            }
          }
          Spacer()
        }.padding(.horizontal, 24).padding(.vertical, 6)
      }
      HStack(alignment: .bottom, spacing: 8) {
        Menu {
          PhotosPicker(
            selection: $selectedPhotos, maxSelectionCount: max(1, 3 - attachments.count),
            matching: .images
          ) { Label("Photo library", systemImage: "photo") }
          Button {
            camera = true
          } label: {
            Label("Camera", systemImage: "camera")
          }
          Button {
            files = true
          } label: {
            Label("Attach PDF", systemImage: "doc")
          }
        } label: {
          Image(systemName: "plus").font(.title2).frame(width: 34, height: 42)
        }.accessibilityLabel("Attach file").disabled(uploading || attachments.count >= 3)
        TextField(
          "Message Sunday…", text: Binding(get: { store.draft }, set: { store.setDraft($0) }),
          axis: .vertical
        ).lineLimit(1...5).focused($focused).padding(.vertical, 11).accessibilityIdentifier(
          "Message Sunday")
        Button {
          focused = false
          if voice.enabled { voice.stop() } else { voice.start() }
        } label: {
          Image(systemName: voice.enabled ? "mic.fill" : "mic").frame(width: 30, height: 42)
        }.accessibilityLabel(voice.enabled ? "End voice conversation" : "Start voice conversation")
        Button {
          send()
        } label: {
          Image(systemName: "arrow.up").font(.title3.weight(.semibold)).frame(width: 38, height: 38)
            .background(SundayPalette(night: store.night).accent, in: Circle()).foregroundStyle(
              store.night ? .black : .white)
        }.disabled(
          uploading || store.hasPendingChat
            || (store.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
              && attachments.isEmpty)
        ).accessibilityLabel("Send message")
      }.padding(.horizontal, 10).padding(.vertical, 5).background(
        SundayPalette(night: store.night).surface, in: RoundedRectangle(cornerRadius: 27)
      ).padding(.horizontal, 14).padding(.bottom, 8)
    }
    .sheet(isPresented: Binding(get: { recipe != nil }, set: { if !$0 { recipe = nil } })) {
      if let recipe { NativeRecipeView(recipe: recipe).sundaySheet() }
    }
    .sheet(isPresented: Binding(get: { history != nil }, set: { if !$0 { history = nil } })) {
      if let history { NativeWorkoutHistory(workout: history).sundaySheet() }
    }
    .sheet(isPresented: $camera) {
      NativeCamera { image in
        camera = false
        if let image { upload(image) }
      }
    }
    .fileImporter(isPresented: $files, allowedContentTypes: [.pdf]) { result in
      if case .success(let url) = result {
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        if let bytes = try? Data(contentsOf: url) { upload(bytes, mime: "application/pdf") }
      }
    }
    .onChange(of: selectedPhotos) { _, items in
      Task {
        for item in items {
          if let bytes = try? await item.loadTransferable(type: Data.self),
            let image = UIImage(data: bytes)
          {
            await uploadImage(image)
          }
        }
        selectedPhotos = []
      }
    }
    .onReceive(NotificationCenter.default.publisher(for: .nativeVoiceStop)) { _ in voice.stop() }
    .onChange(of: store.night) { _, _ in voice.stop() }
    .onDisappear { voice.stop() }
    .onAppear { voice.connect(store) }
  }
  private func send() {
    let message = store.draft
    let photos = attachments
    store.setDraft("")
    attachments = []
    focused = false
    store.run { _ = try await store.send(message, attachments: photos) }
  }
  private func upload(_ image: UIImage) { Task { await uploadImage(image) } }
  private func uploadImage(_ image: UIImage) async {
    let ratio = min(1, 1400 / max(image.size.width, image.size.height))
    let size = CGSize(width: image.size.width * ratio, height: image.size.height * ratio)
    let bytes = UIGraphicsImageRenderer(size: size).image { _ in
      image.draw(in: CGRect(origin: .zero, size: size))
    }.jpegData(compressionQuality: 0.75)
    if let bytes { await doUpload(bytes, mime: "image/jpeg") }
  }
  private func upload(_ bytes: Data, mime: String) { Task { await doUpload(bytes, mime: mime) } }
  private func doUpload(_ bytes: Data, mime: String) async {
    guard attachments.count < 3 else { return }
    uploading = true
    defer { uploading = false }
    do {
      let r = try await store.api.request(
        "/api/chat/upload",
        body: ["mime": .string(mime), "data": .string(bytes.base64EncodedString())])
      attachments.append(r["id"].string)
    } catch { store.error = error.localizedDescription }
  }
}
struct NativeVoiceStatus: View {
  @ObservedObject var engine: LiveVoice
  let waiting: Bool
  let end: () -> Void
  var body: some View {
    HStack(spacing: 12) {
      Circle().fill(Color.accentColor).frame(
        width: 6 + engine.inputLevel * 8, height: 6 + engine.inputLevel * 8)
      Text(
        engine.muted
          ? "Microphone muted"
          : engine.speaking
            ? "Speaking" : waiting ? "Thinking" : engine.ready ? "Listening" : "Connecting"
      ).font(.caption)
      Spacer()
      Button {
        engine.setMuted(!engine.muted)
      } label: {
        Image(systemName: engine.muted ? "mic.slash" : "mic")
      }.accessibilityLabel(engine.muted ? "Unmute microphone" : "Mute microphone")
      Button("End", action: end).font(.caption)
    }.padding(.horizontal, 24).padding(.vertical, 10)
  }
}
struct NativeAttachment: View {
  let id: String
  @State private var image: UIImage?
  var body: some View {
    Group {
      if id.hasPrefix("pdf-") {
        Label("PDF attachment", systemImage: "doc.richtext")
      } else if let image {
        Image(uiImage: image).resizable().scaledToFit().clipShape(
          RoundedRectangle(cornerRadius: 16))
      } else {
        ProgressView()
      }
    }.task(id: id) {
      if let data = try? await NativeAPI.shared.raw("/api/chat/attachment?id=" + id) {
        image = UIImage(data: data)
      }
    }
  }
}
struct NativeProposal: View {
  @EnvironmentObject var store: NativeStore
  let turn: J
  var body: some View {
    let p = turn["proposal"]
    VStack(alignment: .leading, spacing: 8) {
      if !turn["save_error"].isNull {
        Text("This change hasn’t been saved.").foregroundStyle(.secondary)
      }
      DisclosureGroup("Review change") { NativeChangeReview(proposal: p) }
      Button("Save change") { store.run { try await store.accept(turn) } }.disabled(store.busy)
    }.font(.subheadline)
  }
}
struct NativeCamera: UIViewControllerRepresentable {
  let completion: (UIImage?) -> Void
  func makeCoordinator() -> Coordinator { Coordinator(completion) }
  func makeUIViewController(context: Context) -> UIImagePickerController {
    let c = UIImagePickerController()
    c.sourceType = UIImagePickerController.isSourceTypeAvailable(.camera) ? .camera : .photoLibrary
    c.delegate = context.coordinator
    return c
  }
  func updateUIViewController(_ c: UIImagePickerController, context: Context) {}
  final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate
  {
    let completion: (UIImage?) -> Void
    init(_ completion: @escaping (UIImage?) -> Void) { self.completion = completion }
    func imagePickerControllerDidCancel(_ picker: UIImagePickerController) { completion(nil) }
    func imagePickerController(
      _ picker: UIImagePickerController,
      didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]
    ) { completion(info[.originalImage] as? UIImage) }
  }
}
