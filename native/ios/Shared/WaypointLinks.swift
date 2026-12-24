import Foundation

/// Owner-entered launch destination only. No credentials, free-form external
/// URLs, token-bearing query strings or network checks are stored or sent.
enum WaypointLinks {
    enum LinkError:Error { case invalid, unavailable }
    static let companion=URL(string:"waypoint-preview://widget")!
    private static let filename="waypoint-launch-url-v1.txt"
    private static let sizeLimit=512
    private static let tokenPattern="^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"

    /// OpenAI documented directly-published or marketplace app-relative link.
    /// Deliberately restrict optional path to plain local route segments, without
    /// nested query strings, fragments, percent-encoded tokens, or external URLs.
    static func validated(_ input:String)->URL? {
        let value=input.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !value.isEmpty,value.utf8.count<=sizeLimit,
              value.utf8.allSatisfy({$0>=33 && $0<=126}),
              value.hasPrefix("chatgpt://plugins/"),
              let parsed=URLComponents(string:value),
              parsed.scheme=="chatgpt",parsed.host=="plugins",parsed.user==nil,parsed.password==nil,parsed.port==nil,parsed.fragment==nil else {return nil}
        let chunks=parsed.percentEncodedPath.split(separator:"/",omittingEmptySubsequences:false)
        guard chunks.count==4,chunks[0].isEmpty,chunks[2]=="app",
              let plugin=String(chunks[1]).removingPercentEncoding,
              let tool=String(chunks[3]).removingPercentEncoding else {return nil}
        let pluginParts=plugin.split(separator:"@",omittingEmptySubsequences:false)
        guard (1...2).contains(pluginParts.count),
              pluginParts.allSatisfy({String($0).range(of:tokenPattern,options:.regularExpression) != nil}),
              tool.range(of:tokenPattern,options:.regularExpression) != nil else {return nil}
        var canonical=URLComponents()
        canonical.scheme="chatgpt";canonical.host="plugins"
        canonical.percentEncodedPath="/"+plugin+"/app/"+tool
        if parsed.percentEncodedQuery != nil {
            guard let queries=parsed.queryItems,queries.count==1,queries[0].name=="path",
                  let path=queries[0].value,path.utf8.count<=200,path.hasPrefix("/"),
                  path.range(of:"^/[A-Za-z0-9._~/-]*$",options:.regularExpression) != nil,
                  !path.contains("//"),!path.split(separator:"/").contains(where:{$0=="." || $0==".."}) else {return nil}
            let allowed=CharacterSet(charactersIn:"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
            guard let encoded=path.addingPercentEncoding(withAllowedCharacters:allowed) else {return nil}
            canonical.percentEncodedQuery="path="+encoded
        }
        guard let url=canonical.url,url.absoluteString.utf8.count<=sizeLimit else {return nil}
        return url
    }

    static var chatGPT:URL? {
        guard let directory=WidgetStore.directory,
              let file=try? FileHandle(forReadingFrom:directory.appendingPathComponent(filename)) else {return nil}
        defer {try? file.close()}
        guard let bytes=try? file.read(upToCount:sizeLimit+1),bytes.count<=sizeLimit,
              let raw=String(data:bytes,encoding:.utf8) else {return nil}
        return validated(raw)
    }
    static var widgetDestination:URL {chatGPT ?? companion}

    @discardableResult static func save(_ input:String)throws->URL {
        guard let url=validated(input) else {throw LinkError.invalid}
        guard let directory=WidgetStore.directory else {throw LinkError.unavailable}
        try Data(url.absoluteString.utf8).write(to:directory.appendingPathComponent(filename),options:[.atomic,.completeFileProtection])
        return url
    }
    static func clear()throws {
        guard let directory=WidgetStore.directory else {throw LinkError.unavailable}
        let url=directory.appendingPathComponent(filename)
        do {try FileManager.default.removeItem(at:url)}
        catch let error as CocoaError where error.code == .fileNoSuchFile {}
    }
}
