import Foundation

struct WaypointLearningLibrary: WaypointWireProjection {
    struct Folder: Identifiable, Sendable {
        let id: String
        let title: String
        let items: [Item]
    }

    struct Item: Identifiable, Sendable {
        enum Kind: String, Sendable { case course, link }
        let id: String
        let kind: Kind
        let title: String
        let host: String
    }

    let expires: Date
    let observedAt: Date
    let folders: [Folder]

    init(_ data: Data, started: Date) throws {
        let result = try WaypointFields(data, limit: 8 * 1024 * 1024)
        guard try result.integer("schemaVersion", in: 1...1) == 1 else { throw WaypointProjectionIssue.invalid }
        var keys: Set<String> = ["schemaVersion", "status", "observedAt", "expiresInMs", "folders", "items"]
        if result.contains("kind") {
            guard try result.string("kind") == "waypoint.learning.snapshot" else { throw WaypointProjectionIssue.invalid }
            try result.ready(["schemaVersion", "kind"])
            keys.formUnion(["kind", "cursor"])
            let cursor = try result.string("cursor")
            guard cursor.utf8.count == 64, cursor.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) })
            else { throw WaypointProjectionIssue.invalid }
        } else {
            if try result.string("status") == "unavailable", result.contains("reason") {
                try result.require(["schemaVersion", "status", "reason"])
                throw WaypointProjectionIssue.unavailable
            }
            try result.ready(["schemaVersion"])
        }
        try result.require(keys)
        let observation = try result.observation(started: started)
        observedAt = observation.date
        expires = observation.expires
        var itemIDs = Set<String>()
        var grouped: [String: [Item]] = [:]
        for row in try result.rows("items", limit: 500) {
            try row.require(["id", "folderId", "kind", "title", "url", "version"])
            let id = try row.learningID()
            guard itemIDs.insert(id).inserted, let kind = try Item.Kind(rawValue: row.string("kind"))
            else { throw WaypointProjectionIssue.invalid }
            let item = try Item(id: id, kind: kind, title: row.learningTitle(limit: 120), host: row.learningHost())
            grouped[try row.string("folderId"), default: []].append(item)
        }
        var folderIDs = Set<String>()
        folders = try result.rows("folders", limit: 100).map { row in
            try row.require(["id", "title", "version"])
            let id = try row.learningID()
            guard folderIDs.insert(id).inserted else { throw WaypointProjectionIssue.invalid }
            return try Folder(id: id, title: row.learningTitle(limit: 80), items: grouped.removeValue(forKey: id) ?? [])
        }
        guard grouped.isEmpty else { throw WaypointProjectionIssue.invalid }
    }
}

private extension WaypointFields {
    func learningID() throws -> String {
        _ = try integer("version", in: 0...9_007_199_254_740_990)
        let value = try string("id")
        guard value.range(of: #"^[A-Za-z0-9_.:-]{1,128}\z"#, options: .regularExpression) != nil
        else { throw WaypointProjectionIssue.invalid }
        return value
    }

    func learningTitle(limit: Int) throws -> String {
        let title = try label("title", limit: limit)
        guard title == title.trimmingCharacters(in: .whitespacesAndNewlines) else { throw WaypointProjectionIssue.invalid }
        return title
    }

    func learningHost() throws -> String {
        let value = try label("url", limit: 2048)
        let forbidden: Set<String> = ["password", "access_token", "refresh_token", "id_token", "client_secret",
                                      "api_key", "apikey", "signature", "x-amz-signature", "authorization", "auth", "token"]
        guard !value.contains("\\"), value.rangeOfCharacter(from: .whitespacesAndNewlines) == nil,
              let url = URLComponents(string: value), url.scheme?.lowercased() == "https",
              let host = url.host, !host.isEmpty, url.user == nil, url.password == nil,
              (0...65_535).contains(url.port ?? 443), (url.queryItems?.count ?? 0) <= 128,
              url.queryItems?.contains(where: { forbidden.contains($0.name.lowercased()) }) != true
        else { throw WaypointProjectionIssue.invalid }
        return host
    }
}
