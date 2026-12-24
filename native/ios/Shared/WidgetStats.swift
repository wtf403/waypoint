import Foundation

/// Shared local-only wire format. No credentials, names, titles or history.
struct WidgetStats: Codable, Equatable, Sendable {
    let schemaVersion: Int
    let kind: String
    let availability: String
    let observed_at: String?
    let date: String?
    let timezone: String?
    let scheduled_total: Int?
    let done: Int?
    let streak_days: Int?
    let state: String
    let synthetic: Bool

    static let unavailable = WidgetStats(schemaVersion: 1, kind: "waypoint.widget-stats", availability: "unavailable", observed_at: nil, date: nil, timezone: nil, scheduled_total: nil, done: nil, streak_days: nil, state: "unknown", synthetic: false)
    static let sample = WidgetStats(schemaVersion: 1, kind: "waypoint.widget-stats", availability: "ready", observed_at: nil, date: nil, timezone: nil, scheduled_total: 16, done: 10, streak_days: 372, state: "in_progress", synthetic: true)

    var countKnown: Bool { availability == "ready" && (scheduled_total ?? 0) > 0 && done != nil }
    var streakText: String { availability == "ready" ? (streak_days.map(String.init) ?? "—") : "—" }
    var progressText: String { countKnown ? "\(done!)/\(scheduled_total!)" : "—/—" }
    var fraction: Double { countKnown ? Double(done!) / Double(scheduled_total!) : 0 }
    var phrase: String {
        guard availability == "ready" else { return "Not connected" }
        if scheduled_total == 0 { return "Rest day" }
        switch state {
        case "complete": return "Day complete!"
        case "in_progress": return "Keep moving!"
        case "not_started": return "First light"
        default: return "Keep it steady"
        }
    }
    var assetID: String {
        guard availability == "ready" else { return "data-unavailable" }
        if scheduled_total == 0 { return "planned-rest" }
        switch state {
        case "complete": return "golden-burst"
        case "in_progress": return "keep-moving"
        case "not_started": return "first-light"
        default: return "data-unavailable"
        }
    }
    var accessibilityValue: String {
        let samplePrefix = synthetic ? "Fictional preview. " : ""
        return "\(samplePrefix)\(streakText) day streak. Today's progress: \(progressText). \(phrase)."
    }
}

struct SnapshotRead {
    let stats: WidgetStats
    let expires: Date?
}

enum WidgetStore {
    static let filename = "waypoint-widget-stats-v1.json"
    static let freshness: TimeInterval = 900
    static var directory: URL? {
        guard let group = Bundle.main.object(forInfoDictionaryKey: "WaypointAppGroup") as? String,
              group.hasPrefix("group."), group.count > 6 else { return nil }
        return FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: group)
    }
    static func read(now: Date = .now) -> SnapshotRead {
        let missing = SnapshotRead(stats: .unavailable, expires: nil)
        guard let directory, let file = try? FileHandle(forReadingFrom: directory.appendingPathComponent(filename)) else { return missing }
        defer { try? file.close() }
        guard let bytes = try? file.read(upToCount: 4097), bytes.count <= 4096,
              let stats = try? JSONDecoder().decode(WidgetStats.self, from: bytes) else { return missing }
        return validate(stats, now: now)
    }
    static func validate(_ stats: WidgetStats, now: Date) -> SnapshotRead {
        let missing = SnapshotRead(stats: .unavailable, expires: nil)
        guard stats.schemaVersion == 1, stats.kind == "waypoint.widget-stats", stats.availability == "ready", !stats.synthetic,
              let observed = stats.observed_at, observed.hasSuffix("Z"), let zoneID=stats.timezone,
              let zone = TimeZone(identifier: zoneID), zone.identifier == TimeZone.current.identifier,
              let date=stats.date,
              let total=stats.scheduled_total, let done=stats.done, total >= 0, total <= 4096, done >= 0, done <= total,
              (stats.streak_days ?? 0) >= 0 else { return missing }
        let basic = ISO8601DateFormatter(); basic.formatOptions = [.withInternetDateTime]
        let fractional = ISO8601DateFormatter(); fractional.formatOptions = [.withInternetDateTime,.withFractionalSeconds]
        guard let asOf = fractional.date(from: observed) ?? basic.date(from: observed), asOf <= now,
              now.timeIntervalSince(asOf) < freshness else { return missing }
        var calendar=Calendar(identifier:.gregorian); calendar.timeZone=zone
        let format=DateFormatter();format.calendar=calendar;format.locale=Locale(identifier:"en_US_POSIX");format.timeZone=zone;format.dateFormat="yyyy-MM-dd"
        guard date==format.string(from:now),date==format.string(from:asOf),
              let midnight=calendar.date(byAdding:.day,value:1,to:calendar.startOfDay(for:now)) else { return missing }
        let expected=total==0 ? "unknown" : done==total ? "complete" : done==0 ? "not_started" : "in_progress"
        guard stats.state==expected else { return missing }
        return SnapshotRead(stats:stats,expires:min(asOf.addingTimeInterval(freshness),midnight))
    }
    /// A future explicitly authorized local producer may publish only a validated real aggregate.
    /// No producer is connected in this unsigned build.
    static func publish(_ stats: WidgetStats, now: Date = .now) throws {
        guard let directory, validate(stats, now: now).expires != nil else { throw CocoaError(.fileWriteNoPermission) }
        let data=try JSONEncoder().encode(stats)
        guard data.count<=4096 else { throw CocoaError(.fileWriteOutOfSpace) }
        try data.write(to:directory.appendingPathComponent(filename),options:[.atomic,.completeFileProtection])
    }
}

enum WaypointLinks {
    static let companion = URL(string:"waypoint-preview://widget")!
    // Official OpenAI MCP Extensions plugin entrypoint URL; never fabricate plugin IDs.
    static var chatGPT: URL? {
        guard let raw=Bundle.main.object(forInfoDictionaryKey:"WaypointChatGPTPluginID") as? String,
              raw.range(of:"^plugin_[A-Za-z0-9_]{1,120}$",options:.regularExpression) != nil else { return nil }
        return URL(string:"chatgpt://plugins/\(raw)/app/life_os.open")
    }
    static var widgetDestination: URL { chatGPT ?? companion }
}
