import SwiftUI
import WidgetKit

@main struct WaypointApp:App {
    var body:some Scene { WindowGroup { WaypointHome() } }
}
struct WaypointHome:View {
    @Environment(\.openURL) private var openURL
    @State private var preview=false
    @State private var previewMood="keep-moving"
    private let moods=["keep-moving","first-light","wind-down","focus-mode","last-spark","look-at-you","sleepy-ember","curious-peek","first-spark","sprint","reach-star","golden-burst","planned-rest","streak-restart","milestone","data-unavailable","off-day-hammock","late-incomplete"]
    @State private var snapshot=WidgetStore.read()
    var body:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:20) {
                Text("Waypoint").font(.largeTitle.weight(.bold))
                Text("Your day and streak.").foregroundStyle(.secondary)
                Toggle("Show fictional design preview",isOn:$preview)
                if preview {
                    Text("Fictional preview • \(WidgetStats.preview(for:previewMood).streakText) days · \(WidgetStats.preview(for:previewMood).progressText)").font(.caption).foregroundStyle(.secondary)
                    Picker("Illustrative mood",selection:$previewMood) {
                        ForEach(moods,id:\.self) { mood in Text(mood.replacingOccurrences(of:"-",with:" ").capitalized).tag(mood) }
                    }
                }
                FlameWidgetCard(stats:preview ? WidgetStats.preview(for:previewMood) : snapshot.stats, previewAssetID:preview ? previewMood : nil)
                    .frame(width:180,height:180)
                    .clipShape(RoundedRectangle(cornerRadius:40,style:.continuous))
                    .frame(maxWidth:.infinity)
                Text("Home Screen widget").font(.headline)
                Text("After installing with your Apple account, add Waypoint using the iPhone widget gallery. The actual widget shows only a verified fresh local snapshot; preview values are never saved.").font(.subheadline).foregroundStyle(.secondary)
                Button("Refresh local snapshot"){snapshot=WidgetStore.read();WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")}
                    .buttonStyle(.bordered)
                if let url=WaypointLinks.chatGPT {
                    Button("Open Waypoint in ChatGPT"){openURL(url)}.buttonStyle(.borderedProminent)
                } else {
                    Text("ChatGPT plugin connection not configured. No live data or Apple permissions requested.").font(.subheadline).foregroundStyle(.secondary)
                }
            }.padding(22)
        }.onOpenURL { url in
            if url == WaypointLinks.companion { snapshot=WidgetStore.read() }
            // WidgetKit may hand an external candidate URL to this app rather
            // than opening ChatGPT directly. Explicit button remains the fallback.
        }
    }
}
