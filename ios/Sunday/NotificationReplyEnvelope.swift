import CryptoKit
import Foundation

enum NotificationReplyEnvelope {
    static func turn(box: String, session: String, device: String, account: String, id: String) -> [String: Any]? {
        let material = HMAC<SHA256>.authenticationCode(for: Data(("sunday/chat-reply/v1/" + device).utf8),
                                                       using: SymmetricKey(data: Data(session.utf8)))
        guard let data = Data(base64Encoded: box), let sealed = try? AES.GCM.SealedBox(combined: data),
              let plaintext = try? AES.GCM.open(sealed, using: SymmetricKey(data: material)),
              let result = try? JSONSerialization.jsonObject(with: plaintext) as? [String: Any],
              result["account"] as? String == account, let turn = result["turn"] as? [String: Any],
              turn["id"] as? String == id, turn["status"] as? String == "complete",
              let reply = turn["assistant"] as? String, !reply.isEmpty else { return nil }
        return turn
    }
}
