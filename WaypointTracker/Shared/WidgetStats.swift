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
    static let sample = preview(for:"keep-moving")
    /// Fictional companion-only state, coherent with its selected illustration.
    static func preview(for mood:String)->WidgetStats {
        let done:Int?
        let total:Int?
        let streak:Int?
        let state:String
        let availability:String
        switch mood {
        case "data-unavailable": done=nil;total=nil;streak=nil;state="unknown";availability="unavailable"
        case "planned-rest","off-day-hammock": done=0;total=0;streak=372;state="unknown";availability="ready"
        case "first-light","sleepy-ember","curious-peek": done=0;total=16;streak=372;state="not_started";availability="ready"
        case "streak-restart": done=1;total=16;streak=0;state="in_progress";availability="ready"
        case "first-spark": done=1;total=16;streak=372;state="in_progress";availability="ready"
        case "look-at-you","golden-burst","milestone": done=16;total=16;streak=372;state="complete";availability="ready"
        case "reach-star","last-spark","late-incomplete": done=15;total=16;streak=372;state="in_progress";availability="ready"
        default: done=10;total=16;streak=372;state="in_progress";availability="ready"
        }
        return WidgetStats(schemaVersion:1,kind:"waypoint.widget-stats",availability:availability,observed_at:nil,date:nil,timezone:nil,scheduled_total:total,done:done,streak_days:streak,state:state,synthetic:true)
    }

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
        case "in_progress":
            if done == 1 { return "first-spark" }
            if fraction >= 0.80 { return "reach-star" }
            return "sprint"
        case "not_started":
            // Use only the verified zero-progress state, not an imagined activity.
            return "curious-peek"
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
        guard let directory else { return missing }
        return read(in:directory, now:now)
    }
    static func read(in directory:URL, now:Date) -> SnapshotRead {
        let missing = SnapshotRead(stats: .unavailable, expires: nil)
        guard let file = try? FileHandle(forReadingFrom: directory.appendingPathComponent(filename)) else { return missing }
        defer { try? file.close() }
        guard let bytes = try? file.read(upToCount: 4097), bytes.count <= 4096,
              let stats = try? JSONDecoder().decode(WidgetStats.self, from: bytes) else { return missing }
        return validate(stats, now: now)
    }
    static func validate(_ stats: WidgetStats, now: Date, forDeviceZone: Bool = true) -> SnapshotRead {
        let missing = SnapshotRead(stats: .unavailable, expires: nil)
        guard stats.schemaVersion == 1, stats.kind == "waypoint.widget-stats", stats.availability == "ready", !stats.synthetic,
              let observed = stats.observed_at, observed.hasSuffix("Z"), let zoneID=stats.timezone,
              let zone = TimeZone(identifier: zoneID),
              let date=stats.date,
              let total=stats.scheduled_total, let done=stats.done, total >= 0, total <= 4096, done >= 0, done <= total,
              (0...36500).contains(stats.streak_days ?? 0) else { return missing }
        let basic = ISO8601DateFormatter(); basic.formatOptions = [.withInternetDateTime]
        let fractional = ISO8601DateFormatter(); fractional.formatOptions = [.withInternetDateTime,.withFractionalSeconds]
        guard let asOf = fractional.date(from: observed) ?? basic.date(from: observed), asOf <= now,
              now.timeIntervalSince(asOf) < freshness else { return missing }
        var calendar=Calendar(identifier:.gregorian); calendar.timeZone=zone
        let format=DateFormatter();format.calendar=calendar;format.locale=Locale(identifier:"en_US_POSIX");format.timeZone=zone;format.dateFormat="yyyy-MM-dd"
        guard date==format.string(from:now),date==format.string(from:asOf),
              let midnight=calendar.date(byAdding:.day,value:1,to:calendar.startOfDay(for:now)) else { return missing }
        // Distinct IANA zone names can describe the same calendar day. Strictly preserve
        // today's-date semantics, rather than comparing timezone identifiers.
        var expiry = min(asOf.addingTimeInterval(freshness),midnight)
        if forDeviceZone {
            let deviceZone = TimeZone.current
            calendar.timeZone = deviceZone
            format.calendar = calendar; format.timeZone = deviceZone
            guard date == format.string(from:now), date == format.string(from:asOf),
                  let deviceMidnight = calendar.date(byAdding:.day,value:1,to:calendar.startOfDay(for:now))
            else { return missing }
            expiry = min(expiry,deviceMidnight)
        }
        let expected=total==0 ? "unknown" : done==total ? "complete" : done==0 ? "not_started" : "in_progress"
        guard stats.state==expected else { return missing }
        return SnapshotRead(stats:stats,expires:expiry)
    }
    /// Only explicitly authorized app producers may publish a fresh, validated aggregate.
    static func publish(_ stats: WidgetStats, now: Date = .now) throws {
        guard let directory else { throw CocoaError(.fileWriteNoPermission) }
        try publish(stats, in:directory, now:now)
    }
    static func publish(_ stats:WidgetStats, in directory:URL, now:Date) throws {
        guard validate(stats,now:now).expires != nil else { throw CocoaError(.fileWriteNoPermission) }
        let data=try JSONEncoder().encode(stats)
        guard data.count<=4096 else { throw CocoaError(.fileWriteOutOfSpace) }
        try data.write(to:directory.appendingPathComponent(filename),options:[.atomic,.completeFileProtection])
        let readBack = read(in:directory,now:now)
        guard readBack.expires != nil, readBack.stats == stats else { throw CocoaError(.fileReadCorruptFile) }
    }
}
