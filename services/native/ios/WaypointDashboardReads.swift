import SwiftUI
import StrandDesign

func waypointReadAction(_ key: String.LocalizationValue) -> LocalizedStringKey {
    LocalizedStringKey(String(localized: key, table: "WaypointRecords"))
}

struct WaypointSelectedRead<Value: WaypointProjection>: Identifiable, Sendable {
    let id = UUID()
    let expires: Date
    fileprivate let load: @Sendable (Date) async throws -> Value

    init(expires: Date, read: @escaping @Sendable () async throws -> Data) where Value: WaypointWireProjection {
        self.expires = expires
        load = { started in
            let data = try await read()
            try Task.checkCancellation()
            return try Value(data, started: started)
        }
    }

    fileprivate init(selection: WaypointMemorySelection, metadataExpiry: Date,
                     reader: WaypointMemoryReads.Previews) where Value == WaypointMemorySelection.Previews {
        expires = min(selection.expires, metadataExpiry, reader.expires)
        load = { _ in try await selection.previews(using: reader.read) }
    }
}

struct WaypointMemoryReads: Sendable {
    struct Previews: Identifiable, Sendable {
        let id = UUID()
        let expires: Date
        let read: @Sendable ([String]) async throws -> Data
    }

    let metadata: WaypointSelectedRead<WaypointMemorySelection>
    let previews: Previews?
}

struct WaypointDashboardReads: EnvironmentKey, Sendable {
    static let defaultValue = Self()
    var habits: WaypointSelectedRead<WaypointHabitRecords>?
    var goals: WaypointSelectedRead<WaypointGoals>?
    var memory: WaypointMemoryReads?
    var learning: WaypointSelectedRead<WaypointLearningLibrary>?
}

extension EnvironmentValues {
    var waypointDashboardReads: WaypointDashboardReads {
        get {
            #if WAYPOINT_CONNECTED
            self[WaypointDashboardReads.self]
            #else
            WaypointDashboardReads.defaultValue
            #endif
        }
        set { self[WaypointDashboardReads.self] = newValue }
    }
}

struct WaypointReadPanel<Value: WaypointProjection, Content: View>: View {
    let source: WaypointSelectedRead<Value>
    let action: LocalizedStringKey
    let identifier: String
    @ViewBuilder let content: (Value) -> Content
    @Environment(\.scenePhase) private var phase
    @State private var request: UUID?
    @State private var outcome: Result<Value, WaypointProjectionIssue>?
    @State private var deadline: ContinuousClock.Instant?

