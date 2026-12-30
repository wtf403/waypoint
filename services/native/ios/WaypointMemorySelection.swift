import Foundation

struct WaypointMemorySelection: WaypointWireProjection {
    let expires: Date
    private let ids: [String]
    var count: Int { ids.count }

    init(_ data: Data, started: Date) throws {
        let envelope = try WaypointFields(data, limit: 4096)
        let metadata: WaypointFields
        if envelope.contains("structuredContent") {
            guard !envelope.contains("_meta") else { throw WaypointProjectionIssue.invalid }
            metadata = try envelope.memoryContent()
        } else {
            metadata = envelope
        }
        try metadata.ready([], status: "state")
        try metadata.require(["state", "schemaVersion", "items"])
        guard try metadata.integer("schemaVersion", in: 1...1) == 1 else { throw WaypointProjectionIssue.invalid }
        let selection = try metadata.rows("items", limit: 5).map { row in
            try row.require(["id"])
            let id = try row.string("id")
            guard id.utf8.count == 36, UUID(uuidString: id)?.uuidString.lowercased() == id
            else { throw WaypointProjectionIssue.invalid }
            return id
        }
        guard Set(selection).count == selection.count else { throw WaypointProjectionIssue.invalid }
        ids = selection
        expires = started.addingTimeInterval(30)
        guard expires > .now else { throw WaypointProjectionIssue.expired }
    }

    func previews(using read: @Sendable ([String]) async throws -> Data) async throws -> Previews {
        guard !ids.isEmpty, expires > .now else { throw WaypointProjectionIssue.expired }
        let data = try await read(ids)
        try Task.checkCancellation()
        guard expires > .now else { throw WaypointProjectionIssue.expired }
        let envelope = try WaypointFields(data, limit: 16_384)
        let result = try envelope.memoryContent()
        try result.require(["status", "count"])
        let count = try result.integer("count", in: 0...5)
        if try result.string("status") == "unavailable", count == 0 {
            throw WaypointProjectionIssue.unavailable
        }
        guard try result.string("status") == "ready", count == ids.count else { throw WaypointProjectionIssue.invalid }
        let metadata = try envelope.object("_meta")
        try metadata.require(["memoryPreviews"])
        let rows = try metadata.rows("memoryPreviews", limit: 5)
        guard rows.count == count else { throw WaypointProjectionIssue.invalid }
        let excerpts = try zip(ids, rows).map { id, row in
            try row.require(["id", "text"])
            let text = try row.string("text")
            guard try row.string("id") == id, text.unicodeScalars.count <= 180,
                  !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                  text.range(of: #"\p{C}"#, options: .regularExpression) == nil
            else { throw WaypointProjectionIssue.invalid }
            return text
        }
        return Previews(expires: expires, excerpts: excerpts)
    }

    struct Previews: WaypointProjection {
        let expires: Date
        let excerpts: [String]
    }
}

private extension WaypointFields {
    func memoryContent() throws -> Self {
        var keys: Set<String> = ["content", "structuredContent"]
        if contains("isError") {
            guard try !flag("isError") else { throw WaypointProjectionIssue.unavailable }
            keys.insert("isError")
        }
        if contains("_meta") { keys.insert("_meta") }
        try require(keys)
        _ = try rows("content", limit: 0)
        return try object("structuredContent")
    }
}
