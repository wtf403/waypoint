# Native Waypoint OAuth / aggregate API — source only

This directory is app-target-only source. It is not included in the current
companion or WidgetKit target, does not register URL types or enable an endpoint.
Current main app has no enrolled public OAuth client ID and only the
waypoint-preview companion URL scheme. It therefore remains disconnected. No
actual sign-in, Apple account, GitHub account, Keychain item, App Group write,
network request or deployment was performed in this work.

## Contract to integrate after backend enrollment and owner review

Canonical issuer: https://waypoint.403.wtf/api/auth
Discovery: https://waypoint.403.wtf/.well-known/oauth-authorization-server/api/auth
Fixed authorize/token/revoke endpoints: /api/auth/oauth2/authorize,
/api/auth/oauth2/token, /api/auth/oauth2/revoke on that exact HTTPS origin.
Resource: https://waypoint.403.wtf ; scope: widget.stats.read
Stats: GET https://waypoint.403.wtf/life-os/widget-stats
Proposed native redirect: wtf.403.waypoint:/oauth/callback
No real enrolled public client ID is assumed; no secret belongs in the app.

Only after the actual issuer metadata, client enrollment, callback scheme and
owner-only resource policy are independently verified, add this Swift source to
the **app** target, register the exact native callback in its Info.plist, set the
public WaypointOAuthClientID and WaypointOAuthEnabled=true in reviewed build
configuration. Never expose these booleans as a user-entered arbitrary URL or
client field. Do not add this source or Keychain entitlement to the widget target.
The SDK checks that the exact scheme is registered; missing configuration fails
closed and cannot initiate sign-in. Backend must support RFC9207 issuer response
parameter and exact discovery metadata, S256, unauthenticated public client token
endpoint, exact returned scope and short expires_in (<=3600 seconds). No refresh
or ID token, no openid/offline_access; an expired grant requires explicit reauth.

App Settings integration:
- Create one retained WaypointAPIClient on the MainActor. isConfigured is a
  reviewed-build config gate, not proof of live connectivity. hasUsableSession()
  reports a time-bounded locally stored grant, not verified current owner access.
- Connect button invokes await connect(presentationAnchor: actual foreground
  window). The app uses ASWebAuthenticationSession, never collects account
  passwords, GitHub tokens or Apple data. Display generic failure on error; do
  not log callback, tokens, raw metadata or response. System browser consent is
  user-triggered only. This authorization is independent from ChatGPT plugin.
- Separate explicit owner consent to share aggregate data with widget:
  await refreshWidget(shareApproved: true). This uses a zero-argument fixed
  authenticated GET, refuses redirects, caps response at 4096 bytes, projects
  exact WidgetStats keys and rejects synthetic, malformed or inconsistent data.
  Existing WidgetStore.validate and publish enforce same-device timezone,
  same-day, freshness, bounded counts and atomic protected snapshot. Missing,
  stale or invalid stats clear the prior local snapshot and return unavailable
  or generic error; never display fake totals. No token is written to App Group.
- Sign-out button invokes await signOut(); removes exact app-private Keychain
  grant and exact existing aggregate snapshot, reloads widget. Attempts standard
  remote revocation only when a prior grant was recoverable. A false result
  means revocation unconfirmed; do not claim remote session closed. An interrupted
  code exchange may have minted a transient grant, never locally persisted;
  expiration/issuer enforcement remains important. Sign out before replacing
  reviewed client configuration.

The app must not imply successful connection until authorized fresh stats exist.
This candidate was typechecked against the existing WidgetStats.swift using the
installed iOS simulator SDK, Swift 6, arm64 iOS17 simulator target. No runtime or
live authentication test, app target enrollment or signed App Group proved.

Primary references:
https://developer.apple.com/documentation/authenticationservices/aswebauthenticationsession/
https://developer.apple.com/documentation/security/restricting-keychain-item-accessibility
https://www.rfc-editor.org/rfc/rfc8252
https://www.rfc-editor.org/rfc/rfc7636
https://www.rfc-editor.org/rfc/rfc9207
