import Foundation

struct WaypointHabitRecords: WaypointWireProjection {
    struct Row: Identifiable, Sendable {
        let id: Int
        let title: String
        let dueDate: String?
        let recordCompleted: Bool
        let depth: Int
    }

    let observedAt: Date
    let expires: Date
    let rows: [Row]

    init(_ data: Data, started: Date) throws {
        let result = try WaypointFields(data, limit: 65_536)
        guard try result.integer("schemaVersion", in: 1...1) == 1,
              try result.string("kind") == "waypoint.my-habits" else { throw WaypointProjectionIssue.invalid }
        try result.ready(["schemaVersion", "kind"])
        try result.require(["schemaVersion", "kind", "status", "source", "coverage", "occurrenceCoverage",
                            "observedAt", "timeZone", "day", "expiresInMs", "rows"])
        guard try result.string("source") == "selected-apple-reminders",
              try result.string("coverage") == "current-records-only",
              try result.string("occurrenceCoverage") == "unknown" else { throw WaypointProjectionIssue.invalid }
        let observation = try result.observation(started: started)
        observedAt = observation.date
        expires = try min(observation.expires, result.endOfDay(containing: observation.date))
        let records = try result.rows("rows", limit: 80)
        var children: [Int?: [Int]] = [:]
        for (index, record) in records.enumerated() {
            try record.require(["key", "parentKey", "title", "dueDate", "recordCompleted"])
            guard try record.integer("key", in: 0...79) == index else { throw WaypointProjectionIssue.invalid }
            let parent = record.isNull("parentKey") ? nil : try record.integer("parentKey", in: 0...(records.count - 1))
            children[parent, default: []].append(index)
        }
        var ordered: [Row] = []
        func appendChildren(of parent: Int?, depth: Int) throws {
            for index in children[parent] ?? [] {
                let record = records[index]
                let title = try record.label("title", limit: 256)
                guard depth <= 8, title.utf8.count <= 256 else { throw WaypointProjectionIssue.invalid }
                ordered.append(try Row(id: index, title: title, dueDate: record.day("dueDate"),
                                       recordCompleted: record.flag("recordCompleted"), depth: depth))
                try appendChildren(of: index, depth: depth + 1)
            }
        }
        try appendChildren(of: nil, depth: 0)
        guard ordered.count == records.count else { throw WaypointProjectionIssue.invalid }
        rows = ordered
    }
}
