import SwiftUI
import StrandDesign

enum WaypointTab {
    case home, reminders, calendar, health, more
}

struct WaypointShell<Health: View>: View {
    @Binding var selection: WaypointTab
    @Binding var healthSelection: Int
    let coachEnabled: Bool
    @ViewBuilder let health: Health
    @Environment(\.colorScheme) private var healthScheme

    var body: some View {
        TabView(selection: $selection) {
            WaypointDashboard(selection: $selection, home: true)
                .tabItem { WaypointSection.home.navLabel }
                .tag(WaypointTab.home)
            WaypointReminders(active: selection == .reminders)
                .tabItem { WaypointSection.reminders.navLabel }
                .tag(WaypointTab.reminders)
            WaypointCalendar(active: selection == .calendar)
                .tabItem { WaypointSection.calendar.navLabel }
                .tag(WaypointTab.calendar)
            VStack(spacing: 0) {
                HealthNavigation(selection: $healthSelection, coachEnabled: coachEnabled)
                ZStack { health }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .tint(StrandPalette.accent)
            }
            .background(StrandPalette.surfaceBase.ignoresSafeArea())
            .tabItem { WaypointSection.health.navLabel }
            .tag(WaypointTab.health)
            WaypointDashboard(selection: $selection, home: false)
                .tabItem { Label("More", systemImage: "ellipsis") }
                .tag(WaypointTab.more)
        }
        .tint(StrandPalette.textPrimary)
        .environment(\.colorScheme, selection == .health ? healthScheme : .dark)
    }
}

extension WaypointSection {
    var symbol: String {
        switch self {
        case .home: return "house"
        case .goals: return "flag"
        case .reminders: return "checklist"
        case .calendar: return "calendar"
        case .memory: return "brain"
        case .health: return "heart"
        case .learning: return "book"
        }
    }

    var navLabel: some View {
        Label { label } icon: { Image(systemName: symbol) }
    }
}

private struct HealthNavigation: View {
    @Binding var selection: Int
    let coachEnabled: Bool

    var body: some View {
        HStack(spacing: NoopMetrics.space1) {
            item(0, "Today", "square.grid.2x2")
            item(1, "Trends", "chart.line.uptrend.xyaxis")
            item(2, "Sleep", "bed.double")
            if coachEnabled { item(3, "Coach", "sparkles") }
            item(4, "More", "ellipsis")
        }
        .screenPadding()
        .padding(.vertical, NoopMetrics.space1)
    }

    private func item(_ index: Int, _ title: LocalizedStringKey, _ symbol: String) -> some View {
        let active = index == selection
        return Button { selection = index } label: {
            VStack(spacing: NoopMetrics.space1) {
                Image(systemName: symbol).font(StrandFont.headline)
                Text(title).font(StrandFont.caption).lineLimit(1)
                    .minimumScaleFactor(NoopMetrics.syncIndicatorMinimumLabelScale)
            }
            .frame(maxWidth: .infinity, minHeight: NoopMetrics.controlHeight)
            .foregroundStyle(active ? StrandPalette.textPrimary : StrandPalette.textSecondary)
            .contentShape(Capsule())
            .background {
                if active {
                    if #available(iOS 26.0, *) {
                        Color.clear.glassEffect(.regular.interactive(), in: Capsule())
                    } else {
                        Capsule().fill(.thinMaterial)
                    }
                }
            }
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(active ? .isSelected : [])
        .accessibilityIdentifier("waypoint.health.\(index)")
    }
}

private struct HealthPage: ViewModifier {
    let active: Bool
    @State private var visited = false

    func body(content: Content) -> some View {
        if active || visited {
            content
                .onAppear { visited = true }
                .opacity(active ? 1 : 0)
                .allowsHitTesting(active)
                .accessibilityHidden(!active)
        }
    }
}

extension View {
    func waypointHealthPage(_ index: Int, selected: Int) -> some View {
        modifier(HealthPage(active: selected == index))
    }

    @ViewBuilder
    func waypointGlass() -> some View {
        let shape = RoundedRectangle(cornerRadius: NoopMetrics.cardRadius, style: .continuous)
        if #available(iOS 26.0, *) {
            glassEffect(.regular.interactive(), in: shape)
        } else {
            background(.thinMaterial, in: shape)
        }
    }
}
