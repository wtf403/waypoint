import SwiftUI
import StrandDesign

enum WaypointSection: String, CaseIterable {
    case home = "today"
    case goals
    case reminders = "tasks"
    case calendar, memory, health, learning

    var label: Text {
        switch self {
        case .home: return Text("Home", tableName: "Waypoint")
        case .goals: return Text("Goals", tableName: "Waypoint")
        case .reminders: return Text("Reminders", tableName: "Waypoint")
        case .calendar: return Text("Calendar")
        case .memory: return Text("Memory", tableName: "Waypoint")
        case .health: return Text("Health")
        case .learning: return Text("Learning", tableName: "Waypoint")
        }
    }

    #if os(macOS)
    static func destination(for url: URL) -> Self? {
        allCases.first { url.absoluteString == "waypoint-tab:\($0.rawValue)" }
    }
    #endif
}
