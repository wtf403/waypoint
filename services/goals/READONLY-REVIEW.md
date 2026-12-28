# Parked existing-only Goals read adapter — HOLD

This independent source-only adapter is not registered or imported at runtime.
The existing GoalsStore writer/provisioning source, app/issuer/host and scopes
are unchanged. This is not a release, migration, owner consent or deployment.

Why separate: GoalsStore's constructor can initialize a missing file and its
connection is writable. The new ExistingGoalsReadStore deliberately does not
inherit the writer, instantiate it, or expose prepare/commit/edit_version.
It reuses the exact existing two READ projection functions and schema validators
on its own existing-only read transaction. The optional wrapper is off unless
explicitly enabled by trusted operator configuration, and storage failures
return fixed disconnected/unavailable envelopes rather than interrupting the
core runtime. It does not look up a real path or owner at import/bind time.

## Storage prerequisite (unverified; no default)
An independently reviewed read-only filesystem view of the existing app-owned
private canonical database and parent is required. The app writer keeps its
original writable view; never change its mount, mode, ACL or ownership. Reader
requires non-root identity, directory 0700, file 0600 and single link, no symlinks or untrusted writable
ancestors, exact inode/device identities, read-only statvfs flags for **both** the file and
parent, rollback header 1/1 and no existing -journal/-wal/-shm. Unknown mode,
locked/recovery state, stale or replaced path, schema mismatch, WAL, or missing
database are unavailable; no creation, journal conversion, recovery, deletion,
migration or checkpoint. SQLite URI mode=ro/private cache + query_only,
trusted_schema OFF and memory temp storage are connection-local defenses;
no immutable/nolock flag and normal SQLite locks are retained. Exact existing
application id WGP1/user version 2 and schema metadata are verified, including
the exact expected SQLite autoindexes; no unknown extra SQL objects. A
connection-local SQLite value-length limit and bounded scan deadline reject
unexpected storage work before returning a projection. One read
transaction verifies schema again in its snapshot, checks identity/read-only
view and closes. A dedicated real read-only view must be verified, not assumed
from an operator flag. No actual database, mount or storage path reviewed yet.

## Authority and result
Only separately authorized server-internal VerifiedGoalsContext with exactly
goals.read and existing audience/owner/session/request binding/expiry and
explicit user-selected owner-browser transport, rechecked before and after the
bounded read. Generic MCP-bearer reads are refused until a separate reviewed
app-only origin/grant proof exists. The future trusted gateway must explicitly
select the Goals view, independently verify the grant
and preserve private app-only/first-party output boundaries. No caller-provided
owner, path, auth boolean or default base MCP scope. No new registered tool,
route, client, auth or runtime mount. Existing Goals v2 and separate life-areas
v1 envelopes unchanged; ready review:null means valid selected empty review,
not a disconnected owner account. Results are fresh detached snapshots, not
mutable store objects; changing a returned JSON value cannot change storage.
Stored 12 ratings remain 1–10 or null and
latest authored dated snapshot, no inference. No direct MCP writes; preserve
the current owner-confirmed writer and immutable one-review-per-date semantics.

## Verification status
Source-only HOLD. A focused check on Max's Mac used a fresh, fictional two-owner
store made with the existing writer and a disposable actually read-only HFS+
disk image, never owner data or an existing app database. Exact Goals v2 and
life-areas v1 reads returned the selected fictional owner only; expired,
write-scoped, generic MCP-bearer and non-selected contexts refused. Disabled,
missing, writable, malformed, version-1, and sidecar cases returned fixed
disconnected/unavailable envelopes without modifying storage; edited detached
results did not change rereads. The image was detached and the exact temporary
scratch removed. No route, service activation, deployment, or routine suite ran.
This does not prove live owner storage, actual concurrent writer locks or
recovery, the selected-read gateway, or provider authorization. Before release,
independently review the source and those remaining production prerequisites;
app-owned storage at-rest protection/recovery/retention approval is separate.

## Parked owner-selected read API boundary (source only)

Actual dependency check, UTC 2026-12-28: private main private-source-review-required. The
current reviewed target systemd service-name/state inventory contains active
`sidebar-apps-waypoint.service`, `waypoint-auth.service`, `waypoint-caldav.service`
and inactive `waypoint-habits-sync.service`, but no Goal-named unit or unit file in the bounded check. No Goals DB,
rows, owner identity, credentials, configuration values or mount were opened.
The checked-in `sync/runtime/server.py` currently returns disconnected for
`life_os.read(view='goals')`. That generic tool requires `waypoint.mcp.read`,
not `goals.read`, and cannot prove selected owner-browser intent. The current
React host invokes that generic tool on a trusted Goals nav click; actual
host-mediated private app origin/request proof is not transported. `App.tsx`
passes only `result` to `Goals`, not a verified life-areas projection; the
standalone browser host is disconnected. Do not turn the general MCP tool,
app mount, restored tab or fictional fixture into an owner grant.

