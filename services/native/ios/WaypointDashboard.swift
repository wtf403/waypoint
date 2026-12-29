import SwiftUI
import StrandDesign

struct WaypointDashboard: View {
    @Binding var selection: WaypointTab
    let home: Bool
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: NoopMetrics.gap) {
                    if home {
                        TimelineView(.everyMinute) { context in
                            Text(context.date, format: .dateTime.weekday(.wide).day().month(.wide))
                                .font(StrandFont.subhead)
                                .foregroundStyle(StrandPalette.textSecondary)
                        }
                        WaypointHabits(active: selection == .home)
                    }
                    LazyVGrid(columns: columns, spacing: NoopMetrics.gap) {
                        providerLink(.goals)
                        if home {
                            Button { selection = .calendar } label: { tile(.calendar) }
                                .accessibilityIdentifier("waypoint.home.calendar")
                        }
                        providerLink(.memory)
                        providerLink(.learning)
                        if home {
                            Button { selection = .health } label: { tile(.health) }
                                .accessibilityIdentifier("waypoint.home.health")
                            Button { selection = .reminders } label: { tile(.reminders) }
                                .accessibilityIdentifier("waypoint.home.tasks")
                        }
                    }
                    .buttonStyle(.plain)
                    WaypointLaunchLink()
                }
                .screenPadding()
                .padding(.vertical, NoopMetrics.space3)
            }
            .background(StrandPalette.surfaceBase.ignoresSafeArea())
            .navigationTitle(home ? WaypointSection.home.label : Text("More"))
            .navigationDestination(for: WaypointSection.self) { section in
                WaypointSelectedDestination(section: section, active: selection == (home ? .home : .more))
                    .navigationBarTitleDisplayMode(.inline)
            }
        }
    }

    private var columns: [GridItem] {
        let count = home && !typeSize.isAccessibilitySize ? 2 : 1
        return Array(repeating: GridItem(.flexible(), spacing: NoopMetrics.gap), count: count)
    }

    private func providerLink(_ section: WaypointSection) -> some View {
        NavigationLink(value: section) { tile(section) }
            .accessibilityIdentifier("waypoint.\(section.rawValue)")
    }

    private func tile(_ section: WaypointSection) -> some View {
        VStack(alignment: .leading, spacing: NoopMetrics.space3) {
            HStack {
                Image(systemName: section.symbol).font(StrandFont.title2)
                Spacer()
                Image(systemName: "chevron.forward")
                    .font(StrandFont.caption)
                    .foregroundStyle(StrandPalette.textSecondary)
            }
            .accessibilityHidden(true)
            section.label.font(StrandFont.headline)
        }
        .foregroundStyle(StrandPalette.textPrimary)
        .padding(NoopMetrics.cardPadding)
        .frame(maxWidth: .infinity, minHeight: NoopMetrics.tileHeight, alignment: .leading)
        .contentShape(Rectangle())
        .waypointGlass()
    }
}

private struct WaypointHabits: View {
    let active: Bool
    @Environment(\.waypointDashboardReads) private var reads
    @Environment(\.dynamicTypeSize) private var typeSize
    @Environment(\.scenePhase) private var phase
    @State private var displayNow = Date.now
    #if WAYPOINT_CONNECTED
    private let account = WaypointAccount.shared
    private var snapshot: SnapshotRead { account.snapshot }
    @State private var refreshFailed = false
    #else
    @State private var snapshot = SnapshotRead(stats: .unavailable, expires: nil)
    #endif

