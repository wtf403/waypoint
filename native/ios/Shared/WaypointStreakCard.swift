import SwiftUI

/// No live account data. The future owner-approved store provides this snapshot.
struct StreakSummary: Equatable, Sendable {
    let completed: Int?
    let total: Int?
    let streakDays: Int?
    let demo: Bool

    static let disconnected = StreakSummary(completed: nil, total: nil, streakDays: nil, demo: false)
    static let sampleStart = StreakSummary(completed: 0, total: 16, streakDays: 6, demo: true)
    static let sampleBefore = StreakSummary(completed: 9, total: 16, streakDays: 6, demo: true)
    static let sample = StreakSummary(completed: 10, total: 16, streakDays: 7, demo: true)
    static let sampleComplete = StreakSummary(completed: 16, total: 16, streakDays: 7, demo: true)

    var validCounts: Bool {
        guard let completed, let total else { return false }
        return completed >= 0 && total >= 0 && completed <= total
    }
    var connected: Bool { validCounts }
    var doneText: String { connected ? String(completed!) : "—" }
    var totalText: String { connected ? String(total!) : "—" }
    var streakText: String { streakDays.map(String.init) ?? "—" }
    var progress: Double {
        guard connected, let completed, let total, total > 0 else { return 0 }
        return Double(completed) / Double(total)
    }
    var completedToday: Bool { connected && (total ?? 0) > 0 && completed == total }
    var accessibilityValue: String {
        guard connected else { return "Waypoint, not connected. Today's progress and streak unavailable." }
        return "\(demo ? "Demo data. " : "")Waypoint, \(doneText) of \(totalText) today, \(streakDays.map { String($0) + " day streak" } ?? "streak unavailable")."
    }
}

struct StreakWidgetCard: View {
    let summary: StreakSummary
    let medium: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.colorScheme) private var scheme
    private var motion: Animation? { reduceMotion ? nil : .easeOut(duration: 0.5) }
    static var background: Color { Color.primary.opacity(0.045) }
    private var bright: Color { scheme == .dark ? Color(red: 1, green: 0.66, blue: 0.19) : Color(red: 0.91, green: 0.35, blue: 0.04) }
    private var accent: Color { (summary.streakDays ?? 0) > 0 ? bright : .secondary }
    var body: some View {
        Group {
            if medium {
                HStack(spacing: 14) {
                    VStack(alignment: .leading, spacing: 1) { streakNumber; Text("day streak").font(.system(size: 14, weight: .semibold, design: .rounded)).foregroundStyle(.secondary); Spacer(minLength: 5); today }
                    Spacer(minLength: 0)
                    flame(size: 83)
                }
            } else {
                VStack(alignment: .leading, spacing: 1) {
                    HStack(alignment: .center, spacing: 4) { streakNumber; Spacer(minLength: 0); flame(size: 42) }
                    Text("day streak").font(.system(size: 13, weight: .semibold, design: .rounded)).foregroundStyle(.secondary)
                    Spacer(minLength: 2)
                    today
                }
            }
        }
        .padding(15)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(summary.accessibilityValue)
        .transaction { if reduceMotion { $0.animation = nil } }
    }
    private var streakNumber: some View {
        Text(summary.streakText)
            .font(.system(size: medium ? 66 : 53, weight: .heavy, design: .rounded))
            .monospacedDigit().lineLimit(1).minimumScaleFactor(0.48)
            .foregroundStyle(accent)
            .contentTransition(.numericText(value: Double(summary.streakDays ?? 0)))
            .animation(motion, value: summary.streakDays)
    }
    private func flame(size: CGFloat) -> some View {
        Image(systemName: "flame.fill")
            .font(.system(size: size, weight: .regular))
            .foregroundStyle(accent)
            .scaleEffect(summary.completedToday ? 1.08 : 1)
            .animation(motion, value: summary.completedToday)
            .accessibilityHidden(true)
    }
    private var today: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text("\(summary.doneText)/\(summary.totalText)").font(.system(size: 19, weight: .bold, design: .rounded)).monospacedDigit()
                    .contentTransition(.numericText(value: Double(summary.completed ?? 0)))
                    .animation(motion, value: summary.completed)
                Spacer(minLength: 0)
                Text("today").font(.system(size: 12, weight: .medium)).foregroundStyle(.secondary)
            }
            GeometryReader { proxy in
                ZStack(alignment: .leading) {
                    Capsule().fill(Color.primary.opacity(0.10))
                    Capsule().fill(summary.connected ? bright : .clear).frame(width: proxy.size.width * summary.progress)
                }.animation(motion, value: summary.progress)
            }.frame(height: 5).accessibilityHidden(true)
        }
    }
}
