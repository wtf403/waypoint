import SwiftUI
import WidgetKit

@main struct WaypointApp:App {
    var body:some Scene { WindowGroup { WaypointHome() } }
}
struct WaypointHome:View {
    @Environment(\.openURL) private var openURL
    @State private var preview=false
    @State private var moodPreference=MoodStore.read()
    @State private var snapshot=WidgetStore.read()
    @State private var launchInput=WaypointLinks.chatGPT?.absoluteString ?? ""
    @State private var storedLaunch=WaypointLinks.chatGPT
    @State private var launchMessage=""
    @State private var shortcutName=""
    var body:some View {
        NavigationStack { ScrollView {
            VStack(alignment:.leading,spacing:20) {
                Text("Waypoint").font(.largeTitle.weight(.bold))
                Text("Your day and streak.").foregroundStyle(.secondary)
                Toggle("Show fictional design preview",isOn:$preview)
                let selectedID=MoodCatalog.resolve(snapshot.stats,preference:moodPreference)
                let shownStats=preview ? (MoodCatalog.scene(selectedID).map(MoodCatalog.preview(for:)) ?? .sample) : snapshot.stats
                if preview {Text("Fictional preview • \(shownStats.streakText) days · \(shownStats.progressText)").font(.caption).foregroundStyle(.secondary)}
                FlameWidgetCard(stats:shownStats,artworkID:selectedID)
                    .frame(width:180,height:180)
                    .clipShape(RoundedRectangle(cornerRadius:40,style:.continuous))
                    .frame(maxWidth:.infinity)
                NavigationLink {
                    MoodGallery(stats:snapshot.stats,preference:$moodPreference)
                } label: {
                    HStack {Text("Choose widget artwork");Spacer();Text("\(MoodCatalog.scenes.count) scenes").foregroundStyle(.secondary);Image(systemName:"chevron.right").font(.caption.weight(.semibold))}
                }.buttonStyle(.bordered)
                Text(moodPreference.sceneID.flatMap{MoodCatalog.scene($0)?.title} ?? "Automatic artwork").font(.caption).foregroundStyle(.secondary)
                Text("Home Screen widget").font(.headline)
                Text("After installing with your Apple account, add Waypoint using the iPhone widget gallery. The actual widget shows only a verified fresh local snapshot; preview values are never saved.").font(.subheadline).foregroundStyle(.secondary)
                Button("Refresh local snapshot"){snapshot=WidgetStore.read();WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")}
                    .buttonStyle(.bordered)
                Divider()
                WaypointConnectionSection(snapshot:$snapshot)
                Divider()
                VStack(alignment:.leading,spacing:10) {
                    Text("Widget destination").font(.headline)
                    Text("Paste a ChatGPT plugin link or choose a shortcut by name.").font(.subheadline).foregroundStyle(.secondary)
                    TextField("chatgpt://plugins/…/app/…",text:$launchInput,axis:.vertical)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                        .keyboardType(.URL).textFieldStyle(.roundedBorder)
                        .accessibilityLabel("ChatGPT plugin deep link")
                    HStack {
                        Button("Save link") { saveLaunch() }.buttonStyle(.borderedProminent)
                        Button("Clear",role:.destructive) { clearLaunch() }.buttonStyle(.bordered)
                    }
                    TextField("Shortcut name",text:$shortcutName)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                        .textFieldStyle(.roundedBorder)
                    Button("Use shortcut") { saveShortcut() }.buttonStyle(.bordered)
                    if !launchMessage.isEmpty { Text(launchMessage).font(.caption).foregroundStyle(.secondary) }
                    if let url=storedLaunch {
                        Text("Widget destination saved.").font(.caption).foregroundStyle(.secondary)
                        Button(url.scheme=="shortcuts" ? "Run shortcut" : "Open in ChatGPT now") { openURL(url) }.buttonStyle(.bordered)
                    } else {
                        Text("Default: opens this Waypoint app.").font(.subheadline).foregroundStyle(.secondary)
                    }
                }
            }.padding(22)
        }}.onOpenURL { url in
            if url == WaypointLinks.companion { snapshot=WidgetStore.read() }
            else if let saved=WaypointLinks.chatGPT, url==saved {
                // WidgetKit may deliver the configured link to the companion.
                // Forward only that exact explicitly saved target, never other incoming URLs.
                openURL(saved) { accepted in
                    if !accepted { launchMessage="ChatGPT could not open this saved link." }
                }
            }
        }
    }
    private func saveLaunch() {
        do {
            let url=try WaypointLinks.save(launchInput)
            storedLaunch=url;launchInput=url.absoluteString
            launchMessage="Saved. The Home Screen widget will refresh."
            WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")
        } catch WaypointLinks.LinkError.invalid {
            launchMessage="Use a ChatGPT plugin link or a shortcut link containing only its name."
        } catch {
            launchMessage="Could not save the link in the shared App Group."
        }
    }
    private func saveShortcut() {
        guard let url=WaypointLinks.shortcut(named:shortcutName) else {
            launchMessage="Enter a shortcut name up to 200 bytes, without control characters."
            return
        }
        launchInput=url.absoluteString
        saveLaunch()
    }
    private func clearLaunch() {
        do {
            try WaypointLinks.clear();storedLaunch=nil;launchInput=""
            launchMessage="Cleared. Widget opens Waypoint."
            WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")
        } catch {
            launchMessage="Could not clear the shared setting."
        }
    }
}
