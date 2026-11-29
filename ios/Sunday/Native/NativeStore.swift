import AuthenticationServices
import SwiftUI

struct PendingMutation: Codable {
  var action: String
  var args: J
}
struct NativeCache: Codable {
  var state: J
  var turns: [J]
  var outbox: [J]
  var workout: WorkoutDraft?
  var dirty: Bool
  var rest: RestTimer?
  var draft: String
  var pending: PendingMutation?
  var templateDrafts: [String: WorkoutDraft]?
}
@MainActor final class NativeStore: ObservableObject {
  @Published var state: J = [:]
  @Published var turns: [J] = []
  @Published var outbox: [J] = []
  @Published var templateDrafts: [String: WorkoutDraft] = [:]
  @Published var movements: [J] = []
  @Published var workout: WorkoutDraft?
  @Published var rest: RestTimer?
  @Published var draft = ""
  @Published var error: String?
  @Published var notice: String?
  @Published var loading = true
  @Published var authenticated = false
  @Published var busy = false
  @Published var workoutOpen = false
  @Published var dirty = false
  @Published var pending: PendingMutation?
  var api = NativeAPI.shared
  private var saving: Task<Void, Never>?
  private var epoch = 0
  private var refreshing = false
  private var refreshAgain = false
  private var chatReadVersion = 0
  private var account = ""
  var settings: J { state["settings"] }
  private var cacheIdentityKey: String {
    "Sunday.lastAccount." + (AppConfiguration.origin.host ?? "")
  }
  var night: Bool {
    (settings["theme"].string.nonempty ?? UserDefaults.standard.string(forKey: "Sunday.lastTheme")
      ?? "sunday") == "evil-winter"
  }
  var metric: Bool { settings["unit_system"].string == "metric" }
  var unit: String { metric ? "kg" : "lb" }
  var today: String { state["today"].string.nonempty ?? dayString(Date()) }
  var training: J { state["training"] }
  var allTurns: [J] { Self.mergeTurns(server: turns, local: outbox) }
  static func mergeTurns(server: [J], local: [J]) -> [J] {
    var known = Set<String>()
    return (server + local).filter { known.insert($0["id"].string).inserted }
  }
  var hasPendingChat: Bool { allTurns.contains { $0["status"].string == "pending" } }
  func bootstrap() async {
    await api.restoreCookie()
    #if DEBUG
      try? await api.bootstrapFixture()
    #endif
    if await api.hasSessionCookie(),
      let previous = UserDefaults.standard.string(forKey: cacheIdentityKey)
    {
      account = previous
      loadCache()
      authenticated = !state.object.isEmpty
    }
    await refresh()
    loading = false
  }
  func refresh() async {
    guard !refreshing else {
      refreshAgain = true
      return
    }
    refreshing = true
    defer {
      refreshing = false
      if refreshAgain {
        refreshAgain = false
        Task { await refresh() }
      }
    }
    let generation = epoch
    do {
      let fresh = try await api.request("/api/state")
      guard generation == epoch else { return }
      let id = fresh["account"]["id"].string
      guard !id.isEmpty else {
        throw APIError(
          status: 0, message: "Account data was incomplete. Your local data has been kept.")
      }
      if account != id {
        account = id
        loadCache()
        epoch += 1
      }
      if state != fresh { state = fresh }
      authenticated = true
      UserDefaults.standard.set(id, forKey: cacheIdentityKey)
      UserDefaults.standard.set(fresh["settings"]["theme"].string, forKey: "Sunday.lastTheme")
      if !dirty && pending == nil { adoptWorkout(fresh["training"]["active"]) }
      persist()
    } catch let e as APIError where e.status == 401 {
      if generation == epoch { authenticated = false }
    } catch {
      self.error = error.localizedDescription
    }
  }
  func poll() async {
    guard authenticated else { return }
    let generation = epoch
    chatReadVersion += 1
    let readVersion = chatReadVersion
    do {
      let history = try await api.request("/api/chat")
      guard generation == epoch, readVersion == chatReadVersion else { return }
      guard case .array = history["turns"] else { return }
      let incoming = history["turns"].array
      let changed = incoming != turns
      if changed { turns = incoming }
      let priorOutbox = outbox
      let ids = Set(incoming.map { $0["id"].string })
      outbox.removeAll { ids.contains($0["id"].string) }
      if changed || priorOutbox != outbox { persist() }
      if changed { await refresh() }
    } catch let e as APIError where e.status == 401 {
      if generation == epoch { authenticated = false }
    } catch { /* Retain the current conversation and unsent messages. */  }
  }
  func action(_ action: String, _ args: J = [:]) async throws -> J {
    guard pending == nil, !busy else {
      throw APIError(
        status: 409, message: "Confirm the previous save before making another change.")
    }
    let body = args.merging(["request_id": .string(UUID().uuidString)])
    pending = PendingMutation(action: action, args: body)
    persist()
    return try await retryMutation()
  }
  func retryMutation() async throws -> J {
    guard let request = pending, !busy else {
      throw APIError(status: 409, message: "A save is already running.")
    }
    busy = true
    epoch += 1
    defer { busy = false }
    do {
      let response = try await api.request(
        "/api/action", body: ["action": .string(request.action), "args": request.args])
      guard response.object.keys.contains("result") else {
        throw APIError(status: 0, message: "The save response was incomplete. Retry to confirm it.")
      }
      let result = response["result"]
      epoch += 1
      pending = nil
      if request.action == "training_session" {
        let mode = request.args["mode"].string
        if ["finish", "discard"].contains(mode) {
          workout = nil
          rest = nil
          dirty = false
          workoutOpen = false
        } else if mode == "start" {
          workout = WorkoutDraft(result)
          dirty = false
          workoutOpen = true
        } else if mode == "save" {
          workout?.value["revision"] = result["revision"]
          dirty =
            workout?.payload["sets"] != request.args["sets"]
            || workout?.value["activity"] != request.args["activity"]
        }
      }
      persist()
      await refresh()
      return result
    } catch {
      if let e = error as? APIError, !e.uncertain {
        pending = nil
        persist()
      }
      throw error
    }
  }
  func run(_ operation: @escaping () async throws -> Void) {
    Task { do { try await operation() } catch { self.error = error.localizedDescription } }
  }
  func change(_ action: String, _ args: J = [:]) { run { _ = try await self.action(action, args) } }
  func loadMovements() async {
    do {
      movements = try await api.request("/api/action", body: ["action": "movements", "args": [:]])[
        "result"
      ].array
    } catch { self.error = error.localizedDescription }
  }
  func startWorkout(_ id: String?) async throws {
    _ = try await action(
      "training_session", ["mode": "start", "routine_id": id.map(J.string) ?? .null])
  }
  private func adoptWorkout(_ value: J) {
    if value.isNull {
      workout = nil
      rest = nil
      return
    }
    if workout?.value["id"] != value["id"] {
      workout = WorkoutDraft(value)
      rest = nil
    } else if workout?.value["revision"] != value["revision"] {
      workout = WorkoutDraft(value)
      rest = nil
    }
  }
  func editWorkout(_ change: (inout WorkoutDraft) -> Void) {
    guard var w = workout else { return }
    change(&w)
    workout = w
    dirty = true
    persist()
    saving?.cancel()
    saving = Task {
      try? await Task.sleep(for: .milliseconds(600))
      guard !Task.isCancelled else { return }
      await syncWorkout()
    }
  }
  func syncWorkout() async {
    guard dirty, let w = workout, !busy, pending == nil else { return }
    do {
      _ = try await action(
        "training_session",
        w.payload.merging(["mode": "save", "expected_revision": w.value["revision"]]))
      if dirty { await syncWorkout() }
    } catch { self.error = error.localizedDescription }
  }
  func finishWorkout(discard: Bool = false) async throws {
    saving?.cancel()
    guard !busy, pending == nil, let w = workout else {
      throw APIError(status: 409, message: "Wait for the current save to finish, then try again.")
    }
    _ = try await action(
      "training_session",
      w.payload.merging([
        "mode": .string(discard ? "discard" : "finish"), "expected_revision": w.value["revision"],
      ]))
  }
  func toggleSet(_ id: UUID) {
    guard let row = workout?.rows.first(where: { $0.id == id }) else { return }
    let completed = !row.value["completed"].bool
    editWorkout { _ = $0.toggle(id) }
    if completed {
      let duration = row.value["rest_seconds"].double ?? 120
      rest =
        duration > 0
        ? RestTimer(rowID: id, until: Date().addingTimeInterval(duration), duration: duration) : nil
    } else if rest?.rowID == id {
      rest = nil
    }
    persist()
  }
  func adjustRest(_ amount: Double) {
    rest?.adjust(amount)
    persist()
  }
  func skipRest() {
    rest = nil
    persist()
  }
  func send(_ message: String, attachments: [String] = [], id: String? = nil) async throws -> String
  {
    guard !hasPendingChat || id != nil else {
      throw APIError(status: 409, message: "Wait for the current reply.")
    }
    let requestID = id ?? UUID().uuidString
    if !outbox.contains(where: { $0["id"].string == requestID })
      && !turns.contains(where: { $0["id"].string == requestID })
    {
      outbox.append([
        "id": .string(requestID), "user": .string(message), "assistant": "", "status": "pending",
        "attachment_ids": .array(attachments.map(J.string)),
      ])
    }
    persist()
    do {
      _ = try await api.request(
        "/api/chat/send",
        body: [
          "request_id": .string(requestID), "message": .string(message),
          "attachment_ids": .array(attachments.map(J.string)),
        ])
      await poll()
      return requestID
    } catch {
      if let i = outbox.firstIndex(where: { $0["id"].string == requestID }) {
        outbox[i]["status"] = "failed"
        persist()
      }
      throw error
    }
  }
  func accept(_ turn: J) async throws {
    _ = try await api.request("/api/chat/accept", body: ["turn_id": turn["id"]])
    await poll()
    await refresh()
  }
  func setDraft(_ text: String) {
    draft = text
    persist()
  }
  func signOut() async throws {
    _ = try await api.request("/auth/logout", body: [:])
    await api.clearCookie()
    UserDefaults.standard.removeObject(forKey: cacheIdentityKey)
    epoch += 1
    state = [:]
    templateDrafts = [:]
    turns = []
    outbox = []
    workout = nil
    rest = nil
    draft = ""
    account = ""
    dirty = false
    pending = nil
    authenticated = false
  }
  private var cacheURL: URL? {
    guard !account.isEmpty else { return nil }
    let root = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
      .appendingPathComponent("SundayNative", isDirectory: true)
    try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    var url = root.appendingPathComponent(Data(account.utf8).base64URL + ".json")
    var values = URLResourceValues()
    values.isExcludedFromBackup = true
    try? url.setResourceValues(values)
    return url
  }
  func persist() {
    guard let url = cacheURL else { return }
    let cache = NativeCache(
      state: state, turns: turns, outbox: outbox, workout: workout, dirty: dirty, rest: rest,
      draft: draft, pending: pending, templateDrafts: templateDrafts)
    if let data = try? JSONEncoder().encode(cache) {
      try? data.write(
        to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
      var excluded = url
      var values = URLResourceValues()
      values.isExcludedFromBackup = true
      try? excluded.setResourceValues(values)
    }
  }
  private func loadCache() {
    templateDrafts = [:]
    turns = []
    outbox = []
    workout = nil
    dirty = false
    rest = nil
    draft = ""
    pending = nil
    guard let url = cacheURL, let bytes = try? Data(contentsOf: url),
      let cache = try? JSONDecoder().decode(NativeCache.self, from: bytes)
    else { return }
    templateDrafts = cache.templateDrafts ?? [:]
    state = cache.state
    turns = cache.turns
    outbox = cache.outbox
    workout = cache.workout
    dirty = cache.dirty
    rest = cache.rest
    draft = cache.draft
    pending = cache.pending
  }
}

extension NativeStore {
  func recipeReference(_ reference: String) -> J? {
    if reference.hasPrefix("variation:") {
      return state["meal_variations"].array.first { $0["id"].string == reference }.map {
        $0["recipe"].merging(["_variation_id": $0["id"]])
      }
    }
    if reference.hasPrefix("plan:") {
      let key = String(reference.dropFirst(5))
      guard
        let meal = state["plans"].array.flatMap({ $0["meals"].array }).first(where: {
          $0["date"].string + ":" + $0["slot"].string == key
        })
      else { return nil }
      let r =
        meal["recipe_override"].isNull
        ? state["recipes"].array.first { $0["recipe_id"] == meal["recipe_id"] } ?? .null
        : meal["recipe_override"]
      return r.merging(["_plan": meal])
    }
    return state["recipes"].array.first { $0["recipe_id"].string == reference }
  }
}
