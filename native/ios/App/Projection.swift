import Foundation

enum ObservationState: String, Codable { case complete, pending, unknown }
enum SnapshotState: String, Codable { case ready, stale, unavailable }
struct Habit: Codable { let id: UUID; let title: String }
struct Occurrence: Codable {
    let habitID: UUID
    let date: String  // YYYY-MM-DD, explicit local due day
    let slot: String  // immutable application-owned slot identifier
    let state: ObservationState
}
struct Today: Codable { let date: String; let done: Int; let total: Int }
struct HabitSummary: Codable {
    let id: UUID; let title: String; let streak: Int?; let status: String
}
struct ScheduleRow: Codable {
    let id: String; let title: String; let start: Date; let end: Date; let allDay: Bool
}
struct Snapshot: Encodable {
    let schemaVersion = 1
    let asOf: Date
    let timezone: String
    let status: SnapshotState
    let today: Today?
    let streakDays: Int?
    let habits: [HabitSummary]
    let schedule: [ScheduleRow]
    enum CodingKeys: String, CodingKey { case schemaVersion, asOf, timezone, status, today, streakDays, habits, schedule }
    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy:CodingKeys.self)
        try c.encode(schemaVersion,forKey:.schemaVersion)
        try c.encode(asOf,forKey:.asOf)
        try c.encode(timezone,forKey:.timezone)
        try c.encode(status,forKey:.status)
        try c.encode(today,forKey:.today)
        try c.encode(streakDays,forKey:.streakDays)
        try c.encode(habits,forKey:.habits)
        try c.encode(schedule,forKey:.schedule)
    }
}
enum Projection {
    static func localDay(_ date: Date, zone: TimeZone) -> String {
        var calendar = Calendar(identifier: .gregorian); calendar.timeZone = zone
        let c = calendar.dateComponents([.year,.month,.day], from: date)
        return String(format: "%04d-%02d-%02d", c.year!, c.month!, c.day!)
    }
    static func validDay(_ value: String, zone: TimeZone) -> Bool {
        let parts = value.split(separator: "-", omittingEmptySubsequences: false)
        guard parts.count == 3, parts[0].count == 4, parts[1].count == 2, parts[2].count == 2,
              let y = Int(parts[0]), let m = Int(parts[1]), let d = Int(parts[2]), (1...9999).contains(y) else { return false }
        var calendar = Calendar(identifier: .gregorian); calendar.timeZone = zone
        guard let date = calendar.date(from: DateComponents(year:y, month:m, day:d, hour:12)) else { return false }
        return localDay(date, zone:zone) == value
    }
    static func make(habits: [Habit], occurrences: [Occurrence], schedule: [ScheduleRow],
                     timezone: String, asOf: Date, now: Date, planComplete: Bool,
                     historyComplete: Bool, maxAge: TimeInterval = 900) -> Snapshot {
        func unavailable(_ status: SnapshotState) -> Snapshot {
            Snapshot(asOf:asOf, timezone:timezone, status:status, today:nil, streakDays:nil, habits:[], schedule:[])
        }
        guard let zone = TimeZone(identifier:timezone), maxAge > 0, asOf <= now,
              habits.count <= 64, occurrences.count <= 4096, schedule.count <= 128,
              planComplete, habits.allSatisfy({ !$0.title.isEmpty && $0.title.utf8.count <= 256 }),
              schedule.allSatisfy({ $0.start <= $0.end && $0.title.utf8.count <= 256 && $0.id.utf8.count <= 1024 })
        else { return unavailable(.unavailable) }
        guard now.timeIntervalSince(asOf) <= maxAge,
              localDay(now,zone:zone) == localDay(asOf,zone:zone) else { return unavailable(.stale) }
        let day = localDay(now,zone:zone)
        let ids = Set(habits.map(\.id))
        guard ids.count == habits.count, Set(schedule.map(\.id)).count == schedule.count else { return unavailable(.unavailable) }
        var seen = Set<String>()
        for o in occurrences {
            guard ids.contains(o.habitID), validDay(o.date,zone:zone), o.date <= day,
                  !o.slot.isEmpty, o.slot.utf8.count <= 64,
                  seen.insert(o.habitID.uuidString + "|" + o.date + "|" + o.slot).inserted
            else { return unavailable(.unavailable) }
        }
        let current = occurrences.filter { $0.date == day }
        guard !current.contains(where: { $0.state == .unknown }) else { return unavailable(.unavailable) }
        // Consecutive scheduled days; off-days do not break a streak. Today still
        // in progress is not a failed day. Unknown past evidence makes streak unknown.
        func streak(_ rows: [Occurrence]) -> Int? {
            let byDay = Dictionary(grouping: rows, by: \.date)
            var n = 0
            for date in byDay.keys.sorted(by: >) {
                let states = byDay[date]!.map(\.state)
                if states.contains(.unknown) { return nil }
                if states.allSatisfy({ $0 == .complete }) { n += 1 }
                else if date == day { continue }
                else { return n }
            }
            return historyComplete ? n : nil
        }
        let summaries = habits.map { h in
            let rows = occurrences.filter { $0.habitID == h.id }
            let planned = rows.filter { $0.date == day }
            let status = planned.isEmpty ? "not-scheduled" : planned.allSatisfy { $0.state == .complete } ? "complete" : "pending"
            return HabitSummary(id:h.id,title:h.title,streak:streak(rows),status:status)
        }
        return Snapshot(asOf:asOf,timezone:timezone,status:.ready,
                        today:Today(date:day,done:current.filter{$0.state == .complete}.count,total:current.count),
                        streakDays:streak(occurrences),habits:summaries,schedule:schedule)
    }
}
