# Waypoint owner-only OAuth source candidate (not deployed)

Pinned Better Auth and OAuth Provider 1.7.32, exact npm lock integrity inherited
from previously verified synthetic SQLite feasibility. No service process,
listener, public ingress, GitHub credential, actual token, app enrollment or
user data is committed. This is an isolated source module, not an active
replacement for the existing app-only MCP credential.

## Fixed contract

- Issuer: https://waypoint.403.wtf/api/auth
- Metadata: /.well-known/oauth-authorization-server/api/auth (also
  /api/auth/.well-known/oauth-authorization-server)
- Authorization: GET /api/auth/oauth2/authorize; token and revocation:
  POST /api/auth/oauth2/token and /api/auth/oauth2/revoke.
- Native app client: public, no client secret, code only, mandatory S256 PKCE,
  exact native redirect `wtf.403.waypoint:/oauth/callback`; owner-approved
  consent. The public ID is returned by actual enrollment, not hardcoded.
  The resource is `https://waypoint.403.wtf`, exact scope
  `widget.stats.read`. No ID/refresh tokens in this initial scope; reauthorize
  after the five-minute access token expires. A continuously updating
  background widget requires a separately reviewed ongoing-session design.
- Protected native data endpoint: GET /life-os/widget-stats, no query/body,
  separate from /life-os/mcp. The MCP resource is reserved with a different
  identifier (https://waypoint.403.wtf/life-os/mcp) and scope
  (`waypoint.mcp.read`); no MCP OAuth client or authorized MCP route is
  provided by this work. Existing app-only token is not an end-user grant.
- External GitHub callback historically registered at
  https://waypoint.403.wtf/auth/callback. The configured Better Auth
  `socialProviders.github.redirectURI` is that exact URL. The detached
  dispatcher maps only that exact GET from trusted ingress to Better Auth's
  standard /api/auth/callback/github, preserving query and cookies. The
  library still owns OAuth state, callback handling and token exchange;
  pinned GitHub provider source uses the configured redirect URI for both
  initiation and code redemption. Actual registered callback/secret and
  end-to-end browser behavior must be independently confirmed before mount.

## Owner enrollment and host integration are mandatory

The factory accepts a private database adapter and explicit owner-approved
runtime configuration; no fallback secret or identity. Configure the exact
immutable GitHub numeric ID independently verified for `wtf403`, not an
email, mutable handle alone, or request header. None is supplied in source.
GitHub verified profile ID and handle are checked on sign-in, GitHub account
creation is restricted, and session creation requires the exact persisted
GitHub account relation. Account linking and email/password are disabled.
No arbitrary provider scope is accepted through the sign-in body. The
provider stores OAuth access values hashed and encrypts upstream OAuth
tokens; the secret and database still require protected storage.

1. Verify the owner's GitHub OAuth app configuration and actual callback.
   Inject its client ID and secret, Better Auth secret, and immutable verified
   GitHub user ID from the approved secret store or runtime environment into
   the startup configuration object. Never embed those fields in the native
   binary or source. No real values are provided or read by this candidate.
2. Provision a dedicated nonroot private SQLite store (mode 0700 directory,
   0600 DB, independently tested migrations, backups, concurrency and
   recovery). Better Auth built-in Kysely SQLite migration support is
   documented; Node's built-in SQLite was used only in the synthetic fixture.
   Actual US2 node driver/ABI and deployment packaging are separate gates.
3. During a separate, short owner-approved local enrollment window, enable
   the factory's localEnrollment flag and sign in as the verified owner
   through reviewed login page source. Using the official server-only
   `adminCreateOAuthClient` API with the verified owner's session and exact
   same-origin check, enroll only NATIVE_CLIENT and INTROSPECTION_CLIENT
   metadata exported by issuer.mjs, with explicit authorization. Register
   no generic client management endpoint. Record actual native public ID
   and separate confidential introspection ID/secret in the protected server
   configuration. Review the exact stored clients/resources/redirects and
   disable enrollment before any native flow; the runtime rejects unprovisioned
   client configuration. The native app receives only the actual public ID.
   No actual enrollment operation is run by this module.
4. Bundle the same-origin browser client source into reviewed GET
   /auth/sign-in and /auth/consent pages, using Better Auth's signed OAuth
   query continuation and explicit affirmative consent. Do not create
   arbitrary login redirects, additional scopes, account-linking or user
   management pages. Validate full browser login and consent flow using the
   actual callback and owner session before any public route. Page source
   functions are supplied, but no HTML bundling/mount is provided.
5. Trusted gateway integration requires full TLS and raw-path preservation,
   bounded request headers/body, exact authorization-header cardinality
   before coalescing, no alternative host, no query/body at the stats route,
   no request identity headers, no cookie-as-API-auth, rate-limits and no
   credential/body logging. Only the detached issuer allowlist is available;
   no generic Better Auth HTTP mount. Deny on auth/DB failure.

## Protected stats bridge

`verifyWidgetGrant` uses the official in-process RFC7662 introspection API
with a dedicated confidential resource-verification client. Opaque access
tokens permit active-state checking and immediate revocation. It requires
active, exact issuer, native client, audience, scope, session, expiry and
current owner account relation; no decoding unverified claims or trusting
forwarded identity. It returns only internal authorization metadata or null.
The confidential client has no usable public authorization flow and its
credential belongs only to the issuer/gateway.

The Python runtime already defines the detached widget_http.py contract
and bounded widget_stats.py reader. The JS return is **not** an HTTP
identity header or external grant. The future gateway must securely pass
verified context via an independently reviewed trusted local integration
against the same exact owner and expiry (never a public JSON assertion);
this cross-runtime connection and producer are not implemented here.
No stats route may be mounted until it has that review and real revocation
tests. No selected-reminder data is available by default.

## Verification

`synthetic-fixture.mjs` runs entirely in process, network-denied, in a
temporary in-memory SQLite store with invented identities. Fixture-only
email/password, fake owner relation, and trusted synthetic consent are not
production configuration. It checks PKCE with exact custom callback, resource
and scope, opaque token introspection, confirmed owner/client scope,
unauthenticated/duplicate header denial, explicit revocation and replayed
authorization-code rejection. It does not test the actual GitHub callback,
browser sign-in/consent UX, concurrency safety, TLS ingress, deployed
credential store, real native app or local statistics. Production rollout
remains blocked. Normal pinned dependencies and official migrations must be
validated on the target runtime, with fresh vulnerability review.

References (stable 1.7.32):
- https://better-auth.com/docs/plugins/oauth-provider
- https://better-auth.com/docs/plugins/oauth-provider/clients
- https://better-auth.com/docs/plugins/oauth-provider/tokens
- https://better-auth.com/docs/plugins/oauth-provider/resource-server
- https://better-auth.com/docs/plugins/oauth-provider/sign-in-flow
- https://better-auth.com/docs/authentication/github
- https://better-auth.com/docs/adapters/sqlite
