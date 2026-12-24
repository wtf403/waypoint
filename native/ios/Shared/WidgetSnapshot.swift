import Foundation

// Minimal local aggregate only. App Group is deliberately not provisioned.
struct WidgetSnapshot: Codable {
    let schemaVersion: Int
    let asOf: Date
    let timezone: String
    let date: String
    let done: Int
    let total: Int
    let streakDays: Int?
    static var groupDirectory: URL? {
        guard let id = Bundle.main.object(forInfoDictionaryKey: "WaypointAppGroup") as? String,
              !id.isEmpty else { return nil }
        return FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: id)
    }
    static func summary(from directory: URL?, now: Date = .now) -> StreakSummary {
        guard let directory,
              let bytes = try? Data(contentsOf: directory.appendingPathComponent("waypoint-widget-v1.json")), bytes.count <= 4096,
              let value = try? JSONDecoder().decode(Self.self, from: bytes),
              value.schemaVersion == 1, value.asOf <= now, now.timeIntervalSince(value.asOf) <= 900,
              value.timezone == TimeZone.current.identifier, value.done >= 0, value.total >= value.done,
              (value.streakDays ?? 0) >= 0 else { return .disconnected }
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.calendar = Calendar(identifier: .gregorian); f.timeZone = .current; f.dateFormat = "yyyy-MM-dd"
        guard value.date == f.string(from: now), value.date == f.string(from: value.asOf) else { return .disconnected }
        return StreakSummary(completed: value.done, total: value.total, streakDays: value.streakDays, demo: false)
    }
}
