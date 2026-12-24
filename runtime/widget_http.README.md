# Native widget GET contract — detached, not deployed

Planned exact origin and route: `https://waypoint.403.wtf/life-os/widget-stats`.
Only an independently authorized owner may read the minimal statistics.
No URL query, request body, redirects, CORS, writes, or arbitrary arguments.
No route is mounted by this module; it does not start a listener or contact
an OAuth issuer. The deployed MCP service is intentionally unchanged.

## Authorization and deployment gate

A dedicated native read-only OAuth grant must be validated by the reviewed
gateway. The proposed exact resource audience is `https://waypoint.403.wtf`
and the only permitted scope is `widget.stats.read`. The gateway must establish
the immutable owner subject using the correct issuer and active grant
(including signature, audience, scope, expiry and revocation checks) and
construct `VerifiedWidgetAuthorization` *in process*, after verification.
A verified context is **not** an authenticator and cannot be created from
untrusted headers, request payloads, forwarded identity headers, or merely
decoded JWT data. The type is not a token or credential. The gateway must
also enforce trusted TLS origin/host routing, canonical raw path preservation,
request framing and bounded headers/body before calling this function.

An independently configured, exact opaque expected owner and a dedicated
private snapshot path are trusted startup configuration; neither comes from
a caller. The file must have been populated by an independently authorized,
selected-list statistics producer (see widget_stats.README.md). Default
configuration is denied. No actual grant, producer, owner subject, secret,
or public route is configured here. MCP read and native-device read grants
must remain separate; no use of owner/provider access tokens or arbitrary
credential forwarding.

## Response and client behavior

- GET exact decoded and raw path, no query or body. Native client should
  refuse redirects, alternate hosts and non-HTTPS traffic, and never log
  credential material or bodies. No browser cross-site access: Origin, when
  present, must exactly match the canonical origin; sibling origins denied.
  No CORS headers or preflight. Cookie/ambient browser authentication must
  not be accepted by the gateway.
- 401 missing verified grant; 403 denied owner/audience/scope/expiry;
  404 wrong path/origin; 405 other methods; 400 forbidden request shape;
  errors contain no statistics.
- 200 only after authorization: exact prior `waypoint.widget-stats` v1 JSON
  response, maximum 4 KiB. Ready, stale or unavailable is carried in the JSON;
  missing/stale data yields null counts (not a measured zero). Unknown
  streak is independently null. No synthetic data accepted by live reader.
- All responses prohibit caching; successful body is application/json.
  Client must independently validate schema and freshness. No inferred
  stats from errors, missing fields, or a previous snapshot.

Integration must wait for review of actual gateway authorization, raw-route
preservation and denial behavior; actual endpoint existence, authentication,
native connectivity, and deployed data have not been verified.
