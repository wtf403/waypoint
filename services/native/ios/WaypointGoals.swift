import Foundation

struct WaypointGoals: WaypointWireProjection {
    struct Milestone: Identifiable, Sendable {
        let id: Int
        let title: String
        let completionCriterion: String
        let done: Bool
        let dueDate: String?

        init(_ row: WaypointFields) throws {
            try row.require(["id", "title", "completionCriterion", "done", "dueDate"])
            id = try row.integer("id", in: WaypointGoals.identifiers)
            title = try row.label("title", limit: 120)
            completionCriterion = try row.label("completionCriterion", limit: 160)
            done = try row.flag("done")
            dueDate = try row.day("dueDate")
        }
    }

    struct Goal: Identifiable, Sendable {
        let id: Int
        let title: String
        let targetDate: String?
        let done: Int
        let total: Int
        let milestones: [Milestone]
        let nextID: Int?

        init(_ row: WaypointFields) throws {
            try row.require(["id", "title", "status", "targetDate", "milestones"])
            guard try row.string("status") == "active" else { throw WaypointProjectionIssue.invalid }
            id = try row.integer("id", in: WaypointGoals.identifiers)
            title = try row.label("title", limit: 160)
            targetDate = try row.day("targetDate")
            let progress = try row.object("milestones")
            try progress.require(["done", "total", "percent", "items", "nextId", "canComplete"])
            total = try progress.integer("total", in: 0...120)
            done = try progress.integer("done", in: 0...total)
            milestones = try progress.rows("items", limit: 30).map(Milestone.init)
            nextID = progress.isNull("nextId") ? nil : try progress.integer("nextId", in: WaypointGoals.identifiers)
            let pending = min(30, total - done)
            guard try !progress.flag("canComplete"),
                  try progress.integer("percent", in: 0...100) == (total == 0 ? 0 : 100 * done / total),
                  milestones.count == min(30, total), Set(milestones.map(\.id)).count == milestones.count,
                  milestones.prefix(pending).allSatisfy({ !$0.done }),
                  milestones.dropFirst(pending).allSatisfy(\.done),
                  nextID == (pending == 0 ? nil : milestones.first?.id)
            else { throw WaypointProjectionIssue.invalid }
        }
    }

    private static let identifiers = 1...4_503_599_627_370_495
    let expires: Date
    let items: [Goal]
    let truncated: Bool

    init(_ data: Data, started: Date) throws {
        let result = try WaypointFields(data, limit: 240 * 1024)
        guard try result.string("view") == "goals" else { throw WaypointProjectionIssue.invalid }
        try result.ready(["view"])
        try result.require(["status", "schemaVersion", "view", "day", "timeZone", "data"])
        guard try result.integer("schemaVersion", in: 2...2) == 2 else { throw WaypointProjectionIssue.invalid }
        expires = try min(started.addingTimeInterval(30), result.endOfDay(containing: started))
        guard expires > .now else { throw WaypointProjectionIssue.expired }
        let payload = try result.object("data")
        try payload.require(["items", "truncated"])
        items = try payload.rows("items", limit: 30).map(Goal.init)
        truncated = try payload.flag("truncated")
        guard Set(items.map(\.id)).count == items.count else { throw WaypointProjectionIssue.invalid }
    }
}
