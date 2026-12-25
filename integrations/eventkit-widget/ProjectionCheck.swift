import Foundation

/// Standalone fictional verifier, never instantiates EKEventStore or sees Apple data.
@main
@MainActor
struct ProjectionCheck {
    static let formatter = ISO8601DateFormatter()
    static let zone = TimeZone(identifier: "Europe/Moscow")!
    static let now = formatter.date(from: "2026-12-24T21:30:00Z")! // Dec 25 local.
    static let scope = SelectedReminderScope(listIdentifiers: ["fiction-a", "fiction-b"],
                                            confirmedFlatAtomicSchedule: true)
    static let today = DateComponents(year: 2026, month: 12, day: 25)
    static let yesterday = DateComponents(year: 2026, month: 12, day: 24)
    static let tomorrow = DateComponents(year: 2026, month: 12, day: 26)
    static var checks = 0

    static func row(_ id: String, _ list: String = "fiction-a", _ due: DateComponents? = today,
                    _ completed: Bool = false, at: Date? = nil, recurring: Bool = false) -> LocalReminderRow {
        LocalReminderRow(identifier: id, listIdentifier: list, due: due,
                         completed: completed, completedAt: at, recurring: recurring)
    }
    static func project(_ rows: [LocalReminderRow]?, _ chosen: SelectedReminderScope = scope,
                        _ resolved: Set<String> = scope.listIdentifiers,
                        start: Date = now, observed: Date = now, finalZone: TimeZone = zone) -> LocalReminderDay {
        ReminderDayProjection.project(scope: chosen, resolvedListIDs: resolved, rows: rows,
            startedAt: start, observedAt: observed, timeZone: zone, finalTimeZone: finalZone)
    }
    static func check(_ label: String, _ condition: @autoclosure () -> Bool) {
        guard condition() else { fatalError("Fictional projection failed: \(label)") }
        checks += 1
    }
    static func main() {
        let partial = project([row("a", "fiction-a", today, true), row("b", "fiction-b"),
                               row("other-day", "fiction-a", yesterday, true), row("undated", "fiction-b", nil)])
        check("local date", partial.date == "2026-12-25" && partial.timezone == "Europe/Moscow")
        check("counts scoped current day only", partial.scheduledTotal == 2 && partial.done == 1 && partial.state == .in_progress)
        check("history always unknown", partial.streakDays == nil)
        let done = project([row("a", "fiction-a", today, true, at: now.addingTimeInterval(-3600))])
        check("early completion of today due counts", done.state == .complete && done.done == 1 && done.scheduledTotal == 1)
        let none = project([row("a"), row("b")]); check("not started", none.state == .not_started && none.done == 0 && none.scheduledTotal == 2)
        let empty = project([]); check("verified empty != completed", empty.availability == .ready && empty.scheduledTotal == 0 && empty.done == 0 && empty.state == .unknown)
        check("tomorrow absent", project([row("a", "fiction-a", tomorrow)]).scheduledTotal == 0)
        check("failed fetch", project(nil) == .unavailable)
        check("no chosen lists", project([], SelectedReminderScope(listIdentifiers: [], confirmedFlatAtomicSchedule: true), []) == .unavailable)
        check("flat schedule not confirmed", project([], SelectedReminderScope(listIdentifiers: scope.listIdentifiers, confirmedFlatAtomicSchedule: false)) == .unavailable)
        check("selected list missing", project([], scope, ["fiction-a"]) == .unavailable)
        check("unexpected list", project([row("a", "other-list")]) == .unavailable)
        check("duplicate IDs rejected", project([row("a"), row("a", "fiction-b")]) == .unavailable)
        check("recurring rows fail closed", project([row("a", "fiction-a", tomorrow, recurring: true)]) == .unavailable)
        check("completion contradictory", project([row("a", "fiction-a", today, false, at: now)]) == .unavailable)
        check("completion future", project([row("a", "fiction-a", today, true, at: now.addingTimeInterval(1))]) == .unavailable)
        check("per list max", project((0..<201).map { row("row\($0)", "fiction-a", nil) }) == .unavailable)
        check("global max", project((0..<4097).map { row("row\($0)", "fiction-a", nil) }) == .unavailable)
        check("older observation", project([], start: now.addingTimeInterval(-900)) == .stale)
        check("day crossed", project([], start: now.addingTimeInterval(-3600)) == .stale)
        check("timezone changed", project([], finalZone: .gmt) == .stale)
        check("reversed timestamps", project([], start: now.addingTimeInterval(1)) == .unavailable)
        check("calendar rejects invalid days", project([row("bad", "fiction-a", DateComponents(year: 2026, month: 2, day: 30))]) == .unavailable)
        var timedUTC = DateComponents(year: 2026, month: 12, day: 24, hour: 21, minute: 5)
        timedUTC.timeZone = .gmt
        check("timed absolute due crosses local midnight", project([row("timed", "fiction-a", timedUTC)]).scheduledTotal == 1)
        var dateOnlyUTC = yesterday; dateOnlyUTC.timeZone = .gmt
        check("day-only due retains due-date components", project([row("all-day", "fiction-a", dateOnlyUTC)]).scheduledTotal == 0)
        let floating = DateComponents(year: 2026, month: 12, day: 25, hour: 12)
        check("floating timed due uses selected local zone", project([row("floating", "fiction-a", floating)]).scheduledTotal == 1)
        var dst = DateComponents(year: 2026, month: 3, day: 8, hour: 2, minute: 30)
        dst.timeZone = TimeZone(identifier: "America/New_York")!
        check("nonexistent DST wall-clock due fails closed", project([row("dst-gap", "fiction-a", dst)]) == .unavailable)
        check("undated-only schedule not fabricated", project([row("undated", "fiction-b", nil)]).state == .unknown)
        print("\(checks) fictional EventKit day-projection checks passed; no actual reminder or history read.")
    }
}
