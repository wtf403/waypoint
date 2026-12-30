import Foundation

struct WaypointRemindersProjection: WaypointWireProjection {
    enum Group: String, CaseIterable, Sendable {
        case overdue, today, upcoming, undated
    }

    struct Reminder: Equatable, Sendable {
        let title: String
        let dueDate: Date?
        let group: Group

        init(_ fields: WaypointFields, snapshot: Snapshot) throws {
            title = try fields.label("title", limit: 256)
            dueDate = fields.isNull("dueDate") ? nil : try fields.civilDay("dueDate", in: snapshot.calendar)
            let today = snapshot.calendar.startOfDay(for: snapshot.observed)
            group = dueDate.map { $0 < today ? .overdue : ($0 == today ? .today : .upcoming) } ?? .undated
            guard try fields.string("group") == group.rawValue else { throw WaypointProjectionIssue.invalid }
        }
    }

    struct Row: Equatable, Sendable {
        let reminder: Reminder
        let listTitle: String
    }

    struct Node: Identifiable, Sendable {
        let id: String
        let parentKey: String?
        let reminder: Reminder
        let done: Bool
        let depth: Int
    }

    struct ReminderList: Identifiable, Sendable {
        let id: String
        let title: String
        let nodes: [Node]

        init(_ fields: WaypointFields, snapshot: Snapshot, taskIDs: inout Set<String>) throws {
            try fields.require(["key", "title", "nodes"])
            id = try fields.string("key")
            guard id.wholeMatch(of: #/list-[0-9a-f]{64}/#) != nil else { throw WaypointProjectionIssue.invalid }
            title = try fields.label("title", limit: 256)
            let records = try fields.rows("nodes", limit: 120 - taskIDs.count)
            var children: [String?: [WaypointFields]] = [:]
            for record in records {
                try record.require(["key", "parentKey", "title", "dueDate", "group", "done"])
                let key = try record.string("key")
                guard key.wholeMatch(of: #/task-[0-9a-f]{64}/#) != nil, taskIDs.insert(key).inserted else {
                    throw WaypointProjectionIssue.invalid
                }
                let parent = record.isNull("parentKey") ? nil : try record.string("parentKey")
                children[parent, default: []].append(record)
            }
            var ordered: [Node] = []
            func appendChildren(of parent: String?, depth: Int) throws {
                for record in children[parent] ?? [] {
                    guard depth <= 8 else { throw WaypointProjectionIssue.invalid }
                    let key = try record.string("key")
                    ordered.append(try Node(id: key, parentKey: parent, reminder: Reminder(record, snapshot: snapshot),
                                            done: record.flag("done"), depth: depth))
                    try appendChildren(of: key, depth: depth + 1)
                }
            }
            try appendChildren(of: nil, depth: 0)
            guard ordered.count == records.count else { throw WaypointProjectionIssue.invalid }
            nodes = ordered
        }
    }

    struct Snapshot: Sendable {
        let calendar: Calendar
        let observed: Date
        let expires: Date
        let deadline: ContinuousClock.Instant

        var fresh: Bool { expires > .now && deadline > ContinuousClock().now }

        init(_ fields: WaypointFields, keys: Set<String>, started: Date, limit: Int) throws {
            if try fields.string("status") == "stale" {
                try fields.require(["status"])
                throw WaypointProjectionIssue.expired
            }
            try fields.ready([])
            try fields.require(keys.union(["status", "observedAt", "timeZone", "expiresInMs"]))
            calendar = try fields.agendaCalendar()
            observed = try fields.agendaInstant("observedAt")
            let ttl = try fields.integer("expiresInMs", in: 1...limit)
            let instant = ContinuousClock().now
            let now = Date.now
            guard observed <= now else { throw WaypointProjectionIssue.invalid }
            guard calendar.isDate(observed, inSameDayAs: now),
                  let day = calendar.dateInterval(of: .day, for: observed) else { throw WaypointProjectionIssue.expired }
            expires = min(started.addingTimeInterval(Double(ttl) / 1000),
                          observed.addingTimeInterval(Double(limit) / 1000), day.end)
            guard expires > now else { throw WaypointProjectionIssue.expired }
            deadline = instant + .seconds(expires.timeIntervalSince(now))
        }
    }

