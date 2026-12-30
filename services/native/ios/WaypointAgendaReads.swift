import SwiftUI

struct WaypointAgendaReads: EnvironmentKey, Sendable {
    static let defaultValue = Self()
    var reminders: WaypointSelectedRead<WaypointRemindersProjection>?
    var calendar: WaypointSelectedRead<WaypointCalendarProjection>?
}

extension EnvironmentValues {
    var waypointAgendaReads: WaypointAgendaReads {
        get {
            #if WAYPOINT_CONNECTED
            self[WaypointAgendaReads.self]
            #else
            WaypointAgendaReads.defaultValue
            #endif
        }
        set { self[WaypointAgendaReads.self] = newValue }
    }
}
