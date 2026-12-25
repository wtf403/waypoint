import AuthenticationServices
import CryptoKit
import Foundation
import Security
import WidgetKit

/// App-target only; the widget target must never include this module or share Keychain access.
enum WaypointAPIError: Error {
    case disconnected, busy, cancelled, invalidResponse, authorizationFailed, storageFailed, shareNotApproved
}

struct WaypointOAuthConfiguration {
    static let origin = "https://waypoint.403.wtf"
    static let issuer = origin + "/api/auth"
    static let discovery = URL(string: origin + "/.well-known/oauth-authorization-server/api/auth")!
    static let authorize = URL(string: issuer + "/oauth2/authorize")!
    static let token = URL(string: issuer + "/oauth2/token")!
    static let revoke = URL(string: issuer + "/oauth2/revoke")!
    static let stats = URL(string: origin + "/life-os/widget-stats")!
    static let scope = "widget.stats.read"
    static let callbackScheme = "wtf.403.waypoint"
    static let callback = callbackScheme + ":/oauth/callback"

    let clientID: String
    /// No default or guessed client ID. Main app must receive independently reviewed enrollment
    /// metadata and register the exact callback; current fixture app remains disconnected.
    static func fromReviewedBundle(_ bundle: Bundle = .main) -> Self? {
        guard bundle.object(forInfoDictionaryKey: "WaypointOAuthEnabled") as? Bool == true,
              let id = bundle.object(forInfoDictionaryKey: "WaypointOAuthClientID") as? String,
              id.utf8.count <= 256,
              id.range(of: "^[A-Za-z0-9._~-]+$", options: .regularExpression) != nil,
              let types = bundle.object(forInfoDictionaryKey: "CFBundleURLTypes") as? [[String: Any]],
              types.flatMap({ $0["CFBundleURLSchemes"] as? [String] ?? [] }).contains(callbackScheme)
        else { return nil }
        return Self(clientID: id)
    }
}

private struct Discovery: Decodable {
    let issuer: String
    let authorization_endpoint: String
    let token_endpoint: String
    let revocation_endpoint: String
    let code_challenge_methods_supported: [String]
    let token_endpoint_auth_methods_supported: [String]
    let scopes_supported: [String]
    let authorization_response_iss_parameter_supported: Bool
    func valid() -> Bool {
        let c = WaypointOAuthConfiguration.self
        return issuer == c.issuer && authorization_endpoint == c.authorize.absoluteString &&
            token_endpoint == c.token.absoluteString && revocation_endpoint == c.revoke.absoluteString &&
            code_challenge_methods_supported.contains("S256") &&
            token_endpoint_auth_methods_supported.contains("none") &&
            scopes_supported.contains(c.scope) && authorization_response_iss_parameter_supported
    }
}
private struct TokenReply: Decodable {
    let access_token: String
    let token_type: String
    let expires_in: Int
    let scope: String
    let refresh_token: String?
    let id_token: String?
}
private struct AccessGrant: Codable {
    let token: String
    let expiry: Date
    let clientID: String
    let issuer: String
    let scope: String
    var usable: Bool { expiry > Date().addingTimeInterval(15) }
}

