import SwiftUI
import WidgetKit

struct WaypointEntry:TimelineEntry { let date:Date;let stats:WidgetStats;let destination:URL;let sceneID:String }
struct WaypointProvider:TimelineProvider {
    func placeholder(in context:Context)->WaypointEntry { WaypointEntry(date:.now,stats:.unavailable,destination:WaypointLinks.companion,sceneID:"data-unavailable") }
    func getSnapshot(in context:Context,completion:@escaping(WaypointEntry)->Void) {
        let stats=WidgetStore.read().stats
        completion(WaypointEntry(date:.now,stats:stats,destination:WaypointLinks.widgetDestination,sceneID:MoodCatalog.resolve(stats,preference:MoodStore.read())))
    }
    func getTimeline(in context:Context,completion:@escaping(Timeline<WaypointEntry>)->Void) {
        let now=Date.now, read=WidgetStore.read(now:now)
        let destination=WaypointLinks.widgetDestination
        let selection=MoodStore.read()
        var entries=[WaypointEntry(date:now,stats:read.stats,destination:destination,sceneID:MoodCatalog.resolve(read.stats,preference:selection))]
        if let expiry=read.expires { entries.append(WaypointEntry(date:expiry,stats:.unavailable,destination:destination,sceneID:MoodCatalog.resolve(.unavailable,preference:selection))) }
        completion(Timeline(entries:entries,policy:.after(read.expires ?? now.addingTimeInterval(900))))
    }
}
@main struct WaypointWidget:Widget {
    var body:some WidgetConfiguration {
        StaticConfiguration(kind:"WaypointStreak",provider:WaypointProvider()){ entry in
            FlameWidgetCard(stats:entry.stats,artworkID:entry.sceneID)
                .containerBackground(for:.widget){Color.clear}
                .widgetURL(entry.destination)
        }.configurationDisplayName("Waypoint")
         .description("Today's checklist and streak.")
         .supportedFamilies([.systemSmall])
         .contentMarginsDisabled()
    }
}
