#if canImport(EventKit)
import Foundation
import EventKit

/// Optional iOS 17+ foreground-only provider. This class requests no permission,
/// enumerates no unrelated lists, and has no Apple write methods, network,
/// persistence, logging, background schedule, or widget installation side effects.
@available(iOS 17.0, macOS 14.0, *)
@MainActor
final class EventKitSelectedListProvider {
    private let store: EKEventStore

    // One foreground app-owned event store, injected after its explicit grant.
    init(store: EKEventStore) { self.store = store }

    func read(scope: SelectedReminderScope) async -> LocalReminderDay {
        guard scope.valid, EKEventStore.authorizationStatus(for: .reminder) == .fullAccess,
              !Task.isCancelled else { return .unavailable }
        // Resolve only exact local allowlist identifiers; never pass nil to the
        // predicate, which would mean all reminder lists.
        let calendars = scope.listIdentifiers.sorted().compactMap { store.calendar(withIdentifier: $0) }
        let resolved = Set(calendars.map(\.calendarIdentifier))
        guard resolved == scope.listIdentifiers, !calendars.isEmpty,
              calendars.allSatisfy({ $0.allowedEntityTypes.contains(.reminder) }) else { return .unavailable }
        let startedAt = Date()
        let zone = TimeZone.current
        let predicate = store.predicateForReminders(in: calendars)
        // Apple's API returns the selected calendars' matching array, not a
        // paginated count. Read only the fields needed and fail closed at bounds.
        // Extract plain Sendable value records inside completion; never pass
        // EKReminder objects across concurrency domains.
        let rows: [LocalReminderRow]? = await withCheckedContinuation { continuation in
            store.fetchReminders(matching: predicate) { reminders in
                guard let reminders, reminders.count <= ReminderDayProjection.maxRows else {
                    continuation.resume(returning: nil)
                    return
                }
                var rows: [LocalReminderRow] = []
                rows.reserveCapacity(reminders.count)
                for reminder in reminders {
                    guard let calendar = reminder.calendar,
                          scope.listIdentifiers.contains(calendar.calendarIdentifier) else {
                        continuation.resume(returning: nil)
                        return
                    }
                    rows.append(LocalReminderRow(identifier: reminder.calendarItemIdentifier,
                        listIdentifier: calendar.calendarIdentifier,
                        due: reminder.dueDateComponents, completed: reminder.isCompleted,
                        completedAt: reminder.completionDate, recurring: reminder.hasRecurrenceRules))
                }
                continuation.resume(returning: rows)
            }
        }
        guard !Task.isCancelled, EKEventStore.authorizationStatus(for: .reminder) == .fullAccess else {
            return .unavailable
        }
        // A fresh device-local observation, not proof of iCloud server sync.
        // Any in-flight midnight/timezone change fails closed as stale.
        return ReminderDayProjection.project(scope: scope, resolvedListIDs: resolved,
            rows: rows, startedAt: startedAt, observedAt: Date(), timeZone: zone,
            finalTimeZone: .current)
    }
}
#endif