    var body: some View {
        VStack(alignment: .leading, spacing: NoopMetrics.space2) {
            HStack {
                Label {
                    Text("Habits", tableName: "Waypoint")
                } icon: {
                    Image(systemName: "checkmark.circle")
                }
                #if WAYPOINT_CONNECTED
                Spacer()
                if account.busy {
                    ProgressView()
                } else if account.remembered {
                    Button {
                        Task {
                            await account.refresh()
                            refreshFailed = account.remembered && !account.message.isEmpty
                        }
                    } label: {
                        Label("Refresh", systemImage: "arrow.clockwise")
                            .labelStyle(.iconOnly)
                            .frame(width: NoopMetrics.controlHeight, height: NoopMetrics.controlHeight)
                            .contentShape(Circle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("waypoint.habits.refresh")
                }
                #endif
            }
            .font(StrandFont.headline)
            .padding(.horizontal, NoopMetrics.cardPadding)
            .padding(.top, NoopMetrics.cardPadding)

            TimelineView(.explicit([displayNow, snapshot.expires].compactMap { $0 }.sorted())) { context in
                let current = WaypointWidgetSettingsPolicy.fresh(snapshot, now: max(context.date, .now))
                if current.expires != nil {
                    VStack(alignment: .leading, spacing: NoopMetrics.space2) {
                        metricLayout {
                            if current.stats.countKnown {
                                metric(Text("Today"), value: current.stats.progressText)
                            } else {
                                Text("Rest day", tableName: "Waypoint").font(StrandFont.headline)
                            }
                            metric(Text("Streak"), value: current.stats.streakText)
                        }
                        if current.stats.countKnown {
                            ProgressView(value: current.stats.fraction)
                                .tint(StrandPalette.textPrimary)
                                .accessibilityHidden(true)
                        }
                        if let stamp = current.stats.observed_at,
                           let observed = try? Date.ISO8601FormatStyle(includingFractionalSeconds: stamp.contains(".")).parse(stamp) {
                            WaypointObservationTime(date: observed)
                        }
                    }
                    .privacySensitive()
                    .accessibilityIdentifier("waypoint.habits.totals")
                    .padding(.horizontal, NoopMetrics.cardPadding)
                } else {
                    emptyStatus
                        .padding(.horizontal, NoopMetrics.cardPadding)
                }
            }
            NavigationLink {
                #if WAYPOINT_CONNECTED
                WaypointConnectedWidgets()
                #else
                WaypointWidgetSettingsView(snapshot: snapshot)
                #endif
            } label: {
                HStack {
                    Text("Streak widget", tableName: "Waypoint")
                    Spacer()
                    Image(systemName: "chevron.forward")
                }
                .font(StrandFont.body)
                .frame(minHeight: NoopMetrics.controlHeight)
                .padding(.horizontal, NoopMetrics.cardPadding)
            }
            .accessibilityIdentifier("waypoint.widget.open")
            if active, let source = reads.habits {
                WaypointReadPanel(source: source, action: waypointReadAction("Show selected habits"), identifier: "waypoint.habits.read") {
                    WaypointHabitList(records: $0)
                }
                .id(source.id)
                .padding(.horizontal, NoopMetrics.cardPadding)
                .padding(.bottom, NoopMetrics.cardPadding)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .foregroundStyle(StrandPalette.textPrimary)
        .background(NoopPanelSurface())
        .onAppear(perform: revalidate)
        .onChange(of: phase) { _, next in
            if next == .active { revalidate() }
        }
        #if WAYPOINT_CONNECTED
        .alert(Text("No fresh Waypoint progress", tableName: "Waypoint"), isPresented: $refreshFailed) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(verbatim: account.message)
        }
        #endif
    }

    private func revalidate() {
        displayNow = .now
        #if !WAYPOINT_CONNECTED
        snapshot = WidgetStore.read(now: displayNow)
        #endif
    }

    private var metricLayout: AnyLayout {
        typeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: NoopMetrics.space2))
            : AnyLayout(HStackLayout(spacing: NoopMetrics.space4))
    }

    @ViewBuilder
    private var emptyStatus: some View {
        #if WAYPOINT_CONNECTED
        if !account.busy {
            if account.remembered {
                Text("No fresh Waypoint progress", tableName: "Waypoint")
                    .font(StrandFont.subhead)
                    .foregroundStyle(StrandPalette.textSecondary)
            } else {
                WaypointAccountPanel(onHome: true)
            }
        }
        #else
        Text("No fresh Waypoint progress", tableName: "Waypoint")
            .font(StrandFont.subhead)
            .foregroundStyle(StrandPalette.textSecondary)
        #endif
    }

    private func metric(_ title: Text, value: String) -> some View {
        VStack(alignment: .leading, spacing: NoopMetrics.space1) {
            Text(verbatim: value).font(StrandFont.title2).monospacedDigit()
            title.font(StrandFont.caption).foregroundStyle(StrandPalette.textSecondary)
        }
        .accessibilityElement(children: .combine)
    }
}

struct WaypointProviderView: View {
    let section: WaypointSection

    var body: some View {
        ContentUnavailableView {
            section.navLabel.font(StrandFont.title2)
        } description: {
            Text("Not connected").font(StrandFont.body)
        } actions: {
            WaypointLaunchLink()
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(StrandPalette.surfaceBase.ignoresSafeArea())
    }
}

private struct WaypointLaunchLink: View {
    @Environment(\.openURL) private var openURL
    @Environment(\.scenePhase) private var phase
    @State private var destination: URL?
    @State private var failed = false

    var body: some View {
        VStack(spacing: 0) {
            if let destination {
                Button {
                    guard WaypointLinks.chatGPT == destination else {
                        loadDestination()
                        failed = true
                        return
                    }
                    openURL(destination) { accepted in failed = !accepted }
                } label: {
                    Label {
                        Text("Open Waypoint", tableName: "Waypoint")
                    } icon: {
                        Image(systemName: "arrow.up.forward.app")
                    }
                    .font(StrandFont.headline)
                    .frame(maxWidth: .infinity, minHeight: NoopMetrics.controlHeight)
                    .waypointGlass()
                }
                .buttonStyle(.plain)
            }
        }
        .onAppear(perform: loadDestination)
        .onChange(of: phase) { _, next in
            if next == .active { loadDestination() }
        }
        .alert(Text("Dashboard unavailable", tableName: "Waypoint"), isPresented: $failed) {
            Button("OK", role: .cancel) {}
        }
    }

    private func loadDestination() {
        let saved = WaypointLinks.chatGPT
        destination = saved?.scheme == "chatgpt" ? saved : nil
    }
}
