import SwiftUI
import WidgetKit

struct StreakEntry: TimelineEntry {
    let date: Date
    let summary: StreakSummary
}

struct StreakProvider: TimelineProvider {
    func placeholder(in context: Context) -> StreakEntry {
        StreakEntry(date: .now, summary: .disconnected)
    }
    func getSnapshot(in context: Context, completion: @escaping (StreakEntry) -> Void) {
        completion(StreakEntry(date: .now, summary: context.isPreview ? .sample : .disconnected))
    }
    func getTimeline(in context: Context, completion: @escaping (Timeline<StreakEntry>) -> Void) {
        let now = Date.now
        let summary = WidgetSnapshot.summary(from: WidgetSnapshot.groupDirectory, now: now)
        // Never show a stale aggregate beyond the 15-minute freshness policy if the system delivers this entry.
        let expiry = now.addingTimeInterval(60)
        let entries = [StreakEntry(date: now, summary: summary), StreakEntry(date: expiry, summary: .disconnected)]
        completion(Timeline(entries: entries, policy: .after(expiry)))
    }
}

struct WaypointWidgetView: View {
    @Environment(\.widgetFamily) private var family
    let entry: StreakEntry
    var body: some View {
        StreakWidgetCard(summary: entry.summary, medium: family == .systemMedium)
            .containerBackground(for: .widget) { StreakWidgetCard.background }
    }
}

@main
struct WaypointStreakWidget: Widget {
    let kind = "WaypointStreak"
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: StreakProvider()) { entry in
            WaypointWidgetView(entry: entry)
        }
        .configurationDisplayName("Waypoint Today")
        .description("Today's checklist and your current streak.")
        .supportedFamilies([.systemSmall, .systemMedium])
        .contentMarginsDisabled()
    }
}

#if DEBUG
#Preview(as: .systemSmall) {
    WaypointStreakWidget()
} timeline: {
    StreakEntry(date: .now, summary: .sampleStart)
    StreakEntry(date: .now.addingTimeInterval(300), summary: .sample)
    StreakEntry(date: .now.addingTimeInterval(600), summary: .sampleComplete)
}
#Preview(as: .systemMedium) {
    WaypointStreakWidget()
} timeline: {
    StreakEntry(date: .now, summary: .sample)
    StreakEntry(date: .now.addingTimeInterval(300), summary: .sampleComplete)
}
#endif
