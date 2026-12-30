import CoreFoundation
import Foundation

enum WaypointProjectionIssue: Error {
    case disconnected, unavailable, unauthorized, unmapped, expired, invalid
}

protocol WaypointProjection: Sendable {
    var expires: Date { get }
}

protocol WaypointWireProjection: WaypointProjection {
    init(_ data: Data, started: Date) throws
}

struct WaypointFields {
    private let fields: [String: Any]

    init(_ data: Data, limit: Int) throws {
        guard data.count <= limit, let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
        else { throw WaypointProjectionIssue.invalid }
        fields = object
    }

    private init(_ object: [String: Any]) {
        fields = object
    }

    func contains(_ key: String) -> Bool { fields[key] != nil }
    func isNull(_ key: String) -> Bool { fields[key] is NSNull }

    func require(_ keys: Set<String>) throws {
        guard Set(fields.keys) == keys else { throw WaypointProjectionIssue.invalid }
    }

    func object(_ key: String) throws -> Self {
        guard let value = fields[key] as? [String: Any] else { throw WaypointProjectionIssue.invalid }
        return Self(value)
    }

    func rows(_ key: String, limit: Int) throws -> [Self] {
        guard let values = fields[key] as? [[String: Any]], values.count <= limit
        else { throw WaypointProjectionIssue.invalid }
        return values.map(Self.init)
    }

    func string(_ key: String) throws -> String {
        guard let value = fields[key] as? String else { throw WaypointProjectionIssue.invalid }
        return value
    }

    func label(_ key: String, limit: Int) throws -> String {
        let value = try string(key)
        guard value.utf16.count <= limit, !value.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              value.range(of: #"[\p{Cc}\x{061c}\x{200e}\x{200f}\x{202a}-\x{202e}\x{2066}-\x{2069}]"#,
                          options: .regularExpression) == nil else { throw WaypointProjectionIssue.invalid }
        return value
    }

    func integer(_ key: String, in bounds: ClosedRange<Int>) throws -> Int {
        guard let value = fields[key] as? NSNumber, CFGetTypeID(value) != CFBooleanGetTypeID(),
              let number = Int(value.stringValue), bounds.contains(number)
        else { throw WaypointProjectionIssue.invalid }
        return number
    }

    func flag(_ key: String) throws -> Bool {
        guard let value = fields[key] as? NSNumber, CFGetTypeID(value) == CFBooleanGetTypeID()
        else { throw WaypointProjectionIssue.invalid }
        return value.boolValue
    }

    func ready(_ keys: Set<String>, status: String = "status") throws {
        let value = try string(status)
        if value == "ready" { return }
        try require(keys.union([status]))
        switch value {
        case "disconnected": throw WaypointProjectionIssue.disconnected
        case "unavailable": throw WaypointProjectionIssue.unavailable
        case "unauthorized" where fields["kind"] as? String == "waypoint.my-habits":
            throw WaypointProjectionIssue.unauthorized
        case "unmapped" where fields["kind"] as? String == "waypoint.my-habits":
            throw WaypointProjectionIssue.unmapped
        default: throw WaypointProjectionIssue.invalid
        }
    }

    func day(_ key: String) throws -> String? {
        if isNull(key) { return nil }
        let value = try string(key)
        guard value.utf8.count == 10, !value.hasPrefix("0000-"),
              let date = try? Date.ISO8601FormatStyle().year().month().day().parse(value),
              date.formatted(.iso8601.year().month().day()) == value
        else { throw WaypointProjectionIssue.invalid }
        return value
    }

    func endOfDay(containing now: Date) throws -> Date {
        let name = try label("timeZone", limit: 100)
        guard let zone = TimeZone(identifier: name), let day = try day("day")
        else { throw WaypointProjectionIssue.invalid }
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = zone
        let format = Date.ISO8601FormatStyle(timeZone: zone).year().month().day()
        guard now.formatted(format) == day, let end = calendar.dateInterval(of: .day, for: now)?.end, end > .now
        else { throw WaypointProjectionIssue.expired }
        return end
    }

    func observation(started: Date) throws -> (date: Date, expires: Date) {
        let value = try string("observedAt")
        let ttl = try integer("expiresInMs", in: 1...60_000)
        guard value.utf8.count <= 27,
              value.range(of: #"^[0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](\.[0-9]{1,6})?Z\z"#,
                          options: .regularExpression) != nil,
              let date = try? Date.ISO8601FormatStyle(includingFractionalSeconds: value.contains(".")).parse(value),
              date.formatted(.iso8601.year().month().day()) == String(value.prefix(10)),
              date <= .now else { throw WaypointProjectionIssue.invalid }
        let expires = min(date.addingTimeInterval(60), started.addingTimeInterval(Double(ttl) / 1_000))
        guard expires > .now else { throw WaypointProjectionIssue.expired }
        return (date, expires)
    }
}
