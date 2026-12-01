import SwiftUI

private struct FoodDraft: Codable {
    let id: UUID
    let account: String
    let text: String
}

struct WatchFoodEntry: View {
    @ObservedObject var connection: WatchConnection
    let account: String
    @AppStorage("sunday.watch.foodDraft") private var stored = Data()
    @State private var reviewing = false
    @State private var sent = false
    @State private var error: String?
    private var draft: FoodDraft? {
        guard let value = try? JSONDecoder().decode(FoodDraft.self, from: stored), value.account == account else { return nil }
        return value
    }

    var body: some View {
        Group {
            if draft != nil {
                Button { reviewing = true } label: { Label("Review food", systemImage: "fork.knife") }
            } else {
                TextFieldLink(prompt: Text("What did you eat?")) {
                    Label("Log food", systemImage: "mic")
                } onSubmit: { save($0) }
            }
            if sent { Text("Sent to Sunday chat").font(.caption).foregroundStyle(.secondary) }
        }
        .sheet(isPresented: $reviewing) {
            if let draft {
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Food entry").font(.headline)
                        Text(draft.text)
                        Button("Send to Sunday") {
                            let command = WatchCommand(action: .food, account: account, foodID: draft.id, foodText: draft.text)
                            error = nil
                            connection.send(command, onError: { error = $0 }) {
                                stored = Data()
                                reviewing = false
                                sent = true
                            }
                        }.buttonStyle(.borderedProminent)
                            .disabled(connection.busy || !connection.reachable)
                        if let error { Text(error).font(.caption) }
                        if !connection.reachable { Text("Reconnect your iPhone to send.").font(.caption) }
                        TextFieldLink("Record again", prompt: Text("What did you eat?")) { save($0) }
                            .disabled(connection.busy)
                        Button("Discard", role: .destructive) { reviewing = false; stored = Data() }
                            .disabled(connection.busy)
                    }
                }
            }
        }
    }

    private func save(_ input: String) {
        let text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        guard text.count <= 4000 else { connection.message = "Use a shorter food entry."; return }
        stored = (try? JSONEncoder().encode(FoodDraft(id: UUID(), account: account, text: text))) ?? Data()
        error = nil
        sent = false
        reviewing = true
    }
}

