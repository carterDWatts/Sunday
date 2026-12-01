import Foundation
import WatchConnectivity
import CryptoKit

enum WatchTransport {
    static func pack<T: Encodable>(_ value: T) throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = .sortedKeys
        return try (encoder.encode(value) as NSData).compressed(using: .lzfse) as Data
    }

    static func unpack<T: Decodable>(_ type: T.Type, _ bytes: Data) throws -> T {
        let data = try (bytes as NSData).decompressed(using: .lzfse) as Data
        return try JSONDecoder().decode(type, from: data)
    }

    // Application context coalesces offline updates. The interactive path delivers the same
    // revision immediately. Large catalogs and unusually large templates use file transfer.
    static func publish(_ bytes: Data, key: String, session: WCSession, fallback: [String: Any] = [:]) throws {
        guard session.activationState == .activated else { return }
        var packet = fallback
        if bytes.count <= 48_000 {
            packet[key] = bytes
        } else {
            let name = "sunday-sync-" + SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
            let url = FileManager.default.temporaryDirectory.appendingPathComponent(name)
            if !session.outstandingFileTransfers.contains(where: { $0.file.fileURL == url }) {
                try bytes.write(to: url, options: .atomic)
                session.transferFile(url, metadata: ["packet": key])
            }
        }
        if !packet.isEmpty {
            try session.updateApplicationContext(packet)
            if session.isReachable { session.sendMessage(packet, replyHandler: nil) }
        }
    }

    static func remove(_ transfer: WCSessionFileTransfer) {
        if transfer.file.fileURL.lastPathComponent.hasPrefix("sunday-sync-") {
            try? FileManager.default.removeItem(at: transfer.file.fileURL)
        }
    }
}
