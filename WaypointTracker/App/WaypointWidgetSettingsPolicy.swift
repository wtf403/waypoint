import Foundation

/// Source-only helper. The host owns the verified-progress provider, current
/// grant, and actual action. There is deliberately no publisher or I/O here.
enum WaypointWidgetSettingsPolicy {
    static func fresh(_ snapshot: SnapshotRead, now: Date) -> SnapshotRead {
        let validated = WidgetStore.validate(snapshot.stats, now: now)
        guard let sourceEnd = snapshot.expires, let localEnd = validated.expires,
              min(sourceEnd, localEnd) > now else {
            return .init(stats: .unavailable, expires: nil)
        }
        return .init(stats: validated.stats, expires: min(sourceEnd, localEnd))
    }
    static func shareable(_ snapshot: SnapshotRead, sourceAuthorized: Bool, now: Date) -> SnapshotRead? {
        guard sourceAuthorized else { return nil }
        let current = fresh(snapshot, now: now)
        return current.expires != nil ? current : nil
    }
}

/// The host can handle the companion's existing link regardless of which tab
/// is visible. This returns a disposition only; it never opens URLs itself.
enum WaypointWidgetLaunchRoute: Equatable {
    case showWidgetSettings
    case reviewSavedDestination(URL)
    case ignore // The host's independent OAuth handler remains authoritative.

    static func disposition(incoming: URL, saved: URL?) -> Self {
        if incoming == WaypointLinks.companion { return .showWidgetSettings }
        guard let saved, incoming == saved,
              WaypointLinks.validated(saved.absoluteString) == saved else { return .ignore }
        // If WidgetKit delivered an external link to the companion rather than
        // to its target app, show the saved destination. Do not execute incoming
        // Shortcuts or arbitrary deep links received from another app.
        return .reviewSavedDestination(saved)
    }
}
