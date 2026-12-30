import Combine
import SwiftUI
import StrandDesign

struct WaypointCalendar: View {
    let active: Bool
    @Environment(\.waypointAgendaReads) private var reads
    @Environment(\.scenePhase) private var phase
    @State private var today = Date.now
    @State private var selection: DateComponents?
    @State private var period: WaypointCalendarPeriod = .month
    @State private var marks: CalendarMarks?
    private let columns = Array(repeating: GridItem(.flexible(), spacing: 0), count: 7)
    private var currentMarks: CalendarMarks? {
        guard active, phase == .active, let marks, marks.source == reads.calendar?.id, marks.expires > .now else { return nil }
        return marks
    }
    private var calendar: Calendar { currentMarks?.calendar ?? WaypointCalendarPeriod.calendar }
    private var date: Date { selectedDate(in: calendar) }

    private func selectedDate(in calendar: Calendar) -> Date {
        selection.flatMap { calendar.date(from: $0) } ?? today
    }

    private func select(_ day: Date) {
        selection = calendar.dateComponents([.year, .month, .day], from: day)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: NoopMetrics.space4) {
                    Picker("Calendar", selection: $period) {
                        Text("Month", tableName: "Waypoint").tag(WaypointCalendarPeriod.month)
                        Text("Week", tableName: "Waypoint").tag(WaypointCalendarPeriod.week)
                        Text("Day").tag(WaypointCalendarPeriod.day)
                    }
                    .pickerStyle(.segmented)
                    VStack(spacing: NoopMetrics.space2) {
                        controls
                        if period != .day {
                            dateGrid
                        }
                    }
                    .padding(NoopMetrics.space3)
                    .background(NoopPanelSurface())
                    if period != .day {
                        Text(date, format: .dateTime.weekday(.wide).month(.wide).day())
                            .font(StrandFont.headline)
                    }
                    agenda
                        .onPreferenceChange(CalendarMarksKey.self) { next in
                            marks = next
                            if next != nil { today = .now }
                        }
                }
                .screenPadding()
                .padding(.vertical, NoopMetrics.space3)
            }
            .background(StrandPalette.surfaceBase.ignoresSafeArea())
            .navigationTitle("Calendar")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Today") {
                        today = .now
                        selection = nil
                    }
                    .accessibilityIdentifier("waypoint.calendar.today")
                }
            }
        }
        .environment(\.calendar, calendar)
        .environment(\.timeZone, calendar.timeZone)
        .onAppear { today = .now }
        .onChange(of: active) { _, visible in
            if visible { today = .now } else { marks = nil }
        }
        .onChange(of: phase) { _, next in
            if next == .active { today = .now } else { marks = nil }
        }
        .onReceive(NotificationCenter.default.publisher(for: .NSCalendarDayChanged)) { _ in today = .now }
    }

    @ViewBuilder
    private var agenda: some View {
        if active, let source = reads.calendar {
            WaypointReadPanel(source: source,
                              action: LocalizedStringKey(String(localized: "Show events", table: "WaypointAgenda")),
                              identifier: "waypoint.calendar.read") { projection in
                DayAgenda(projection: projection, date: selectedDate(in: projection.calendar))
                    .environment(\.calendar, projection.calendar)
                    .environment(\.timeZone, projection.calendar.timeZone)
                    .preference(key: CalendarMarksKey.self,
                                value: CalendarMarks(source: source.id, expires: min(source.expires, projection.expires),
                                                     calendar: projection.calendar, days: projection.eventDays))
            }
            .id(source.id)
        } else if active {
            Label("Not connected", systemImage: "calendar.badge.exclamationmark")
                .font(StrandFont.subhead)
                .foregroundStyle(StrandPalette.textSecondary)
        }
    }

    private var controls: some View {
        HStack(spacing: NoopMetrics.space1) {
            stepButton(forward: false)
            Group {
                if period == .day {
                    Text(date, format: .dateTime.weekday(.wide).month(.wide).day().year())
                } else {
                    Text(date, format: .dateTime.month(.wide).year())
                }
            }
            .font(StrandFont.headline)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
            .accessibilityIdentifier("waypoint.calendar.heading")
            stepButton(forward: true)
        }
    }

    private func stepButton(forward: Bool) -> some View {
        Button {
            select(period.step(forward ? 1 : -1, from: date, calendar: calendar))
        } label: {
            Image(systemName: forward ? "chevron.forward" : "chevron.backward")
                .font(StrandFont.headline)
                .frame(width: NoopMetrics.controlHeight, height: NoopMetrics.controlHeight)
                .contentShape(Rectangle())
        }
        .accessibilityLabel(stepLabel(forward: forward))
        .accessibilityIdentifier(forward ? "waypoint.calendar.next" : "waypoint.calendar.previous")
    }

    private func stepLabel(forward: Bool) -> Text {
        switch period {
        case .month:
            return forward ? Text("Next month", tableName: "Waypoint") : Text("Previous month", tableName: "Waypoint")
        case .week:
            return forward ? Text("Next week") : Text("Previous week")
        case .day:
            return forward ? Text("Next day") : Text("Previous day")
        }
    }

    private var dateGrid: some View {
        let dates = period.dates(containing: date, calendar: calendar)
        return LazyVGrid(columns: columns, spacing: NoopMetrics.space1) {
            ForEach(dates.prefix(7).indices, id: \.self) { index in
                Text(dates[index], format: .dateTime.weekday(.short))
                    .font(StrandFont.caption)
                    .foregroundStyle(StrandPalette.textSecondary)
                    .accessibilityHidden(true)
            }
            ForEach(dates, id: \.self) { day in
                let selected = calendar.isDate(day, inSameDayAs: date)
                let inMonth = calendar.isDate(day, equalTo: date, toGranularity: .month)
                let hasEvents = currentMarks?.days.contains(calendar.startOfDay(for: day)) == true
                Button { select(day) } label: {
                    Text(day, format: .dateTime.day())
                        .font(calendar.isDate(day, inSameDayAs: today) ? StrandFont.headline : StrandFont.bodyNumber)
                        .foregroundStyle(inMonth ? StrandPalette.textPrimary : StrandPalette.textTertiary)
                        .frame(maxWidth: .infinity, minHeight: NoopMetrics.space10)
                        .background {
                            if selected {
                                Circle().strokeBorder(StrandPalette.textPrimary, lineWidth: NoopMetrics.hairlineWidth)
                            }
                        }
                        .overlay(alignment: .bottom) {
                            if hasEvents {
                                Circle().fill(StrandPalette.textPrimary)
                                    .frame(width: NoopMetrics.space1, height: NoopMetrics.space1)
                                    .padding(.bottom, NoopMetrics.space1)
                                    .privacySensitive()
                            }
                        }
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(Text(day, format: .dateTime.weekday(.wide).month(.wide).day().year()))
                .accessibilityValue(hasEvents ? Text("Event") : Text(verbatim: ""))
                .accessibilityAddTraits(selected ? .isSelected : [])
            }
        }
    }
}

