import SwiftUI
import StrandDesign

struct WaypointReminders: View {
    let active: Bool
    @Environment(\.waypointAgendaReads) private var reads

    var body: some View {
        NavigationStack {
            if active, let source = reads.reminders {
                ScrollView {
                    WaypointReadPanel(source: source,
                                      action: LocalizedStringKey(String(localized: "Show reminders", table: "WaypointAgenda")),
                                      identifier: "waypoint.tasks.read") { projection in
                        ReminderResults(projection: projection)
                    }
                    .id(source.id)
                    .screenPadding()
                    .padding(.vertical, NoopMetrics.space3)
                }
                .background(StrandPalette.surfaceBase.ignoresSafeArea())
                .navigationTitle(WaypointSection.reminders.label)
            } else if active {
                WaypointProviderView(section: .reminders)
            }
        }
    }
}

private struct ReminderResults: View {
    let projection: WaypointRemindersProjection
    @State private var itemsExpired = false

    var body: some View {
        Group {
            if let items = projection.items, !itemsExpired, items.snapshot.fresh {
                ReminderRecords(items: items)
                    .environment(\.calendar, items.snapshot.calendar)
                    .environment(\.timeZone, items.snapshot.calendar.timeZone)
                    .task(id: items.snapshot.deadline) {
                        do { try await Task.sleep(until: items.snapshot.deadline, clock: .continuous) }
                        catch { return }
                        itemsExpired = true
                    }
            } else {
                VStack(alignment: .leading, spacing: NoopMetrics.space2) {
                    if projection.itemsExpired || projection.items != nil {
                        Text("Reminder data expired", tableName: "WaypointAgenda")
                    } else {
                        Text("Reminders unavailable", tableName: "WaypointAgenda")
                    }
                    if let progress = projection.aggregate, progress.snapshot.fresh {
                        Text("Selected lists", tableName: "WaypointAgenda").font(StrandFont.headline)
                        HStack(spacing: NoopMetrics.space2) {
                            Text("Today")
                            Text(verbatim: progress.snapshot.calendar.timeZone.identifier)
                        }
                        HStack(spacing: NoopMetrics.space2) {
                            Text("Completed", tableName: "WaypointAgenda")
                            Text(verbatim: "\(progress.done) / \(progress.total)").font(StrandFont.bodyNumber)
                        }
                        if let streak = progress.streakDays {
                            HStack(spacing: NoopMetrics.space2) {
                                Text("Streak")
                                Text(streak, format: .number).font(StrandFont.bodyNumber)
                            }
                        }
                    }
                }
                .font(StrandFont.subhead)
                .foregroundStyle(StrandPalette.textSecondary)
            }
        }
    }
}

private struct ReminderRecords: View {
    enum Filter: CaseIterable {
        case open, today, completed, all

        var label: Text {
            switch self {
            case .open: Text("Open", tableName: "WaypointAgenda")
            case .today: Text("Today")
            case .completed: Text("Completed", tableName: "WaypointAgenda")
            case .all: Text("All")
            }
        }

        func matches(_ node: WaypointRemindersProjection.Node) -> Bool {
            switch self {
            case .open: !node.done
            case .today: !node.done && node.reminder.group == .today
            case .completed: node.done
            case .all: true
            }
        }
    }