private enum AppKeychain {
    private static func query(_ client: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "wtf.403.waypoint.widget-stats.access",
         kSecAttrAccount as String: client,
         kSecAttrSynchronizable as String: false]
    }
    static func load(_ client: String) throws -> AccessGrant? {
        var q = query(client)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var obj: CFTypeRef?
        let status = SecItemCopyMatching(q as CFDictionary, &obj)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = obj as? Data, data.count <= 8192,
              let grant = try? JSONDecoder().decode(AccessGrant.self, from: data),
              grant.clientID == client, grant.issuer == WaypointOAuthConfiguration.issuer,
              grant.scope == WaypointOAuthConfiguration.scope, validBearer(grant.token)
        else { throw WaypointAPIError.storageFailed }
        return grant
    }
    static func save(_ grant: AccessGrant) throws {
        let data = try JSONEncoder().encode(grant)
        guard data.count <= 8192 else { throw WaypointAPIError.storageFailed }
        var attrs = query(grant.clientID)
        attrs[kSecValueData as String] = data
        attrs[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        let status = SecItemAdd(attrs as CFDictionary, nil)
        if status == errSecDuplicateItem {
            let update = [kSecValueData as String: data,
                          kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly] as [String: Any]
            guard SecItemUpdate(query(grant.clientID) as CFDictionary, update as CFDictionary) == errSecSuccess
            else { throw WaypointAPIError.storageFailed }
        } else if status != errSecSuccess { throw WaypointAPIError.storageFailed }
    }
    static func clear(_ client: String) throws {
        let status = SecItemDelete(query(client) as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw WaypointAPIError.storageFailed }
    }
}
private func validBearer(_ value: String) -> Bool {
    (1...4096).contains(value.utf8.count) &&
        value.range(of: "^[A-Za-z0-9._~+/=-]+$", options: .regularExpression) != nil
}
private final class NoRedirect: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping @Sendable (URLRequest?) -> Void) {
        completionHandler(nil) // Never forward bearer, code, verifier or revocation to redirects.
    }
}
private final class BrowserResult: @unchecked Sendable {
    private let lock = NSLock()
    private var continuation: CheckedContinuation<URL, any Error>?
    init(_ continuation: CheckedContinuation<URL, any Error>) { self.continuation = continuation }
    func finish(_ result: Result<URL, any Error>) {
        lock.lock(); let saved = continuation; continuation = nil; lock.unlock()
        saved?.resume(with: result)
    }
}
private func randomURLToken() throws -> String {
    var bytes = [UInt8](repeating: 0, count: 32)
    guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess
    else { throw WaypointAPIError.authorizationFailed }
    return Data(bytes).base64URLEncoded
}
private extension Data {
    var base64URLEncoded: String {
        base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }
}

