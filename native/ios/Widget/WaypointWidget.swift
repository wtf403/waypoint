import SwiftUI
import WidgetKit

struct WaypointEntry:TimelineEntry { let date:Date;let stats:WidgetStats }
struct WaypointProvider:TimelineProvider {
    func placeholder(in context:Context)->WaypointEntry { WaypointEntry(date:.now,stats:.unavailable) }
    func getSnapshot(in context:Context,completion:@escaping(WaypointEntry)->Void) {
        completion(WaypointEntry(date:.now,stats:WidgetStore.read().stats))
    }
    func getTimeline(in context:Context,completion:@escaping(Timeline<WaypointEntry>)->Void) {
        let now=Date.now, read=WidgetStore.read(now:now)
        var entries=[WaypointEntry(date:now,stats:read.stats)]
        if let expiry=read.expires { entries.append(WaypointEntry(date:expiry,stats:.unavailable)) }
        completion(Timeline(entries:entries,policy:.after(read.expires ?? now.addingTimeInterval(900))))
    }
}
@main struct WaypointWidget:Widget {
    var body:some WidgetConfiguration {
        StaticConfiguration(kind:"WaypointStreak",provider:WaypointProvider()){ entry in
            FlameWidgetCard(stats:entry.stats)
                .containerBackground(for:.widget){Color.clear}
                .widgetURL(WaypointLinks.widgetDestination)
        }.configurationDisplayName("Waypoint")
         .description("Today's checklist and streak.")
         .supportedFamilies([.systemSmall])
         .contentMarginsDisabled()
    }
}