    let items: WaypointRemindersProjection.Items
    @State private var filter = Filter.open
    @State private var selection: String?
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        VStack(alignment: .leading, spacing: NoopMetrics.gap) {
            if let lists = items.lists {
                Picker(selection: $selection) {
                    Text("All lists", tableName: "WaypointAgenda").tag(String?.none)
                    ForEach(lists) { list in Text(verbatim: list.title).tag(Optional(list.id)) }
                } label: {
                    Text("Selected lists", tableName: "WaypointAgenda")
                }
                .pickerStyle(.menu)
                .accessibilityIdentifier("waypoint.tasks.lists")
            }
            if typeSize.isAccessibilitySize {
                filters.pickerStyle(.menu)
            } else {
                filters.pickerStyle(.segmented)
            }
            if let lists = items.lists {
                hierarchy(lists)
            } else {
                flatRows
            }
            VStack(alignment: .leading, spacing: NoopMetrics.space1) {
                Text("Selected lists only. Coverage is unverified.", tableName: "WaypointAgenda")
                Text(verbatim: items.snapshot.calendar.timeZone.identifier)
            }
            .font(StrandFont.caption)
            .foregroundStyle(StrandPalette.textSecondary)
        }
    }

    private var filters: some View {
        Picker(selection: $filter) {
            ForEach(Filter.allCases, id: \.self) { option in
                if items.lists != nil || option == .open || option == .today {
                    option.label.tag(option)
                }
            }
        } label: {
            WaypointSection.reminders.label
        }
        .accessibilityIdentifier("waypoint.tasks.filter")
    }

    @ViewBuilder
    private var flatRows: some View {
        let rows = items.rows.filter { filter == .open || $0.reminder.group == .today }
        if items.truncated {
            Text("Only the first 30 open reminders were returned.", tableName: "WaypointAgenda")
                .font(StrandFont.subhead)
        }
        if rows.isEmpty {
            empty
        } else {
            ForEach(WaypointRemindersProjection.Group.allCases, id: \.self) { group in
                let matches = rows.filter { $0.reminder.group == group }
                if !matches.isEmpty {
                    section(group.label) {
                        ForEach(matches.indices, id: \.self) { index in
                            let row = matches[index]
                            ReminderLine(reminder: row.reminder, done: false, listTitle: row.listTitle)
                        }
                    }
                }
            }
        }
    }

    @ViewBuilder
    private func hierarchy(_ lists: [WaypointRemindersProjection.ReminderList]) -> some View {
        let selected = lists.filter { selection == nil || $0.id == selection }
        if !selected.contains(where: { $0.nodes.contains(where: filter.matches) }) {
            empty
        } else {
            ForEach(selected) { list in
                let visible = visibleNodes(in: list)
                if !visible.isEmpty {
                    section(Text(verbatim: list.title)) {
                        ForEach(visible) { node in
                            ReminderLine(reminder: node.reminder, done: node.done, listTitle: nil)
                                .foregroundStyle(filter.matches(node) ? StrandPalette.textPrimary : StrandPalette.textSecondary)
                                .padding(.leading, CGFloat(node.depth) * NoopMetrics.space3)
                        }
                    }
                }
            }
        }
    }

    private func visibleNodes(in list: WaypointRemindersProjection.ReminderList) -> [WaypointRemindersProjection.Node] {
        var visible = Set<String>()
        for node in list.nodes.reversed() where filter.matches(node) || visible.contains(node.id) {
            visible.insert(node.id)
            if let parent = node.parentKey { visible.insert(parent) }
        }
        return list.nodes.filter { visible.contains($0.id) }
    }

    private func section<Rows: View>(_ title: Text, @ViewBuilder rows: () -> Rows) -> some View {
        VStack(alignment: .leading, spacing: NoopMetrics.space3) {
            title.font(StrandFont.headline).accessibilityAddTraits(.isHeader)
            rows()
        }
        .padding(NoopMetrics.cardPadding)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(NoopPanelSurface())
    }

    private var empty: some View {
        Text("No matching reminders were returned.", tableName: "WaypointAgenda")
            .font(StrandFont.subhead)
            .foregroundStyle(StrandPalette.textSecondary)
    }
}

private extension WaypointRemindersProjection.Group {
    var label: Text {
        switch self {
        case .overdue: Text("Overdue", tableName: "WaypointAgenda")
        case .today: Text("Today")
        case .upcoming: Text("Upcoming", tableName: "WaypointAgenda")
        case .undated: Text("No due date", tableName: "WaypointAgenda")
        }
    }
}

private struct ReminderLine: View {
    let reminder: WaypointRemindersProjection.Reminder
    let done: Bool
    let listTitle: String?

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: NoopMetrics.space2) {
            Image(systemName: done ? "checkmark.circle.fill" : "circle")
                .accessibilityLabel(done ? ReminderRecords.Filter.completed.label : ReminderRecords.Filter.open.label)
            VStack(alignment: .leading, spacing: NoopMetrics.space1) {
                Text(verbatim: reminder.title).strikethrough(done)
                if let listTitle {
                    Text(verbatim: listTitle).font(StrandFont.caption).foregroundStyle(StrandPalette.textSecondary)
                }
                if let due = reminder.dueDate {
                    HStack(spacing: NoopMetrics.space1) {
                        if listTitle == nil && !done { reminder.group.label }
                        Text(due, format: .dateTime.month().day().year())
                    }
                    .font(StrandFont.caption)
                    .foregroundStyle(StrandPalette.textSecondary)
                }
            }
        }
        .font(StrandFont.body)
        .accessibilityElement(children: .combine)
    }
}
