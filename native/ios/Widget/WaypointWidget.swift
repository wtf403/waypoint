import SwiftUI
import WidgetKit

struct WaypointEntry:TimelineEntry { let date:Date;let stats:WidgetStats;let destination:URL }
struct WaypointProvider:TimelineProvider {
    func placeholder(in context:Context)->WaypointEntry { WaypointEntry(date:.now,stats:.unavailable,destination:WaypointLinks.companion) }
    func getSnapshot(in context:Context,completion:@escaping(WaypointEntry)->Void) {
        completion(WaypointEntry(date:.now,stats:WidgetStore.read().stats,destination:WaypointLinks.widgetDestination))
    }
    func getTimeline(in context:Context,completion:@escaping(Timeline<WaypointEntry>)->Void) {
        let now=Date.now, read=WidgetStore.read(now:now)
        let destination=WaypointLinks.widgetDestination
        var entries=[WaypointEntry(date:now,stats:read.stats,destination:destination)]
        if let expiry=read.expires { entries.append(WaypointEntry(date:expiry,stats:.unavailable,destination:destination)) }
        completion(Timeline(entries:entries,policy:.after(read.expires ?? now.addingTimeInterval(900))))
    }
}
@main struct WaypointWidget:Widget {
    var body:some WidgetConfiguration {
        StaticConfiguration(kind:"WaypointStreak",provider:WaypointProvider()){ entry in
            FlameWidgetCard(stats:entry.stats)
                .containerBackground(for:.widget){Color.clear}
                .widgetURL(entry.destination)
        }.configurationDisplayName("Waypoint")
         .description("Today's checklist and streak.")
         .supportedFamilies([.systemSmall])
         .contentMarginsDisabled()
    }
}
