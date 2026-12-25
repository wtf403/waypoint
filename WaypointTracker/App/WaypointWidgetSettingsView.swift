import SwiftUI
import WidgetKit

/// The host-owned provider must recheck its real source grant and the exact
/// fresh snapshot before a user-requested write. Its normal sharing action
/// must not fetch, enroll, sign in, or use a fictional fixture.
@MainActor
struct WaypointWidgetShareActions {
    let sourceAuthorized: Bool
    let share: ((SnapshotRead) throws -> Void)?
    let clear: (() throws -> Void)?
    static let disconnected = Self(sourceAuthorized:false,share:nil,clear:nil)
}

/// A single pushable destination inside the host's existing More NavigationStack.
/// No second app/stack, no automatic sharing, no account/permission/network action.
/// Reuses the unchanged 104-scene MoodGallery and the existing shared settings.
@MainActor
struct WaypointWidgetSettingsView: View {
    @Environment(\.openURL) private var openURL
    let snapshot: SnapshotRead
    let shareActions: WaypointWidgetShareActions
    @State private var preview = false
    @State private var moodPreference: MoodPreference = .automatic
    @State private var launchInput = ""
    @State private var storedLaunch: URL?
    @State private var shortcutName = ""
    @State private var launchMessage = ""
    @State private var shareMessage = ""
    @State private var loadedSettings = false
    @State private var displayNow = Date.now

    init(snapshot: SnapshotRead = .init(stats:.unavailable,expires:nil),
         shareActions: WaypointWidgetShareActions? = nil) {
        self.snapshot = snapshot; self.shareActions = shareActions ?? .disconnected
    }
    private var fresh: SnapshotRead {
        WaypointWidgetSettingsPolicy.fresh(snapshot,now:max(.now,displayNow))
    }
    private var shareAvailable: Bool {
        shareActions.share != nil && WidgetStore.directory != nil &&
        WaypointWidgetSettingsPolicy.shareable(snapshot,sourceAuthorized:shareActions.sourceAuthorized,now:.now) != nil
    }
    private var sceneID: String { MoodCatalog.resolve(fresh.stats,preference:moodPreference) }
    private var shownStats: WidgetStats {
        preview ? (MoodCatalog.scene(sceneID).map(MoodCatalog.preview(for:)) ?? .sample) : fresh.stats
    }

