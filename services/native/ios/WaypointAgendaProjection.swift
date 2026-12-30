import Foundation

extension WaypointFields {
    func agendaCalendar() throws -> Calendar {
        let name = try label("timeZone", limit: 80)
        guard let zone = TimeZone(identifier: name) else { throw WaypointProjectionIssue.invalid }
        var calendar = WaypointCalendarPeriod.calendar
        calendar.timeZone = zone
        return calendar
    }

    func civilDay(_ key: String, in calendar: Calendar) throws -> Date {
        guard let text = try day(key),
              let year = Int(text.prefix(4)), let month = Int(text.dropFirst(5).prefix(2)), let day = Int(text.suffix(2)),
              let date = calendar.date(from: DateComponents(year: year, month: month, day: day)),
              calendar.component(.year, from: date) == year, calendar.component(.month, from: date) == month,
              calendar.component(.day, from: date) == day else { throw WaypointProjectionIssue.invalid }
        return calendar.startOfDay(for: date)
    }

    func agendaInstant(_ key: String, homeZone: TimeZone? = nil) throws -> Date {
        let text = try string(key)
        guard text.utf8.count <= 32,
              let parts = text.wholeMatch(of: #/([0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9])(\.[0-9]{1,6})?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])/#),
              parts.3 != "-00:00" else { throw WaypointProjectionIssue.invalid }
        let stamp = String(parts.1) + String(parts.3)
        let formatter = ISO8601DateFormatter()
        formatter.timeZone = homeZone ?? TimeZone(secondsFromGMT: 0)
        guard let base = formatter.date(from: stamp) else { throw WaypointProjectionIssue.invalid }
        let canonical = formatter.string(from: base)
        let zeroOffset = homeZone != nil && canonical.hasSuffix("Z") && stamp == String(canonical.dropLast()) + "+00:00"
        guard stamp == canonical || zeroOffset else { throw WaypointProjectionIssue.invalid }
        return base.addingTimeInterval(parts.2.flatMap { Double($0) } ?? 0)
    }
}
