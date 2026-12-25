import Foundation

/// Local UI's explicit, immutable opt-in. Never populate this from a remote
/// request, downloaded list name, or a guessed default calendar identifier.
struct SelectedReminderScope: Sendable {
    let listIdentifiers: Set<String>
    // EventKit does not expose a documented Reminders subtask parent relation
    // or an authoritative recurring-occurrence ledger. Until those are verified,
    // the owner must explicitly designate flat, non-repeating, atomic lists
    // as the complete schedule for this pilot. This is not app-wide permission.
    let confirmedFlatAtomicSchedule: Bool

    var valid: Bool {
        confirmedFlatAtomicSchedule && !listIdentifiers.isEmpty &&
        listIdentifiers.count <= 64 && listIdentifiers.allSatisfy {
            !$0.isEmpty && $0.utf8.count <= 1024
        }
    }
}

/// Minimum record needed by the reducer. Never log or serialize these rows.
struct LocalReminderRow: Sendable {
    let identifier: String
    let listIdentifier: String
    let due: DateComponents?
    let completed: Bool
    let completedAt: Date?
    let recurring: Bool
}

/// A candidate for the native app, not an accepted server snapshot, fixture
/// transport, or proof of iCloud synchronization. Streak is always unknown.
struct LocalReminderDay: Equatable, Sendable {
    enum Availability: String, Sendable { case ready, unavailable, stale }
    enum State: String, Sendable { case unknown, not_started, in_progress, complete }
    let availability: Availability
    let observedAt: Date?
    let date: String?
    let timezone: String?
    let scheduledTotal: Int?
    let done: Int?
    let streakDays: Int? = nil
    let state: State

    static let unavailable = Self(availability: .unavailable, observedAt: nil,
        date: nil, timezone: nil, scheduledTotal: nil, done: nil, state: .unknown)
    static let stale = Self(availability: .stale, observedAt: nil,
        date: nil, timezone: nil, scheduledTotal: nil, done: nil, state: .unknown)
}

enum ReminderDayProjection {
    static let maxRows = 4096
    static let freshness: TimeInterval = 900

    /// Use a fixed Gregorian local day, not the user's display calendar or UTC midnight.
    static func day(_ date: Date, zone: TimeZone) -> String {
        var gregorian = Calendar(identifier: .gregorian)
        gregorian.timeZone = zone
        let dc = gregorian.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", locale: Locale(identifier: "en_US_POSIX"),
                      dc.year!, dc.month!, dc.day!)
    }

    /// The documented due date calendar is Gregorian. Day-only reminders retain
    /// their date components, independent of midnight offsets. Timed reminders
    /// are resolved in their specified timezone (or the selected local timezone
    /// for a floating due date) and compared in the selected local timezone.
    /// Reject malformed date components rather than letting Calendar normalize them.
    private static func dueDay(_ due: DateComponents, zone: TimeZone) -> String? {
        guard due.calendar == nil || due.calendar?.identifier == .gregorian,
              let year = due.year, (1...9999).contains(year),
              let month = due.month, (1...12).contains(month),
              let date = due.day, (1...31).contains(date),
              due.era == nil || due.era == 1,
              due.isLeapMonth != true else { return nil }
        // Calendar components from other representations must not silently
        // participate in date normalization.
        guard due.weekday == nil, due.weekdayOrdinal == nil, due.weekOfYear == nil,
              due.weekOfMonth == nil, due.yearForWeekOfYear == nil,
              due.quarter == nil else { return nil }
        var cal = Calendar(identifier: .gregorian)
        let timed = due.hour != nil || due.minute != nil || due.second != nil || due.nanosecond != nil
        cal.timeZone = timed ? (due.timeZone ?? zone) : zone
        if timed && due.hour == nil { return nil }
        let hour = due.hour ?? 12
        let minute = due.minute ?? 0
        let second = due.second ?? 0
        guard (0...23).contains(hour), (0...59).contains(minute),
              (0...59).contains(second), due.nanosecond == nil || due.nanosecond == 0 else { return nil }
        let dc = DateComponents(year: year, month: month, day: date, hour: hour,
                                minute: minute, second: second)
        guard let instant = cal.date(from: dc) else { return nil }
        let actual = cal.dateComponents([.year, .month, .day, .hour, .minute, .second], from: instant)
        guard actual.year == year, actual.month == month, actual.day == date,
              actual.hour == hour, actual.minute == minute, actual.second == second else { return nil }
        if !timed {
            return String(format: "%04d-%02d-%02d", locale: Locale(identifier: "en_US_POSIX"), year, month, date)
        }
        // During a repeated DST wall-clock interval, the two possible instants
        // can differ in local due day when converted to a different timezone.
        // Require both interpretations to resolve to the same selected day.
        let base = cal.startOfDay(for: instant).addingTimeInterval(-1)
        let first = cal.nextDate(after: base, matching: dc, matchingPolicy: .strict,
                                 repeatedTimePolicy: .first)
        let last = cal.nextDate(after: base, matching: dc, matchingPolicy: .strict,
                                repeatedTimePolicy: .last)
        guard let first, let last, day(first, zone: zone) == day(last, zone: zone) else { return nil }
        return day(instant, zone: zone)
    }

    /// A complete selected-list read is required; nil means fetch unavailable.
    /// All input from this seam is either local EventKit data or explicit
    /// synthetic tests. The result isn't a trusted runtime/server source marker.
    static func project(scope: SelectedReminderScope, resolvedListIDs: Set<String>,
                        rows: [LocalReminderRow]?, startedAt: Date, observedAt: Date,
                        timeZone: TimeZone, finalTimeZone: TimeZone) -> LocalReminderDay {
        guard scope.valid, resolvedListIDs == scope.listIdentifiers,
              let rows, rows.count <= maxRows, observedAt >= startedAt else { return .unavailable }
        let localDay = day(observedAt, zone: timeZone)
        guard timeZone.identifier == finalTimeZone.identifier,
              day(startedAt, zone: timeZone) == localDay,
              observedAt.timeIntervalSince(startedAt) < freshness else { return .stale }
        var seen = Set<String>()
        var perList = [String: Int]()
        var done = 0, total = 0
        for row in rows {
            guard scope.listIdentifiers.contains(row.listIdentifier),
                  !row.identifier.isEmpty, row.identifier.utf8.count <= 1024,
                  seen.insert(row.identifier).inserted, !row.recurring else { return .unavailable }
            perList[row.listIdentifier, default: 0] += 1
            guard perList[row.listIdentifier, default: 0] <= 200 else { return .unavailable }
            if let completedAt = row.completedAt {
                guard row.completed, completedAt <= observedAt else { return .unavailable }
            }
            guard let due = row.due else { continue } // Undated is not scheduled today.
            guard let scheduledDay = dueDay(due, zone: timeZone) else { return .unavailable }
            if scheduledDay == localDay {
                total += 1
                // EventKit also permits isCompleted=true without completionDate.
                if row.completed { done += 1 }
            }
        }
        let state: LocalReminderDay.State = total == 0 ? .unknown :
            done == total ? .complete : done == 0 ? .not_started : .in_progress
        return LocalReminderDay(availability: .ready, observedAt: observedAt,
            date: localDay, timezone: timeZone.identifier, scheduledTotal: total,
            done: done, state: state)
    }
}
