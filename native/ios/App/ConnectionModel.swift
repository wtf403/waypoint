import SwiftUI
import EventKit
import WidgetKit

struct Choice: Identifiable { let id: String; let title: String }
struct ItemChoice: Identifiable { let id: String; let title: String; let listID: String; let externalID: String }
private struct LocalSelection: Codable {
    var lists: Set<String> = []
    var calendars: Set<String> = []
    var bindings: [ReminderBinding] = []
    var day: String = ""
    var zone: String = ""
}
@MainActor
final class ConnectionModel: ObservableObject {
    private let store = EKEventStore()
    private var selection = LocalSelection()
    @Published var lists: [Choice] = []
    @Published var calendars: [Choice] = []
    @Published var items: [ItemChoice] = []
    @Published private(set) var selectedLists = Set<String>()
    @Published private(set) var selectedCalendars = Set<String>()
    @Published private(set) var selectedItems = Set<String>()
    @Published var schedule: [ScheduleRow] = []
    @Published var summary = StreakSummary.disconnected
    @Published var message = "Not connected"
    @Published var busy = false
    private var localDirectory: URL { FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Waypoint", isDirectory: true) }
    private var mappingURL: URL { localDirectory.appendingPathComponent("selection.json") }
    init() {
        if let data = try? Data(contentsOf: mappingURL), data.count <= 131072, let saved = try? JSONDecoder().decode(LocalSelection.self, from: data) {
            selection = saved; selectedLists = saved.lists; selectedCalendars = saved.calendars
            selectedItems = Set(saved.bindings.map(\.localItemID))
        }
        // Do not read EventKit or display an old aggregate before owner refresh.
    }
    private func persist() throws {
        try FileManager.default.createDirectory(at: localDirectory, withIntermediateDirectories: true)
        try JSONEncoder().encode(selection).write(to: mappingURL, options: [.atomic, .completeFileProtection])
    }
    private func invalidate() {
        summary = .disconnected; schedule = []
        for directory in [localDirectory, WidgetSnapshot.groupDirectory].compactMap({ $0 }) {
            try? FileManager.default.removeItem(at: directory.appendingPathComponent("waypoint-widget-v1.json"))
        }
        WidgetCenter.shared.reloadAllTimelines()
    }
    func connect(_ type: EKEntityType) async {
        guard !busy else { return }; busy = true; defer { busy = false }
        invalidate()
        do {
            let granted = if type == .reminder { try await store.requestFullAccessToReminders() } else { try await store.requestFullAccessToEvents() }
            guard granted, EKEventStore.authorizationStatus(for: type) == .fullAccess else { message = "Access not granted. No data read."; return }
            let choices = store.calendars(for: type).map { Choice(id: $0.calendarIdentifier, title: $0.title) }.sorted { $0.title.localizedStandardCompare($1.title) == .orderedAscending }
            if type == .reminder { lists = choices } else { calendars = choices }
            message = "Choose only the lists or calendars you want to use."
        } catch { message = "Access unavailable." }
    }
    func toggleList(_ id: String) {
        guard lists.contains(where: { $0.id == id }), selectedLists.contains(id) || selectedLists.count < 8 else { return }
        if !selectedLists.insert(id).inserted { selectedLists.remove(id) }
        selection.lists = selectedLists; selection.bindings = []; selectedItems = []; items = []; invalidate()
        do { try persist() } catch { message = "Could not save selection." }
    }
    func toggleCalendar(_ id: String) {
        guard calendars.contains(where: { $0.id == id }), selectedCalendars.contains(id) || selectedCalendars.count < 8 else { return }
        if !selectedCalendars.insert(id).inserted { selectedCalendars.remove(id) }
        selection.calendars = selectedCalendars; invalidate()
        do { try persist() } catch { message = "Could not save selection." }
    }
    func loadTodayItems() async {
        guard !busy else { return }; busy = true; defer { busy = false }
        invalidate(); items = []
        guard EKEventStore.authorizationStatus(for: .reminder) == .fullAccess, !selectedLists.isEmpty,
              selectedLists.count <= 8 else { message = "Select authorized reminder lists first."; return }
        let sources = selectedLists.compactMap { store.calendar(withIdentifier: $0) }
        guard sources.count == selectedLists.count else { message = "A selected list no longer exists."; return }
        let now = Date.now; var calendar = Calendar(identifier: .gregorian); calendar.timeZone = .current
        let start = calendar.startOfDay(for: now)
        guard let end = calendar.date(byAdding: .day, value: 1, to: start) else { return }
        // EventKit offers separate due-range predicates for incomplete and completed reminders.
        // The latter filters by completion date as well; use exact known item bindings for refresh.
        let pending = store.predicateForIncompleteReminders(withDueDateStarting: start, ending: end, calendars: sources)
        let completed = store.predicateForCompletedReminders(withCompletionDateStarting: start, ending: end, calendars: sources)
        func fetch(_ predicate: NSPredicate) async -> [EKReminder]? {
            await withCheckedContinuation { continuation in
                _ = store.fetchReminders(matching: predicate) { rows in continuation.resume(returning: rows) }
            }
        }
        guard let p = await fetch(pending), let c = await fetch(completed) else { message = "Selected lists unavailable."; return }
        let fetched = p + c
        guard fetched.count <= 4096 else { message = "Selected lists too large or unavailable."; return }
        let day = Projection.localDay(now, zone: .current)
        items = fetched.compactMap { item in
            guard selectedLists.contains(item.calendar.calendarIdentifier), (item.recurrenceRules ?? []).isEmpty,
                  let due = item.dueDateComponents, let date = due.date, date >= start, date < end,
                  Projection.localDay(date, zone: .current) == day,
                  let ext = item.calendarItemExternalIdentifier, !ext.isEmpty else { return nil }
            return ItemChoice(id: item.calendarItemIdentifier, title: item.title ?? "Untitled", listID: item.calendar.calendarIdentifier, externalID: ext)
        }
        guard items.count <= 64, Set(items.map(\.id)).count == items.count else { items = []; message = "Ambiguous or oversized checklist."; return }
        if selection.day != day || selection.zone != TimeZone.current.identifier { selection.bindings = []; selectedItems = [] }
        selectedItems.formIntersection(Set(items.map(\.id)))
        message = "Confirm today's selected checklist. Recurring reminders and reminders completed before today are not listed; no whole-day claim beyond your selection."
    }
    func toggleItem(_ id: String) {
        guard items.contains(where: { $0.id == id }) else { return }
        if !selectedItems.insert(id).inserted { selectedItems.remove(id) }
        invalidate()
    }
    func confirmAndRefresh() {
        invalidate()
        let now = Date.now; let zone = TimeZone.current; let day = Projection.localDay(now, zone: zone)
        let chosen = items.filter { selectedItems.contains($0.id) }
        guard !chosen.isEmpty, chosen.count == selectedItems.count else { message = "Select today's complete checklist first."; return }
        // Exact owner-selected bindings only; no title persistence or history inference.
        selection.day = day; selection.zone = zone.identifier
        selection.bindings = chosen.map { item in
            ReminderBinding(habitID: selection.bindings.first(where: { $0.localItemID == item.id && $0.externalID == item.externalID })?.habitID ?? UUID(), localDay: day, slot: "today", listID: item.listID, localItemID: item.id, externalID: item.externalID)
        }
        do {
            try persist()
            let observations = try EventKitAdapter.selectedReminders(selection.bindings, allowedListIDs: selection.lists, zone: zone)
            if !selection.calendars.isEmpty { schedule = try EventKitAdapter.selectedEvents(calendarIDs: selection.calendars, forDay: now, zone: zone) }
            let habits = selection.bindings.map { Habit(id: $0.habitID, title: "Selected item") }
            let snap = Projection.make(habits: habits, occurrences: observations, schedule: schedule, timezone: zone.identifier, asOf: now, now: .now, planComplete: true, historyComplete: false)
            guard snap.status == .ready, let today = snap.today else { message = "Checklist evidence unavailable. No guessed totals."; return }
            let aggregate = WidgetSnapshot(schemaVersion: 1, asOf: now, timezone: zone.identifier, date: today.date, done: today.done, total: today.total, streakDays: nil)
            let data = try JSONEncoder().encode(aggregate)
            try data.write(to: localDirectory.appendingPathComponent("waypoint-widget-v1.json"), options: [.atomic, .completeFileProtection])
            if let shared = WidgetSnapshot.groupDirectory { try data.write(to: shared.appendingPathComponent("waypoint-widget-v1.json"), options: [.atomic, .completeFileProtection]) }
            summary = StreakSummary(completed: today.done, total: today.total, streakDays: nil, demo: false)
            WidgetCenter.shared.reloadAllTimelines()
            message = "Today's selected checklist refreshed. Streak unavailable until verified habit history exists." 
        } catch { invalidate(); message = "Refresh failed or permission changed." }
    }
    func disconnect() {
        selection = LocalSelection(); selectedLists = []; selectedCalendars = []; selectedItems = []; items = []; lists = []; calendars = []
        invalidate(); try? FileManager.default.removeItem(at: mappingURL)
        message = "Local selections cleared. Revoke Apple permissions in Settings if desired."
    }
}
