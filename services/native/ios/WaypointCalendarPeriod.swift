import Foundation

enum WaypointCalendarPeriod: String, CaseIterable {
    case month, week, day

    static var calendar: Calendar {
        var calendar = Calendar(identifier: .gregorian)
        calendar.locale = .autoupdatingCurrent
        calendar.timeZone = .autoupdatingCurrent
        calendar.firstWeekday = 2
        return calendar
    }

    func step(_ direction: Int, from date: Date, calendar: Calendar) -> Date {
        let unit: Calendar.Component
        switch self {
        case .month: unit = .month
        case .week: unit = .weekOfYear
        case .day: unit = .day
        }
        return calendar.date(byAdding: unit, value: direction, to: date) ?? date
    }

    func dates(containing date: Date, calendar: Calendar) -> [Date] {
        guard self != .day,
              let interval = calendar.dateInterval(of: self == .month ? .month : .weekOfYear, for: date),
              let start = calendar.dateInterval(of: .weekOfYear, for: interval.start)?.start,
              let last = calendar.date(byAdding: .day, value: -1, to: interval.end),
              let end = calendar.dateInterval(of: .weekOfYear, for: last)?.end,
              let count = calendar.dateComponents([.day], from: start, to: end).day else { return [] }
        return (0..<count).compactMap { calendar.date(byAdding: .day, value: $0, to: start) }
    }
}
