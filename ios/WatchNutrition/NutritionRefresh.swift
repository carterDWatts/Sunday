import Foundation
import Security

// This key can read today's two metrics only. The phone's login never leaves the phone.
enum WatchNutritionAccess {
    static let packetKey = "nutritionReadKey"

    private static var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrAccessGroup as String: WatchNutritionRecord.group,
         kSecAttrService as String: "Sunday.watch.nutrition"]
    }

    static func read(account: String) -> String? {
        var request = query
        request[kSecAttrAccount as String] = account
        request[kSecReturnData as String] = true
        var result: CFTypeRef?
        guard SecItemCopyMatching(request as CFDictionary, &result) == errSecSuccess,
              let data = result as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    static func clear() { SecItemDelete(query as CFDictionary) }

    static func save(_ key: String, account: String) -> Bool {
        guard read(account: account) != key else { return false }
        var request = query
        request[kSecAttrAccount as String] = account
        let bytes = Data(key.utf8)
        let updated = SecItemUpdate(request as CFDictionary, [kSecValueData as String: bytes] as CFDictionary)
        if updated == errSecSuccess { return true }
        guard updated == errSecItemNotFound else { return false }
        request[kSecValueData as String] = bytes
        request[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        return SecItemAdd(request as CFDictionary, nil) == errSecSuccess
    }
}

struct WatchNutritionResponse: Decodable {
    let account: String
    let day: String
    let timeZone: String
    let dark: Bool
    let calories: Double
    let protein: Double
    let calorieGoal: Double?
    let proteinGoal: Double?

    var nutrition: WatchNutrition {
        func display(_ value: Double, step: Double) -> String {
            ((value / step).rounded() * step).formatted(.number.precision(.fractionLength(0)))
        }
        let calGoal = calorieGoal.flatMap { $0 >= 0 ? $0 : nil }
        let proGoal = proteinGoal.flatMap { $0 > 0 ? $0 : nil }
        return WatchNutrition(account: account, day: day, timeZone: timeZone,
                              calories: display(calories, step: 5), protein: display(protein, step: 1),
                              calorieFraction: calGoal.flatMap { $0 > 0 ? calories / $0 : nil }, proteinFraction: proGoal.map { protein / $0 },
                              dark: dark, calorieGoal: calGoal.map { display($0, step: 5) },
                              proteinGoal: proGoal.map { display($0, step: 1) })
    }
}

enum WatchNutritionRefresh {
    private struct Cached: Codable {
        let generation: Double
        let account: String
        let value: WatchNutrition?
    }
    private static let key = "sunday.watch.remoteNutrition"
    private final class NoRedirect: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
    }

    static func cached(in defaults: UserDefaults?) -> WatchNutrition? {
        guard let record = WatchNutritionRecord.read(from: defaults), let seed = record.nutrition else { return nil }
        if let data = defaults?.data(forKey: key), let remote = try? JSONDecoder().decode(Cached.self, from: data),
           remote.generation == record.generation, remote.account == seed.account { return remote.value }
        return seed
    }

    static func refresh(in defaults: UserDefaults?, origin: URL?, access: (String) -> String? = WatchNutritionAccess.read) async {
        guard let defaults, let record = WatchNutritionRecord.read(from: defaults), let seed = record.nutrition,
              let token = access(seed.account), let origin,
              let url = URL(string: "/api/watch/nutrition", relativeTo: origin)?.absoluteURL else { return }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForResource = 7
        config.httpShouldSetCookies = false
        config.urlCredentialStorage = nil
        let session = URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        guard let (bytes, response) = try? await session.data(for: request), let http = response as? HTTPURLResponse else { return }
        let value: WatchNutrition?
        if http.statusCode == 401 { value = nil }
        else if http.statusCode == 200, let summary = try? JSONDecoder().decode(WatchNutritionResponse.self, from: bytes),
                summary.account == seed.account { value = summary.nutrition }
        else { return }
        guard let latest = WatchNutritionRecord.read(from: defaults), latest.generation == record.generation,
              latest.nutrition?.account == seed.account, access(seed.account) == token else { return }
        let result = Cached(generation: record.generation, account: seed.account, value: value)
        if let bytes = try? JSONEncoder().encode(result) { defaults.set(bytes, forKey: key) }
    }
}