@MainActor
final class WaypointAPIClient: NSObject, ASWebAuthenticationPresentationContextProviding {
    private let config: WaypointOAuthConfiguration?
    private let session: URLSession
    private var browser: ASWebAuthenticationSession?
    private var pendingBrowser: BrowserResult?
    private var anchor: ASPresentationAnchor?
    private var generation = UUID()
    private var busy = false
    var isConfigured: Bool { config != nil }
    /// The UI must call this only on user-selected Connect.
    override init() {
        config = WaypointOAuthConfiguration.fromReviewedBundle()
        let ephemeral = URLSessionConfiguration.ephemeral
        ephemeral.urlCache = nil
        ephemeral.httpCookieStorage = nil
        ephemeral.httpShouldSetCookies = false
        ephemeral.urlCredentialStorage = nil
        ephemeral.requestCachePolicy = .reloadIgnoringLocalCacheData
        ephemeral.timeoutIntervalForRequest = 15
        ephemeral.timeoutIntervalForResource = 20
        session = URLSession(configuration: ephemeral, delegate: NoRedirect(), delegateQueue: nil)
        super.init()
    }
    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        anchor ?? ASPresentationAnchor()
    }
    func hasUsableSession() -> Bool {
        guard let config else { return false }
        return (try? AppKeychain.load(config.clientID))?.usable == true
    }

    private func boundedJSON(_ request: URLRequest, limit: Int) async throws -> Data {
        let (stream, response) = try await session.bytes(for: request)
        guard let http = response as? HTTPURLResponse, http.url == request.url, http.statusCode == 200,
              http.expectedContentLength <= Int64(limit),
              http.mimeType?.lowercased() == "application/json" else { throw WaypointAPIError.invalidResponse }
        var data = Data()
        for try await byte in stream {
            guard data.count < limit else { throw WaypointAPIError.invalidResponse }
            data.append(byte)
        }
        return data
    }
    private func post(_ url: URL, fields: [(String,String)]) throws -> URLRequest {
        let allowed = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
        let encoded = try fields.map { key,value -> String in
            guard let k = key.addingPercentEncoding(withAllowedCharacters: allowed),
                  let v = value.addingPercentEncoding(withAllowedCharacters: allowed) else { throw WaypointAPIError.invalidResponse }
            return k + "=" + v
        }.joined(separator: "&")
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.httpBody = Data(encoded.utf8)
        return request
    }

    func connect(presentationAnchor: ASPresentationAnchor) async throws {
        guard let config else { throw WaypointAPIError.disconnected }
        guard !busy else { throw WaypointAPIError.busy }
        busy = true
        let attempt = UUID(); generation = attempt
        defer { if generation == attempt { busy = false; browser = nil; pendingBrowser = nil; anchor = nil } }
        let c = WaypointOAuthConfiguration.self
        let metadata = try await boundedJSON(URLRequest(url: c.discovery), limit: 32_768)
        guard generation == attempt, (try? JSONDecoder().decode(Discovery.self, from: metadata))?.valid() == true
        else { throw WaypointAPIError.authorizationFailed }
        let state = try randomURLToken(), verifier = try randomURLToken()
        let challenge = Data(SHA256.hash(data: Data(verifier.utf8))).base64URLEncoded
        var url = URLComponents(url: c.authorize, resolvingAgainstBaseURL: false)!
        url.queryItems = [
            .init(name:"response_type",value:"code"), .init(name:"client_id",value:config.clientID),
            .init(name:"redirect_uri",value:c.callback), .init(name:"scope",value:c.scope),
            .init(name:"resource",value:c.origin), .init(name:"state",value:state),
            .init(name:"code_challenge",value:challenge), .init(name:"code_challenge_method",value:"S256")
        ]
        guard let authURL = url.url else { throw WaypointAPIError.authorizationFailed }
        anchor = presentationAnchor
        let callbackURL: URL = try await withCheckedThrowingContinuation { continuation in
            let result = BrowserResult(continuation)
            pendingBrowser = result
            let auth = ASWebAuthenticationSession(url: authURL, callbackURLScheme: c.callbackScheme) { callback,error in
                if let callback, error == nil { result.finish(.success(callback)) }
                else { result.finish(.failure(WaypointAPIError.cancelled)) }
            }
            auth.presentationContextProvider = self
            auth.prefersEphemeralWebBrowserSession = true
            browser = auth
            if !auth.start() { browser = nil; result.finish(.failure(WaypointAPIError.authorizationFailed)) }
        }
        guard generation == attempt, callbackURL.absoluteString.utf8.count <= 8192,
              let callback = URLComponents(url:callbackURL,resolvingAgainstBaseURL:false),
              callback.scheme == c.callbackScheme, callback.host == nil, callback.user == nil,
              callback.password == nil, callback.port == nil, callback.fragment == nil,
              callback.percentEncodedPath == "/oauth/callback", let items = callback.queryItems,
              items.count == 3, Set(items.map(\.name)) == Set(["code","state","iss"]),
              items.first(where:{$0.name=="state"})?.value == state,
              items.first(where:{$0.name=="iss"})?.value == c.issuer,
              let code = items.first(where:{$0.name=="code"})?.value,
              (1...4096).contains(code.utf8.count), code.utf8.allSatisfy({$0>=33 && $0<=126})
        else { throw WaypointAPIError.authorizationFailed }
        let request = try post(c.token, fields:[("grant_type","authorization_code"),("client_id",config.clientID),
            ("redirect_uri",c.callback),("code",code),("code_verifier",verifier),("resource",c.origin)])
        let tokenData = try await boundedJSON(request,limit:8192)
        guard generation == attempt, let reply = try? JSONDecoder().decode(TokenReply.self,from:tokenData),
              reply.token_type.lowercased()=="bearer",reply.scope==c.scope,
              (1...3600).contains(reply.expires_in),reply.refresh_token==nil,reply.id_token==nil,
              validBearer(reply.access_token) else { throw WaypointAPIError.authorizationFailed }
        try AppKeychain.save(AccessGrant(token:reply.access_token,expiry:Date().addingTimeInterval(Double(reply.expires_in)),
                                        clientID:config.clientID,issuer:c.issuer,scope:c.scope))
    }

    /// Explicit owner approval is required before any aggregate is copied to App Group.
    @discardableResult func refreshWidget(shareApproved: Bool) async throws -> WidgetStats {
        guard shareApproved else { throw WaypointAPIError.shareNotApproved }
        guard !busy else { throw WaypointAPIError.busy }
        guard let config, let grant = try? AppKeychain.load(config.clientID), grant.usable
        else { try clearSnapshot(); throw WaypointAPIError.disconnected }
        let attempt = generation
        busy = true
        defer { if generation == attempt { busy = false } }
        var request = URLRequest(url: WaypointOAuthConfiguration.stats)
        request.setValue("Bearer "+grant.token,forHTTPHeaderField:"Authorization")
        request.setValue("application/json",forHTTPHeaderField:"Accept")
        do {
            let data = try await boundedJSON(request,limit:4096)
            guard generation == attempt else { throw WaypointAPIError.cancelled }
            let keys = Set(["schemaVersion","kind","availability","observed_at","date","timezone",
                            "scheduled_total","done","streak_days","state","synthetic"])
            guard let object = try JSONSerialization.jsonObject(with:data) as? [String:Any],
                  Set(object.keys)==keys, let stats = try? JSONDecoder().decode(WidgetStats.self,from:data),
                  !stats.synthetic, stats.schemaVersion==1, stats.kind=="waypoint.widget-stats",
                  ["ready","unavailable","stale"].contains(stats.availability),
                  (0...36500).contains(stats.streak_days ?? 0)
            else { throw WaypointAPIError.invalidResponse }
            if stats.availability != "ready" {
                guard stats.observed_at==nil, stats.date==nil, stats.timezone==nil, stats.scheduled_total==nil,
                      stats.done==nil, stats.streak_days==nil, stats.state=="unknown" else { throw WaypointAPIError.invalidResponse }
                try clearSnapshot(); return .unavailable
            }
            guard WidgetStore.validate(stats,now:.now).expires != nil else { try clearSnapshot(); return .unavailable }
            try WidgetStore.publish(stats)
            WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")
            return stats
        } catch {
            if generation == attempt { try clearSnapshot() }
            throw error
        }
    }
    private func clearSnapshot() throws {
        guard let directory=WidgetStore.directory else { return }
        do { try FileManager.default.removeItem(at:directory.appendingPathComponent(WidgetStore.filename)) }
        catch let error as CocoaError where error.code == .fileNoSuchFile {}
        WidgetCenter.shared.reloadTimelines(ofKind:"WaypointStreak")
    }

    /// Clear local grant and aggregate before attempting remote revocation.
    /// True means no grant to revoke or remote revocation confirmed; false means unconfirmed.
    @discardableResult func signOut() async throws -> Bool {
        generation = UUID(); pendingBrowser?.finish(.failure(WaypointAPIError.cancelled)); pendingBrowser=nil
        browser?.cancel(); browser=nil; anchor=nil; busy=false
        guard let config else { try clearSnapshot(); return true }
        let storedGrant = Result { try AppKeychain.load(config.clientID) }
        let keychainClear = Result { try AppKeychain.clear(config.clientID) }
        let snapshotClear = Result { try clearSnapshot() }
        try keychainClear.get(); try snapshotClear.get()
        guard case .success(let grant) = storedGrant else { return false }
        guard let grant else { return true }
        do {
            let request = try post(WaypointOAuthConfiguration.revoke,fields:[("token",grant.token),
                ("token_type_hint","access_token"),("client_id",config.clientID)])
            let (_,response) = try await session.bytes(for:request)
            guard let http=response as? HTTPURLResponse,http.url==request.url,http.statusCode==200
            else { return false }
            return true
        } catch { return false }
    }
}
