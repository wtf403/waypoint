import SwiftUI
import StrandDesign

struct WaypointObservationTime: View {
    let date: Date

    var body: some View {
        Text("Updated \(date.formatted(date: .omitted, time: .shortened))")
            .font(StrandFont.caption)
            .foregroundStyle(StrandPalette.textSecondary)
    }
}

struct WaypointHabitList: View {
    let records: WaypointHabitRecords

    var body: some View {
        if records.rows.isEmpty {
            Text("No habits in the selected list", tableName: "WaypointRecords")
                .font(StrandFont.subhead)
        } else {
            Text("Current records only", tableName: "WaypointRecords").font(StrandFont.headline)
            ForEach(records.rows) { row in
                WaypointRecordRow(title: row.title, done: row.recordCompleted, due: row.dueDate)
                    .padding(.leading, CGFloat(row.depth) * NoopMetrics.space2)
            }
        }
        WaypointObservationTime(date: records.observedAt)
    }
}

private struct WaypointRecordRow: View {
    let title: String
    let done: Bool
    let due: String?
    var criterion: String?
    var next = false

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: NoopMetrics.space2) {
            Image(systemName: done ? "checkmark.circle.fill" : "circle")
                .accessibilityLabel(done ? Text("Done") : Text("Open"))
            VStack(alignment: .leading, spacing: NoopMetrics.space1) {
                if next { Text("Next").font(StrandFont.caption) }
                Text(verbatim: title).font(StrandFont.body)
                if let criterion {
                    Text(verbatim: criterion)
                        .font(StrandFont.subhead)
                        .foregroundStyle(StrandPalette.textSecondary)
                }
                if let due {
                    Text("Due \(due)", tableName: "WaypointRecords")
                        .font(StrandFont.caption).foregroundStyle(StrandPalette.textSecondary)
                }
            }
        }
        .accessibilityElement(children: .combine)
    }
}

struct WaypointGoalList: View {
    let goals: WaypointGoals

    var body: some View {
        if goals.truncated {
            Text("Partial list · \(goals.items.count) shown", tableName: "WaypointRecords")
                .font(StrandFont.subhead)
                .foregroundStyle(StrandPalette.textSecondary)
        } else if goals.items.isEmpty {
            Text("No active goals", tableName: "WaypointRecords")
        }
        ForEach(goals.items) { goal in
            VStack(alignment: .leading, spacing: NoopMetrics.space2) {
                Text(verbatim: goal.title).font(StrandFont.headline)
                if let target = goal.targetDate {
                    Text("Target \(target)", tableName: "WaypointRecords")
                        .font(StrandFont.subhead).foregroundStyle(StrandPalette.textSecondary)
                }
                if goal.total == 0 {
                    Text("No milestones", tableName: "WaypointRecords")
                        .font(StrandFont.subhead).foregroundStyle(StrandPalette.textSecondary)
                } else {
                    ProgressView(value: Double(goal.done), total: Double(goal.total))
                        .tint(StrandPalette.textPrimary)
                        .accessibilityHidden(true)
                    DisclosureGroup {
                        VStack(alignment: .leading, spacing: NoopMetrics.rowSpacing) {
                            ForEach(goal.milestones) { milestone in
                                WaypointRecordRow(title: milestone.title, done: milestone.done, due: milestone.dueDate,
                                                  criterion: milestone.completionCriterion, next: milestone.id == goal.nextID)
                            }
                            if goal.milestones.count < goal.total {
                                Text("Showing \(goal.milestones.count) of \(goal.total) milestones", tableName: "WaypointRecords")
                                    .font(StrandFont.caption)
                                    .foregroundStyle(StrandPalette.textSecondary)
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.top, NoopMetrics.space2)
                    } label: {
                        Text("\(goal.done) of \(goal.total) milestones complete", tableName: "WaypointRecords")
                            .font(StrandFont.subhead)
                            .monospacedDigit()
                    }
                }
            }
            .waypointProjectionCard()
        }
    }
}

struct WaypointMemoryList: View {
    let previews: WaypointMemorySelection.Previews

    var body: some View {
        ForEach(previews.excerpts.indices, id: \.self) { index in
            Text(verbatim: previews.excerpts[index])
                .font(StrandFont.body)
                .waypointProjectionCard()
        }
    }
}

struct WaypointLibraryList: View {
    let library: WaypointLearningLibrary

    var body: some View {
        WaypointObservationTime(date: library.observedAt)
        if library.folders.isEmpty {
            Text("No learning folders", tableName: "WaypointRecords")
        }
        ForEach(library.folders) { folder in
            DisclosureGroup {
                VStack(alignment: .leading, spacing: NoopMetrics.rowSpacing) {
                    if folder.items.isEmpty {
                        Text("This folder is empty", tableName: "WaypointRecords")
                            .font(StrandFont.subhead).foregroundStyle(StrandPalette.textSecondary)
                    }
                    ForEach(folder.items) { item in
                        VStack(alignment: .leading, spacing: NoopMetrics.space1) {
                            Text(verbatim: item.title).font(StrandFont.body)
                            HStack(spacing: NoopMetrics.space2) {
                                if item.kind == .course {
                                    Text("Course", tableName: "WaypointRecords")
                                } else {
                                    Text("Link", tableName: "WaypointRecords")
                                }
                                Text(verbatim: item.host)
                            }
                            .font(StrandFont.caption)
                            .foregroundStyle(StrandPalette.textSecondary)
                        }
                        .accessibilityElement(children: .combine)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, NoopMetrics.space2)
            } label: {
                Label {
                    Text(verbatim: folder.title).font(StrandFont.headline)
                } icon: {
                    Image(systemName: "folder")
                }
            }
            .waypointProjectionCard()
        }
    }
}

private extension View {
    func waypointProjectionCard() -> some View {
        frame(maxWidth: .infinity, alignment: .leading)
            .padding(NoopMetrics.cardPadding)
            .background(NoopPanelSurface())
    }
}