    var body: some View {
        ScrollView {
            VStack(alignment:.leading,spacing:22) {
                artworkSection
                Divider()
                sharingSection
                Divider()
                destinationSection
            }
            .padding(20)
        }
        .navigationTitle("Streak widget")
        .navigationBarTitleDisplayMode(.inline)
        .onAppear {
            // Reading existing local, non-health widget preferences is harmless;
            // never read provider records or publish simply because this view opens.
            if !loadedSettings {
                moodPreference = WaypointMoodStore.read()
                storedLaunch = WaypointLinks.chatGPT
                launchInput = storedLaunch?.absoluteString ?? ""
                loadedSettings = true
            }
            displayNow = .now
        }
        .task(id:fresh.expires) {
            // Only expire local display. No publisher, remote query, or periodic job.
            guard let expires=fresh.expires else { return }
            do { try await Task.sleep(for:.seconds(max(0,expires.timeIntervalSinceNow))) } catch {return}
            displayNow = .now
        }
    }
    private var artworkSection: some View {
        VStack(alignment:.leading,spacing:12) {
            FlameWidgetCard(stats:shownStats,artworkID:sceneID)
                .frame(width:180,height:180)
                .clipShape(RoundedRectangle(cornerRadius:40,style:.continuous))
                .frame(maxWidth:.infinity)
            if preview { Text("Fictional preview • not saved").font(.caption).foregroundStyle(.secondary) }
            Toggle("Fictional preview",isOn:$preview)
            NavigationLink {
                // The gallery remains the exact original component; its taps
                // change only artwork preference and reload WaypointStreak.
                MoodGallery(stats:fresh.stats,preference:$moodPreference)
            } label: {
                HStack {
                    Text("Choose artwork")
                    Spacer()
                    Text("\(MoodCatalog.scenes.count) scenes").foregroundStyle(.secondary)
                    Image(systemName:"chevron.right").font(.caption.weight(.semibold))
                }
            }
            Text(moodPreference.sceneID.flatMap { MoodCatalog.scene($0)?.title } ?? "Automatic artwork")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
    private var sharingSection: some View {
        VStack(alignment:.leading,spacing:10) {
            Text("Widget totals").font(.headline)
            Label(fresh.expires == nil ? "No fresh Waypoint progress" : "Progress available",
                  systemImage:fresh.expires == nil ? "minus.circle" : "checkmark.circle")
                .font(.subheadline).foregroundStyle(.secondary)
                .accessibilityIdentifier("waypoint-reminders-status")
            Text("Share today's counts and streak only.").font(.caption).foregroundStyle(.secondary)
            Button("Share latest totals with widget",action:shareOnce)
                .buttonStyle(.borderedProminent).disabled(!shareAvailable)
                .accessibilityIdentifier("waypoint-share-widget")
            Button("Clear widget totals",role:.destructive,action:clearTotals)
                .buttonStyle(.bordered).disabled(shareActions.clear == nil || WidgetStore.directory == nil)
            // The previous AppStorage auto-refresh preference is intentionally
            // never read, migrated, or used by the merged settings surface.
            // The host's current grant and fresh snapshot govern one-tap sharing.
            Text("Shared totals expire after 15 minutes or at midnight.")
                .font(.caption).foregroundStyle(.secondary)
            if let _ = shareActions.share, !shareActions.sourceAuthorized {
                Text("Connect to your authorized source first.").font(.caption).foregroundStyle(.secondary)
            }
            if WidgetStore.directory == nil {
                Text("Widget sharing is not configured in this build.").font(.caption).foregroundStyle(.secondary)
            }
            if !shareMessage.isEmpty { Text(shareMessage).font(.caption).foregroundStyle(.secondary).accessibilityIdentifier("waypoint-widget-status") }
        }
    }
    private func shareOnce() {
        do {
            // Revalidate at the actual tap (independent of a cached UI enabled state).
            guard WidgetStore.directory != nil, let share=shareActions.share,
                  let verified=WaypointWidgetSettingsPolicy.shareable(snapshot,sourceAuthorized:shareActions.sourceAuthorized,now:.now)
            else { shareMessage="No verified fresh totals to share."; return }
            try share(verified) // Host must recheck provider grant; action is manual-only.
            shareMessage="Shared totals. Requested a widget refresh."
        } catch { shareMessage="Could not share verified totals." }
    }
    private func clearTotals() {
        do {
            guard WidgetStore.directory != nil, let clear=shareActions.clear else { return }
            try clear()
            shareMessage="Shared totals cleared."
        } catch { shareMessage="Could not clear widget totals." }
    }
    private var destinationSection: some View {
        VStack(alignment:.leading,spacing:10) {
            Text("Widget destination").font(.headline)
            TextField("chatgpt://plugins/…/app/…",text:$launchInput,axis:.vertical)
                .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                .textFieldStyle(.roundedBorder).accessibilityLabel("ChatGPT plugin deep link")
            HStack {
                Button("Save link",action:saveLaunch).buttonStyle(.borderedProminent)
                Button("Clear",role:.destructive,action:clearLaunch).buttonStyle(.bordered)
            }
            TextField("Shortcut name",text:$shortcutName)
                .textInputAutocapitalization(.never).autocorrectionDisabled().textFieldStyle(.roundedBorder)
            Button("Use shortcut",action:saveShortcut).buttonStyle(.bordered)
            if !launchMessage.isEmpty { Text(launchMessage).font(.caption).foregroundStyle(.secondary) }
            if let url=storedLaunch {
                Button(url.scheme == "shortcuts" ? "Run shortcut" : "Open in ChatGPT now") {
                    // Only an explicit tap opens the exact locally validated saved target.
                    guard WaypointLinks.chatGPT == url, WaypointLinks.validated(url.absoluteString) == url else {
                        launchMessage="Saved destination changed. Reopen settings."; return
                    }
                    openURL(url) { accepted in if !accepted { launchMessage="Could not open this saved destination." } }
                }.buttonStyle(.bordered)
            } else {Text("Default: opens Waypoint.").font(.caption).foregroundStyle(.secondary)}
        }
    }
    private func saveLaunch() {
        do {
            let url=try WaypointLinks.save(launchInput)
            storedLaunch=url; launchInput=url.absoluteString
            launchMessage="Saved. Requested a widget refresh."
            WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")
        } catch WaypointLinks.LinkError.invalid {
            launchMessage="Use a ChatGPT plugin link or a shortcut by name."
        } catch {launchMessage="Could not save the shared destination."}
    }
    private func saveShortcut() {
        guard let url=WaypointLinks.shortcut(named:shortcutName) else {
            launchMessage="Enter a shortcut name up to 200 bytes, without control characters.";return
        }
        launchInput=url.absoluteString;saveLaunch()
    }
    private func clearLaunch() {
        do {
            try WaypointLinks.clear();storedLaunch=nil;launchInput=""
            launchMessage="Cleared. Widget opens Waypoint."
            WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")
        } catch {launchMessage="Could not clear the shared destination."}
    }
}