private struct CalendarMarks: Equatable {
    let source: UUID
    let expires: Date
    let calendar: Calendar
    let days: Set<Date>
}

private struct CalendarMarksKey: PreferenceKey {
    static let defaultValue: CalendarMarks? = nil
    static func reduce(value: inout CalendarMarks?, nextValue: () -> CalendarMarks?) {
        value = nextValue() ?? value
    }
}

private struct DayAgenda: View {
    let projection: WaypointCalendarProjection
    let date: Date

    var body: some View {
        VStack(alignment: .leading, spacing: NoopMetrics.space3) {
            VStack(alignment: .leading, spacing: NoopMetrics.space1) {
                Text("Selected calendars · 7 days", tableName: "WaypointAgenda")
                Text(verbatim: projection.calendar.timeZone.identifier)
                if projection.truncated {
                    Text("Only the first 30 events were returned.", tableName: "WaypointAgenda")
                }
            }
            .font(StrandFont.caption)
            .foregroundStyle(StrandPalette.textSecondary)
            if let events = projection.events(on: date) {
                if events.isEmpty {
                    if projection.truncated {
                        Text("No events were returned for this day.", tableName: "WaypointAgenda")
                    } else {
                        Text("No events in the selected calendars.", tableName: "WaypointAgenda")
                    }
                } else {
                    ForEach(events) { event in
                        VStack(alignment: .leading, spacing: NoopMetrics.space2) {
                            Text(verbatim: event.title).font(StrandFont.headline)
                            eventTime(event)
                                .font(StrandFont.subhead)
                                .foregroundStyle(StrandPalette.textSecondary)
                        }
                        .padding(NoopMetrics.cardPadding)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(NoopPanelSurface())
                        .accessibilityElement(children: .combine)
                    }
                }
            } else {
                Text("Outside the available dates", tableName: "WaypointAgenda")
            }
        }
        .font(StrandFont.body)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    private func eventTime(_ event: WaypointCalendarProjection.Event) -> some View {
        if event.allDay {
            Text("All day", tableName: "WaypointAgenda")
            if let last = projection.calendar.date(byAdding: .day, value: -1, to: event.end), last > event.start {
                HStack(spacing: NoopMetrics.space1) {
                    Text(event.start, format: .dateTime.month().day().year())
                    Text(verbatim: "–")
                    Text(last, format: .dateTime.month().day().year())
                }
            }
        } else if event.start == event.end {
            time(event.start)
        } else {
            HStack(spacing: NoopMetrics.space2) {
                Text("Start")
                time(event.start)
            }
            HStack(spacing: NoopMetrics.space2) {
                Text("End")
                time(event.end)
            }
        }
    }

    private func time(_ instant: Date) -> Text {
        if projection.calendar.isDate(instant, inSameDayAs: date) {
            return Text(instant, format: .dateTime.hour().minute().timeZone())
        }
        return Text(instant, format: .dateTime.month().day().year().hour().minute().timeZone())
    }
}