    var body: some View {
        VStack(alignment: .leading, spacing: NoopMetrics.gap) {
            if phase == .active {
                if source.expires <= .now {
                    issue(.expired)
                } else {
                    controls
                    switch outcome {
                    case .success(let value):
                        if value.expires > .now {
                            content(value).privacySensitive()
                        } else {
                            issue(.expired)
                        }
                    case .failure(let failure): issue(failure)
                    case nil: EmptyView()
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .task(id: request) {
            guard let request, phase == .active, !Task.isCancelled else { return }
            let clock = ContinuousClock()
            let start = clock.now
            let now = Date.now
            guard now < source.expires else { expire(); return }
            deadline = start + .seconds(min(60, source.expires.timeIntervalSince(now)))
            do {
                let value = try await source.load(now)
                guard !Task.isCancelled, self.request == request, phase == .active else { return }
                let expires = min(source.expires, value.expires)
                let end = start + .seconds(expires.timeIntervalSince(now))
                guard end > clock.now, expires > .now else { expire(); return }
                deadline = end
                outcome = .success(value)
            } catch {
                guard !Task.isCancelled, self.request == request else { return }
                deadline = nil
                outcome = .failure(error as? WaypointProjectionIssue ?? .unavailable)
            }
        }
        .task(id: deadline) {
            guard let deadline else { return }
            do { try await Task.sleep(until: deadline, clock: .continuous) } catch { return }
            if self.deadline == deadline { expire() }
        }
        .onDisappear(perform: clear)
        .onChange(of: phase) { _, next in
            if next != .active { clear() }
        }
    }

    @ViewBuilder
    private var controls: some View {
        HStack(spacing: NoopMetrics.space2) {
            if request != nil && outcome == nil {
                ProgressView().frame(maxWidth: .infinity)
            } else {
                Button {
                    clear()
                    request = UUID()
                } label: {
                    Label(outcome == nil ? action : "Refresh", systemImage: outcome == nil ? "eye" : "arrow.clockwise")
                        .font(StrandFont.headline)
                        .frame(maxWidth: .infinity, minHeight: NoopMetrics.controlHeight)
                        .waypointGlass()
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier(identifier)
            }
            if request != nil {
                Button(action: clear) {
                    Label("Close", systemImage: "xmark")
                        .labelStyle(.iconOnly)
                        .font(StrandFont.headline)
                        .frame(width: NoopMetrics.controlHeight, height: NoopMetrics.controlHeight)
                        .waypointGlass()
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("\(identifier).close")
            }
        }
    }

    private func issue(_ failure: WaypointProjectionIssue) -> some View {
        let message: LocalizedStringKey
        switch failure {
        case .disconnected: message = "Not connected"
        case .unauthorized: message = waypointReadAction("Access unavailable")
        case .unmapped: message = waypointReadAction("No habits list selected")
        case .expired: message = waypointReadAction("Data expired")
        case .invalid: message = waypointReadAction("Invalid response")
        case .unavailable: message = "Not available"
        }
        return Text(message).font(StrandFont.subhead).foregroundStyle(StrandPalette.textSecondary)
    }

    private func clear() {
        request = nil
        deadline = nil
        outcome = nil
    }

    private func expire() {
        clear()
        outcome = .failure(.expired)
    }
}

struct WaypointSelectedDestination: View {
    let section: WaypointSection
    let active: Bool
    @Environment(\.waypointDashboardReads) private var reads

    var body: some View {
        Group {
            if active {
                switch section {
                case .goals:
                    if let source = reads.goals {
                        page(source, action: waypointReadAction("Show goals")) { WaypointGoalList(goals: $0) }
                    } else { disconnected }
                case .memory:
                    if let source = reads.memory {
                        page(source.metadata, action: waypointReadAction("Show selection")) { selection in
                            if selection.count == 0 {
                                Text("No memories selected", tableName: "WaypointRecords")
                            } else {
                                Text("\(selection.count) selected", tableName: "WaypointRecords")
                                if let reader = source.previews {
                                    let previews = WaypointSelectedRead<WaypointMemorySelection.Previews>(
                                        selection: selection, metadataExpiry: source.metadata.expires, reader: reader
                                    )
                                    WaypointReadPanel(source: previews, action: waypointReadAction("Show selected previews"),
                                                      identifier: "waypoint.memory.previews") {
                                        WaypointMemoryList(previews: $0)
                                    }
                                    .id(reader.id)
                                } else {
                                    Text("Previews unavailable", tableName: "WaypointRecords").font(StrandFont.subhead)
                                }
                            }
                        }
                    } else { disconnected }
                case .learning:
                    if let source = reads.learning {
                        page(source, action: waypointReadAction("Show library")) { WaypointLibraryList(library: $0) }
                    } else { disconnected }
                default: EmptyView()
                }
            }
        }
        .background(StrandPalette.surfaceBase.ignoresSafeArea())
    }

    private var disconnected: some View {
        WaypointProviderView(section: section)
    }

    private func page<Value: WaypointProjection, Content: View>(
        _ source: WaypointSelectedRead<Value>, action: LocalizedStringKey, @ViewBuilder content: @escaping (Value) -> Content
    ) -> some View {
        ScrollView {
            WaypointReadPanel(source: source, action: action, identifier: "waypoint.\(section.rawValue).read", content: content)
                .id(source.id)
                .screenPadding()
                .padding(.vertical, NoopMetrics.space3)
        }
        .navigationTitle(section.label)
        .font(StrandFont.body)
        .foregroundStyle(StrandPalette.textPrimary)
    }
}
