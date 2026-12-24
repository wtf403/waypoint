import SwiftUI

@main
struct WaypointCompanionApp: App {
    var body: some Scene { WindowGroup { CompanionHome() } }
}

private struct CompanionHome: View {
    @StateObject private var connection = ConnectionModel()
    @State private var demo = false
    @State private var demoStage = 1
    var summary: StreakSummary {
        guard demo else { return connection.summary }
        return demoStage == 0 ? .sampleStart : demoStage == 2 ? .sampleComplete : .sample
    }
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                VStack(alignment: .leading, spacing: 8) {
                    Text("WAYPOINT").font(.system(.caption, design: .rounded, weight: .heavy)).tracking(1.8).foregroundStyle(.orange)
                    Text("Today, at a glance.").font(.system(size: 34, weight: .bold, design: .rounded))
                    Text("A native Home Screen widget for your checklist and habit streak.").foregroundStyle(.secondary)
                }
                Toggle("Preview fictional data", isOn: $demo)
                    .tint(.orange)
                    .accessibilityHint("Changes only the preview in this screen, not your actual Home Screen widget.")
                if demo {
                    Picker("Fictional stage", selection: $demoStage) {
                        Text("Start").tag(0)
                        Text("Progress").tag(1)
                        Text("Complete").tag(2)
                    }.pickerStyle(.segmented)
                }
                VStack(alignment: .leading, spacing: 10) {
                    Text("Small").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                    preview(medium: false)
                    Text("Medium").font(.caption.weight(.semibold)).foregroundStyle(.secondary)
                    preview(medium: true)
                }
                VStack(alignment: .leading, spacing: 12) {
                    Text("Apple data").font(.headline)
                    Text("Apple requires full-access permission to read Reminders or Calendar. Waypoint only reads selected sources after your action; it never edits them or uploads anything.")
                        .font(.subheadline).foregroundStyle(.secondary)
                    Button("Choose reminder lists") { Task { await connection.connect(.reminder) } }.disabled(connection.busy)
                    ForEach(connection.lists) { choice in
                        Button { connection.toggleList(choice.id) } label: { Label(choice.title, systemImage: connection.selectedLists.contains(choice.id) ? "checkmark.circle.fill" : "circle") }
                            .disabled(connection.busy)
                    }
                    Button("Load today's reminder choices") { Task { await connection.loadTodayItems() } }.disabled(connection.busy || connection.selectedLists.isEmpty)
                    ForEach(connection.items) { item in
                        Button { connection.toggleItem(item.id) } label: { Label(item.title, systemImage: connection.selectedItems.contains(item.id) ? "checkmark.circle.fill" : "circle") }.disabled(connection.busy)
                    }
                    Divider()
                    Button("Choose calendars") { Task { await connection.connect(.event) } }.disabled(connection.busy)
                    ForEach(connection.calendars) { choice in
                        Button { connection.toggleCalendar(choice.id) } label: { Label(choice.title, systemImage: connection.selectedCalendars.contains(choice.id) ? "checkmark.circle.fill" : "circle") }.disabled(connection.busy)
                    }
                    Button("Confirm my complete selected checklist and refresh") { connection.confirmAndRefresh() }.buttonStyle(.borderedProminent).disabled(connection.busy || connection.selectedItems.isEmpty)
                    Text(connection.message).font(.caption).foregroundStyle(.secondary)
                    ForEach(connection.schedule, id: \.id) { row in Text(row.title).font(.subheadline) }
                    Button("Clear local selections", role: .destructive) { connection.disconnect() }.disabled(connection.busy)
                    Divider()
                    Text("How to add it").font(.headline)
                    Text("After an authorized installation on an iPhone, press and hold the Home Screen, choose Add Widget, find Waypoint Today, and select small or medium.")
                        .font(.subheadline).foregroundStyle(.secondary)
                }
                .padding(16)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 18))
            }.padding(22)
        }
        .background(Color(uiColor: .systemBackground))
    }
    func preview(medium: Bool) -> some View {
        StreakWidgetCard(summary: summary, medium: medium)
            .frame(width: medium ? 338 : 158, height: 158)
            .background(StreakWidgetCard.background)
            .clipShape(RoundedRectangle(cornerRadius: 25, style: .continuous))
    }
}