New `goals/activation/owner_read_gateway.mjs` is parked (not imported by
any live Node service, SDK, HTTP adapter, release runtime or provider). This
is the first-party auth-service side of the separate reader, not a deployed
Goals server. It requires **default-off protected configuration** from the
original service-manager settings (never enrollment/client state), enrollment
closed, independently approved exact `goals.read` scope, audience
`waypoint-goals-private-v1`, exact owner-approved dedicated read approval reference, exact owner partition and private storage binding,
receiver release/lifecycle identity. Trusted owner approval and current
issuer-to-partition mapping must be established separately, never inferred from
an empty store, email, general owner cookie, native token or MCP grant. A
separately reviewed dedicated receiver metadata verifier and authenticated
transport plus lifecycle AbortSignal (including release, invocation, scope,
owner or storage-binding changes/revocation) are mandatory. Neither verifier,
transport nor actual Goals service exists in this candidate. `configured`
means only an exact protected contract and injected dependencies, not readiness.

Proposed exact first-party routes, deliberately **not mounted**:

* `POST https://waypoint.403.wtf/api/integrations/goals/read-goals`.
* `POST https://waypoint.403.wtf/api/integrations/goals/read-life-areas`.

Canonical raw path only, no query, bearer or anonymous data, exact one same-origin
Origin/content-type/intent/cookie cardinality, intent `X-Waypoint-Goals-Action`
matching exact action, request body exactly `{}` and raw length two from the
trusted HTTP adapter. Existing issuer cookie-only `auth.api.getSession`
(disableCookieCache + disableRefresh), `resolveOwnerSubject` and `ownerOnly`
verify the exact current owner and same nonexpired session before and after
read. Strict same-origin action and session are server-checkable; a custom
header by itself does not prove a physical human gesture. A separately
reviewed private first-party owner page must send these actions only from an
explicit trusted pointer/keyboard event, no mount/background fetch, generated
model callback or restored-tab auto-load. That page/route review remains a
hard gate. Revocation invalidates the trusted lifecycle signal; no ongoing
session or authorization is assumed. Do not set new auth permissions.

One newly observed detached typed metadata-only readiness receipt per selected
request, max30s, includes exact verified current dedicated read approval and storage/owner/peer/release/invocation policy;
absent, malformed, stale or invalidated proof denies before owner lookup or
socket work. No caller may substitute a flag. Wall and monotonic expiry and
rollback checks apply before and after async stages. Each request takes an
early wall/monotonic anchor before metadata verification, and the independently
observed receipt and each owner-session expiry are capped against both that
anchor and its current observation. The server-selected action has its own
immutable ten-second wall and monotonic limit, additionally capped by the
original receipt and first verified session. Every metadata/owner/read/final
wait is bounded by the relevant remaining limits; the final owner lookup never
extends the original action/session deadline. A stopped wall clock cannot
extend the genuine remaining action time; any late or invalid admitted result
permanently shuts the instance, including a deadline crossed during final
owner verification or response serialization. The owner proof passes
only after actual session/owner authority returns the pinned owner. The
server creates a one-shot exact action/request ID and short (<=10s, also
bounded by receipt and owner session) expiry. The future dedicated receiver
must independently authenticate the fixed auth-service identity, verify exact
current consent/owner/session/request scope/audience/expiry, correlate this
one-time action and reject replay and stale/wrong binding before constructing
server-internal `VerifiedGoalsContext` and selecting exactly one method on
`ExistingGoalsReadBinding`. Never deserialize `authenticated`,
`request_bound`, `explicit_user_action` or `VerifiedGoalsContext` from wire
or model input; they are results of those server checks. Existing ordinary
internal app token, broad owner tokens, general Mem0 credentials and raw cookie
forwarding are out of scope. Only the scoped selected action and bound opaque
refs travel on the dedicated independently verified transport (not public HTTP).
No cookie, store filesystem path, goal ID, filters, arbitrary callback, write,
query or model-generated confirmation in the transport request. No retry
once admitted; provider operation that already started may finish but expired
result is discarded; an ambiguous admitted read permanently disables this
gateway instance rather than reusing it or starting another read. A trusted
operator must re-establish the verified lifecycle before creating a new instance.
Transport must independently
honor bounded cancellation and avoid logging body or private refs.

Receiver's authenticated response must match exact request ID/action and be
bounded compact UTF-8 canonical JSON from the corresponding existing
read-only binding. Gateway validates exact existing v2 goals / v1 life-areas
fields at every nested level, limits, real dates, milestone status/progress and
12 rating semantics, rejects extra/ambiguous fields, and rechecks same exact
current owner/session and readiness before releasing private no-store result.
No writer/version/intent/receipt fields, user/session/credentials or other
provider records are returned. Only selected owner-browser response; no model,
iframe, generic catalog or default app result. Existing writer, read-only store,
all goal/horizon/ratings semantics, app, service wiring and scopes unchanged.

Next prerequisite: owner review of a **real** dedicated nonroot Goals service,
exact source-reviewed read-only storage mount (if one actually exists), matching
owner partition, narrow auth-to-reader authenticated transport and lifecycle
manager, route+first-party UI explicit action and output privacy. The existing
Goal reader already checks read-only file/parent statvfs, no sidecars, exact
schema/inodes, separate owner partition and current explicit context; do not
instantiate the writer for reading or create DB/migrate while connecting.
If no owner store exists, offer explicit independently reviewed provisioning
and retention/recovery later; show disconnected, not fake empty success.
Only after a separate actual owner app-private origin/grant mechanism is
verified may existing ChatGPT Goals tab receive the separate selected
projections. Keep the deployed/registered generic MCP and stable shell intact.
