import Foundation

struct WaypointCalendarProjection: WaypointWireProjection {
    struct Event: Identifiable, Sendable {
        let id: String
        let title: String
        let allDay: Bool
        let start: Date
        let end: Date

        init(_ fields: WaypointFields, calendar: Calendar) throws {
            try fields.require(["id", "kind", "recurrenceId", "key", "title", "allDay", "start", "end", "startHome", "endHome"])
            let number = try fields.integer("id", in: 1...9_007_199_254_740_991)
            let occurrence = fields.isNull("recurrenceId") ? nil : try fields.string("recurrenceId")
            if let occurrence, occurrence.wholeMatch(of: #/[0-9a-f]{64}/#) == nil {
                throw WaypointProjectionIssue.invalid
            }
            let instance = occurrence.map { "\"\($0)\"" } ?? "null"
            id = try fields.string("key")
            guard try fields.string("kind") == "event",
                  id == "[\"event\",\(number),\(instance)]" else { throw WaypointProjectionIssue.invalid }
            title = try fields.label("title", limit: 256)
            allDay = try fields.flag("allDay")
            if allDay {
                start = try fields.civilDay("start", in: calendar)
                end = try fields.civilDay("end", in: calendar)
                guard start < end, try fields.string("start") == fields.string("startHome"),
                      try fields.string("end") == fields.string("endHome") else { throw WaypointProjectionIssue.invalid }
            } else {
                start = try fields.agendaInstant("start")
                end = try fields.agendaInstant("end")
                guard end >= start, try fields.agendaInstant("startHome", homeZone: calendar.timeZone) == start,
                      try fields.agendaInstant("endHome", homeZone: calendar.timeZone) == end else {
                    throw WaypointProjectionIssue.invalid
                }
            }
        }

        func intersects(_ range: Range<Date>) -> Bool {
            start == end ? range.contains(start) : start < range.upperBound && end > range.lowerBound
        }
    }

    let calendar: Calendar
    let truncated: Bool
    let expires: Date
    private let window: Range<Date>
    private let events: [Event]

    init(_ data: Data, started: Date) throws {
        let fields = try WaypointFields(data, limit: 262_144)
        guard try fields.string("view") == "calendar" else { throw WaypointProjectionIssue.invalid }
        try fields.ready(["view"])
        try fields.require(["status", "schemaVersion", "view", "day", "timeZone", "data"])
        let home = try fields.agendaCalendar()
        let first = try fields.civilDay("day", in: home)
        guard try fields.integer("schemaVersion", in: 1...1) == 1,
              started <= .now, first == home.startOfDay(for: started),
              let end = home.date(byAdding: .day, value: 7, to: first) else {
            throw WaypointProjectionIssue.invalid
        }
        expires = try min(started.addingTimeInterval(300), fields.endOfDay(containing: started))
        guard expires > .now else { throw WaypointProjectionIssue.expired }
        let batch = try fields.object("data")
        try batch.require(["items", "truncated"])
        let rows = try batch.rows("items", limit: 30).map { try Event($0, calendar: home) }
        truncated = try batch.flag("truncated")
        guard !truncated || rows.count == 30, Set(rows.map(\.id)).count == rows.count,
              rows.allSatisfy({ $0.intersects(first..<end) }) else { throw WaypointProjectionIssue.invalid }
        calendar = home
        window = first..<end
        events = rows.sorted { left, right in
            if left.allDay != right.allDay { return left.allDay }
            return left.start != right.start ? left.start < right.start : left.id < right.id
        }
    }

    func events(on date: Date) -> [Event]? {
        guard expires > .now, window.contains(date), let day = calendar.dateInterval(of: .day, for: date) else { return nil }
        return events.filter { $0.intersects(day.start..<day.end) }
    }

    var eventDays: Set<Date> {
        Set((0..<7).compactMap { offset in
            guard let day = calendar.date(byAdding: .day, value: offset, to: window.lowerBound),
                  events(on: day)?.isEmpty == false else { return nil }
            return calendar.startOfDay(for: day)
        })
    }
}
