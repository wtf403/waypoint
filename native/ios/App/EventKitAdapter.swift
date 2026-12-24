import Foundation
import EventKit

// Exact selections supplied by the owner-facing native application, not an MCP
// model or external input. This prototype never prompts or persists selections.
struct ReminderBinding: Codable {
    let habitID: UUID; let localDay: String; let slot: String
    let listID: String; let localItemID: String; let externalID: String
}
enum ReadFailure: Error { case selectionMissing, permissionMissing, unavailable, tooMany, ambiguous }
@available(macOS 14.0, *)
@MainActor
enum EventKitAdapter {
    static func selectedReminders(_ bindings: [ReminderBinding], allowedListIDs: Set<String>,
                                  zone: TimeZone) throws -> [Occurrence] {
        guard !allowedListIDs.isEmpty, allowedListIDs.count <= 8, bindings.count <= 4096,
              Set(bindings.map(\.localItemID)).count == bindings.count,
              Set(bindings.map { $0.listID + "|" + $0.externalID }).count == bindings.count,
              bindings.allSatisfy({ allowedListIDs.contains($0.listID) && !$0.localItemID.isEmpty &&
                  !$0.externalID.isEmpty && Projection.validDay($0.localDay,zone:zone) })
        else { throw ReadFailure.selectionMissing }
        guard EKEventStore.authorizationStatus(for:.reminder) == .fullAccess else { throw ReadFailure.permissionMissing }
        let store = EKEventStore()
        // Local item IDs can change after sync; no broad search fallback.
        // Only exact previously bound records are fetched, not list dumps.
        return bindings.map { binding in
            func row(_ state: ObservationState) -> Occurrence {
                Occurrence(habitID:binding.habitID,date:binding.localDay,slot:binding.slot,state:state)
            }
            guard let item = store.calendarItem(withIdentifier:binding.localItemID) as? EKReminder,
                  item.calendar.calendarIdentifier == binding.listID,
                  item.calendarItemExternalIdentifier == binding.externalID,
                  (item.recurrenceRules ?? []).isEmpty,
                  let c = item.dueDateComponents, let year = c.year, let month = c.month, let day = c.day
            else { return row(.unknown) }
            var calendar = Calendar(identifier:.gregorian); calendar.timeZone = c.timeZone ?? zone
            guard let date = calendar.date(from:DateComponents(year:year,month:month,day:day,hour:c.hour ?? 12,minute:c.minute ?? 0)),
                  Projection.localDay(date,zone:zone) == binding.localDay else { return row(.unknown) }
            // isCompleted may be true without completionDate on another client.
            return row(item.isCompleted ? .complete : .pending)
        }
    }
    static func selectedEvents(calendarIDs: Set<String>, forDay: Date, zone: TimeZone) throws -> [ScheduleRow] {
        guard !calendarIDs.isEmpty, calendarIDs.count <= 8 else { throw ReadFailure.selectionMissing }
        guard EKEventStore.authorizationStatus(for:.event) == .fullAccess else { throw ReadFailure.permissionMissing }
        let store = EKEventStore()
        let calendars = calendarIDs.compactMap { store.calendar(withIdentifier:$0) }
        guard calendars.count == calendarIDs.count else { throw ReadFailure.unavailable }
        var calendar = Calendar(identifier:.gregorian); calendar.timeZone = zone
        let start = calendar.startOfDay(for:forDay)
        guard let end = calendar.date(byAdding:.day,value:1,to:start) else { throw ReadFailure.unavailable }
        let events = store.events(matching:store.predicateForEvents(withStart:start,end:end,calendars:calendars))
        guard events.count <= 128 else { throw ReadFailure.tooMany }
        var seen = Set<String>()
        return try events.map { event in
            guard calendarIDs.contains(event.calendar.calendarIdentifier),
                  let externalID = event.calendarItemExternalIdentifier, !externalID.isEmpty,
                  let start = event.startDate, let end = event.endDate, end >= start else { throw ReadFailure.unavailable }
            // No title matching. Occurrence date remains stable for detached instances.
            let origin = event.occurrenceDate ?? start
            let parts: [String] = [event.calendar.calendarIdentifier,externalID,origin.ISO8601Format()]
            let key = parts.map { String($0.utf8.count) + ":" + $0 }.joined()
            guard seen.insert(key).inserted, key.utf8.count <= 1024 else { throw ReadFailure.ambiguous }
            let title = event.title ?? ""
            guard title.utf8.count <= 256 else { throw ReadFailure.unavailable }
            return ScheduleRow(id:key,title:title,start:start,end:end,allDay:event.isAllDay)
        }
    }
}