    struct Items: Sendable {
        let snapshot: Snapshot
        let rows: [Row]
        let lists: [ReminderList]?
        let truncated: Bool

        init(_ fields: WaypointFields, started: Date) throws {
            var keys: Set<String> = ["coverage", "rows", "truncated"]
            if fields.contains("tree") { keys.insert("tree") }
            let observation = try Snapshot(fields, keys: keys, started: started, limit: 60_000)
            snapshot = observation
            rows = try fields.rows("rows", limit: 30).map { record in
                try record.require(["title", "listTitle", "dueDate", "group"])
                return try Row(reminder: Reminder(record, snapshot: observation), listTitle: record.label("listTitle", limit: 256))
            }
            truncated = try fields.flag("truncated")
            guard try fields.string("coverage") == "unknown", !truncated || rows.count == 30 else {
                throw WaypointProjectionIssue.invalid
            }
            lists = try? Self.graph(fields.object("tree"), snapshot: observation, rows: rows, truncated: truncated)
        }

        private static func graph(_ tree: WaypointFields, snapshot: Snapshot, rows: [Row],
                                  truncated: Bool) throws -> [ReminderList] {
            try tree.require(["schemaVersion", "kind", "lists"])
            guard try tree.integer("schemaVersion", in: 1...1) == 1,
                  try tree.string("kind") == "verified-selected-list-graph" else { throw WaypointProjectionIssue.invalid }
            var taskIDs = Set<String>()
            let lists = try tree.rows("lists", limit: 30).map { try ReminderList($0, snapshot: snapshot, taskIDs: &taskIDs) }
            guard !lists.isEmpty, Set(lists.map(\.id)).count == lists.count else { throw WaypointProjectionIssue.invalid }
            var open = lists.flatMap { list in
                list.nodes.filter { !$0.done }.map { Row(reminder: $0.reminder, listTitle: list.title) }
            }
            guard truncated ? open.count > rows.count : open.count == rows.count else { throw WaypointProjectionIssue.invalid }
            for row in rows {
                guard let index = open.firstIndex(of: row) else { throw WaypointProjectionIssue.invalid }
                open.remove(at: index)
            }
            return lists
        }
    }

    struct Aggregate: Sendable {
        let snapshot: Snapshot
        let done: Int
        let total: Int
        let streakDays: Int?

        init(_ fields: WaypointFields, started: Date) throws {
            snapshot = try Snapshot(fields, keys: ["done", "total", "streakDays"], started: started, limit: 900_000)
            total = try fields.integer("total", in: 0...4096)
            done = try fields.integer("done", in: 0...total)
            streakDays = fields.isNull("streakDays") ? nil : try fields.integer("streakDays", in: 0...36_500)
        }
    }

    let items: Items?
    let itemsExpired: Bool
    let aggregate: Aggregate?
    let expires: Date

    init(_ data: Data, started: Date) throws {
        let fields = try WaypointFields(data, limit: 262_144)
        guard started <= .now, try fields.string("view") == "tasks" else { throw WaypointProjectionIssue.invalid }
        if fields.contains("status") { try fields.ready(["view"]) }
        try fields.require(["schemaVersion", "view", "items", "aggregate"])
        guard try fields.integer("schemaVersion", in: 1...1) == 1 else { throw WaypointProjectionIssue.invalid }
        do {
            items = try Items(fields.object("items"), started: started)
            itemsExpired = false
        } catch {
            items = nil
            itemsExpired = (error as? WaypointProjectionIssue) == .expired
        }
        let progress = try? Aggregate(fields.object("aggregate"), started: started)
        if let items, let progress, items.snapshot.calendar.timeZone != progress.snapshot.calendar.timeZone {
            aggregate = nil
        } else {
            aggregate = progress
        }
        guard let expiry = [items?.snapshot.expires, aggregate?.snapshot.expires].compactMap({ $0 }).max() else {
            throw itemsExpired ? WaypointProjectionIssue.expired : WaypointProjectionIssue.unavailable
        }
        expires = expiry
    }
}
