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
    @State private var launchInput=WaypointLinks.chatGPT?.absoluteString ?? ""
    @State private var storedLaunch=WaypointLinks.chatGPT
    @State private var launchMessage=""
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
                Divider()
                VStack(alignment:.leading,spacing:10) {
                    Text("Open in ChatGPT").font(.headline)
                    Text("Choose what opens when you tap the widget. Paste the full ChatGPT plugin deep link. No account token or private query data.").font(.subheadline).foregroundStyle(.secondary)
                    TextField("chatgpt://plugins/…/app/…",text:$launchInput,axis:.vertical)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                        .keyboardType(.URL).textFieldStyle(.roundedBorder)
                        .accessibilityLabel("ChatGPT plugin deep link")
                    HStack {
                        Button("Save link") { saveLaunch() }.buttonStyle(.borderedProminent)
                        Button("Clear",role:.destructive) { clearLaunch() }.buttonStyle(.bordered)
                    }
                    if !launchMessage.isEmpty { Text(launchMessage).font(.caption).foregroundStyle(.secondary) }
                    if let url=storedLaunch {
                        Text("Widget destination saved.").font(.caption).foregroundStyle(.secondary)
                        Button("Open in ChatGPT now") { openURL(url) }.buttonStyle(.bordered)
                    } else {
                        Text("Default: opens this Waypoint app.").font(.subheadline).foregroundStyle(.secondary)
                    }
                }
            }.padding(22)
        }.onOpenURL { url in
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
            launchMessage="Use a ChatGPT plugin deep link. Only an optional safe app-relative path is allowed; no other query parameters."
        } catch {
            launchMessage="Could not save the link in the shared App Group."
        }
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
