# Memory recent preview: independent service rollout contract (SOURCE ONLY)

**Not deployed, mounted or authorized.** Parked source prepares separate
owner-browser approval and in-process provider binding for the previous
five-file memory/recent projection. No actual owner namespace or Memory
data queried, no protected config/credential values read, no actual grants
issued and no live service restarted. Fake fixture callbacks are not working
transports or authorizations. First use requires review and explicit owner
approval.

## Verified existing service identity and boundaries

Read-only reviewed target source/service metadata, 2026-12-26:

* mem0-private.service loaded+active, user mem0-private, primary group
  mem0-client. Unit /etc/systemd/system/mem0-private.service, pinned
  /opt/mem0-private/current -> /opt/mem0-private/releases/48b95c53a0c8cad0.
  Source hashes:
  * gateway.py d2a63571dc0ae800f4167efdeffc4562d8a24943f1f30c16d56b30290a4ba414
  * service.py 8c94a1b12e06d82bb9fd79f048ca0425b8c7a6f0c261cc22d5b7f01f9956ed04
  * asgi_gateway.py a55b2d06bc0fc7f992f82fe76680f669f469980eb9753eeef5b475fbea54bcc6
* service.py:main creates one memory.sock under its RuntimeDirectory
  (0750), socket 0660, Uvicorn on AF_UNIX only. State directory 0700;
  UMask0077, ProtectSystem=strict, ProtectHome=yes, NoNewPrivileges=yes,
  RestrictAddressFamilies=AF_UNIX, audit hook prohibits outbound connect/DNS.
  Preserve all of these. No new TCP/public HTTP/external model call.
* Gateway.call ONLY permits add/get/search/delete, current bearer hashing,
  exact owner set and shared RLock. MemoryASGI ONLY accepts POST exact
  /v1/memory on current socket. **Do not add recent/control to this endpoint
  or give Waypoint its general bearer/socket/group.** Keep existing clients'
  permissions and wire behavior unchanged.
* service.py:open_components returns existing Mem0 Memory and Gateway.
  Mem0 2.2.1, qdrant-client 1.21.0 pinned; fixed collection private_memories
  embedded locally. SDK exposes memory.vector_store.client.scroll and
  collection_name; current Gateway owns _memory, _owners, _lock. Existing
  Memory.get exact point reader stays inside provider after authorized
  ordered metadata query, never a Waypoint-general API. Private local
  database/schema/index/data remain unopened/unqueried by this work.
* waypoint-auth.service active UID/group waypoint-auth, UMask0077,
  ProtectSystem=strict, ProtectHome=yes, NoNewPrivileges=yes, AF_INET/AF_INET6/
  AF_UNIX. Reviewed private service source sync/auth/{service.mjs,
  http-adapter.mjs,issuer.mjs} is the same-origin owner authority to extend
  only after activation review. Existing issuer.resolveOwnerSubject,
  issuer.ownerOnly(userId), issuer.auth.api.getSession with cookie-only
  headers and disableCookieCache/disableRefresh provide current verified
  browser owner. Browser cookie is not an MCP grant. Separate active SDK
  sidebar-apps-waypoint.service UID/group sidebar-apps-waypoint must receive
  neither general Mem0 privileges nor any grant-control secret.

No current mapping from Waypoint protected owner to exactly one current
provider principal was established from protected config/credentials.
Operator must verify relationship by already-authorized provisioning
mechanism (boolean match/non-match only, never publish IDs/credential
contents), bind to fixed independent provider policy. UI never enumerates
principals or accepts client-selected namespace; no silent broaden from
narrower authorized namespace.

## Provider-side source release

Package prior memory/recent/provider_recent.py and new memory/activation/
{provider_binding.py,consent_lease.py} in the **same provider process**,
preserving relative imports (memory package namespace in dedicated release
folder). Pure Python provider modules need no MCP dependency. Pass existing
m,g from open_components, protected reviewed exact policy,
ProviderConsentLease.resolve_current and approved flag ONLY after trusted
service-manager review.

* compose_recent verifies existing Gateway/Memory relationship, fixed
  private_memories, bound provider owner membership, fixed store and uses
  precisely the existing Gateway RLock. Busy old operation => unavailable
  rather than another queue or parallel database open; release in finally.
  Reject other instances/collections; disabled before inspecting Memory
  arguments. Constructor gets zero records, calls no Qdrant or index
  creation, changes no state. No second process opens Qdrant.
* ProviderConsentLease holds one transient approval, max 300 seconds,
  exact fixed provider policy and separately sealed control/read authority.
  Approve initializes metadata lease only. Recheck exact active admitted
  request, expiry and grant before/between/after query and point reads.
  Read nonce admitted once; exact admitted object required for internal
  checks; finish_read in transport finally. Disconnect invalidates
  immediately; replay tombstones/time/capacity fail closed. Restart discards
  all state. No durable grant, background read, secrets/IDs/excerpts in logs.

**Real dedicated provider transport still required, not implemented here:**
distinct private AF_UNIX listener in same provider process, proposed
/run/mem0-recent/bridge.sock; 0660, separately scoped parent/group (e.g.
root-provisioned mem0-private:mem0-recent-bridge directory with setgid and
non-world-searchable). Review exact socket/parent identity, narrow writable
runtime exception and dedicated group with only verified provider/auth bridge.
Do not change old RuntimeDirectory/StateDirectory modes, general privileges,
public proxy/TCP/direct SDK socket. Validate actual peer identity on OS and
independent application proof.

Proposed exact POST /v1/recent/control (approve/revoke only), POST
/v1/recent/read (read only). No general op, client-supplied user_id, record
IDs, filters, query, dates/counts, path, pagination or arbitrary data-bearing
calls. Strict raw path/method, one Host/content-type/content-length/proof,
duplicate JSON field rejection, bounded ~2KiB requests/~8KiB responses, no
compression/chunking/redirects, no response logs; one in-flight read.
Use newly provisioned distinct 32-byte-or-stronger per-channel credentials,
proposed names MEM0_RECENT_CONTROL_KEY and MEM0_RECENT_READ_KEY. Sender only
trusted waypoint-auth; receiver only Mem0 provider. Never reuse general
Mem0 key/app token/MCP header key. Provision only with separate operator
approval; no values in repository, response, fixture or log. Verify
domain-separated versioned proof MAC over channel audience, exact method/
path, raw-body digest, scope/account/session/consent/binding refs, fresh
nonce and integer issuance/expiry; constant-time compare, <=30s, strict
fields/time/cardinality, no caller-provided authority boolean. Browser does
not sign. After proof validation, reviewed decoder constructs VerifiedControl
or exactly one VerifiedRecentRequest; invokes sealed control or admit_read
-> bound recent reader -> finish_read in finally. Fresh nonce each action,
no retry after ambiguous admission; normalize integer seconds at transport
(boundary owner bridge uses ms). Provider metadata query <=3s; total <=5s;
no provider calls on status/proposal/approve; synchronous embedded adapter
cannot forcibly interrupt slow call, discard result. Control failure fails
closed and provider lease expires; no claim of confirmed revoke on failure.

Dual listener lifecycle pending engineering gate: review how to run/close
both listeners under existing Uvicorn shutdown contract, preserve existing
gateway and permit old gateway to work if only recent listener fails. No
second database client, permission/lifecycle changes or listener created
in this candidate.

## Exact first-party owner UI/API candidate

owner_page.mjs top-level https://waypoint.403.wtf/auth/integrations/memory/recent
and exact /browser.js subroute; **not routable yet**. Existing Waypoint owner
sign-in if needed; no Apple/Google/Mem0 password or broad grant required.
First-party no iframe/CORS. No HTML insertion of content, automatic read,
polling or persistent browser storage; dates actual record creation.
The browser independently accepts only an exact bounded UTF-8 response and
an immutable ID-less date/text snapshot matching the explicit approved window,
with at most five rows and a fresh observed timestamp. Previews stay hidden
until a trusted Show action; dual wall and monotonic deadlines cap display at
30s or the earlier remaining lease/freshness bound. Either expiry or clock
rollback fails closed; a suspended monotonic clock cannot extend the wall
deadline. Background, navigation, focus/resume/pageshow, window change, review
restart and disconnect wipe local state and pending results; a fresh explicit
Review/Show is required. Local one-shot timers only hide content, never fetch
or extend consent. The server remains the sole
authority for the owner/session/provider binding; capture/save is separate.
Controls: 7/30/90 days -> Review access -> Allow recent previews for five
minutes -> Show recent memories -> Disconnect. No manual memory IDs.

All five actions POST /api/integrations/memory/recent/<action>, exact
same-origin cookie, 1 content-type application/json, 1 Origin exact,
1 X-Waypoint-Memory-Action: <action>, no bearer, duplicate header/JSON,
query or noncanonical JSON. Current owner session verified by real existing
issuer interface, no UI claim. Exact requests and response:

* status {} -> disconnected or approved + scope/window only; no memory read.
* proposal {"windowDays":30} (7/30/90) -> proposalId (43 random URL-safe
  chars; 120s, same owner/session), fixed scope and namespace summary,
  max5, creation date + short text. No provider read/grant.
* approve {"proposalId":"<exact pending>","consent":true} -> one-time
  same current owner/session explicit click, only successful if separate
  control callback acknowledges exact short provider consent. No query.
  Fixed protected owner binding, browser never supplies arbitrary IDs.
* read {} -> explicit click with current <=300s grant and exact same
  owner/session, reverified before/after, one in-flight/minimum 2s between
  reads. Only dedicated callback. Response {status:"ready",windowDays,
  observedAt,rows:[{createdAt,text}]} with bounded newest date order;
  <=5, <=180 chars. No IDs/raw records/vectors/logs. Empty means no eligible
  dated records in selected window, not empty account.
* disconnect {} -> local invalidation now, exact provider revoke, discard
  in-flight result; confirmed only if provider acknowledges. Otherwise
  unavailable and short provider grant expires. No deletion of memory.
* Owner change/expiry/restart -> disconnected/unavailable. No stored cookie
  or automatic extension. Future durable consent needs independent retention/
  revocation and explicit owner approval.

Mount page/API via existing auth createHttpAdapter exact raw routes,
preserve cardinalities/no-store/frame denial/no CORS/current owner check.
Separate original protected policy proposed memoryRecentAccess schemaVersion
1, mode owner-recent-readonly-v1, scope memory.preview_recent_selected,
bindingRef and accountRef from independently verified operator mapping. No
merged enrollment/client state or HTTP flag; page code not actual transport.

**ChatGPT MCP app later:** first-party cookie is NOT an MCP credential or
usable in sandboxed iframe. Existing selected-ID Memory tools cannot be
broadened. Dedicated zero-argument memory.preview_recent_selected only
after actual host-private metadata and exact authenticated registered
app-client/session binding proven; use prior OptionalRecentBinding and
UI-only _meta.memoryRecentRowsV1, model-visible status/count only.
Independent owner-approved exact app session grant or supported binding
needed, no reusing cookie-only browser consent/client-supplied caller ID/
arbitrary header. Control stays with owner authority, not plugin/model.
App currently disconnected; no new scope/catalog/registration/route/live
transport. First-party path is limited first stage, not a claimed plugin grant.

## Independent rollout gates (root review)

1. Park these files and previous five Memory recent files in private repo
   with review-only CI. No activation of legacy assembly/plugin/Mem0/sync.
   Exact synthetic dependency, tests/source/secret scan; verify pinned
   service identities above. Drift => review, not blanket overwrite.
2. Prepare two separate review artifacts (provider previous/new modules +
   real vetted narrow ASGI/socket transport; Waypoint auth page/gateway +
   exact vetted sender/activation). Pin module/transport/source identities,
   isolated nonroot fictional principals/Qdrant :memory:, no production
   accounts/state/sockets/credentials. Test malformed/duplicate proof, wrong
   peer/channel, replay, timeout bounds, revocation, old route unchanged,
   no query on status/approve and lifecycle. No live index/state migration.
3. Separately review protected exact owner mapping, dedicated credential
   provisioning/modes, socket rights/peer scope, sandbox, dual listener
   lifecycle, idle-safe service restart and rollback. No deploy unless
   separately approved. Install disabled first, verify old service behavior
   without real memory queries and anonymous denial. Preserve old release
   pointer/unit exactly; no data change or broad privilege.
4. Protected activation after gates: exact owner page and narrow receiver;
   normal owner explicitly approves window, then chooses explicit read.
   Verify with owner, no actual content in agent logs. Check revocation/
   expiry and actual UI without unrelated reads. MCP only after host-private
   metadata/owner client-session scope proven on fictional data and explicit
   actual owner app approval. Failure -> disable optional routes, revoke
   transient grant, remove only new socket/receiver/key after review,
   restore prior service release/unit; existing Mem0 state, credentials and
   other apps untouched.

## Tests

13/13 Python fictional fixtures (provider binding and lease including
disabled pre-access, owner/store, authority/replay/expiry/revoke, actual
same-lock contention, no point read after revoke), 9/9 Node owner
gateway/page tests (same-origin owner/session, no automatic read, explicit
approval, revoke during read and malformed result). Earlier actual
Qdrant-client1.21.0 :memory: ordering fixture and 8 recent projection tests
still apply. No real transport/key/identity provisioning or service change.

## Parked owner composition seam

`owner_activation.mjs` joins the already reviewed page, gateway and dedicated
bridge as an isolated optional source adapter only. Not imported by the active
issuer, service, adapter, SDK or release assembly. No actual keys, readiness
probe, host policy, routes or deployment are supplied. Absent explicit protected
approval and enrollment-closed state, exact owner/account/binding and distinct
fixed dedicated peer/channel policy, it returns an inert 404/no-op without owner,
credential, socket or provider access. A separate trusted service-manager
readiness verifier must establish the current exact provider owner association,
actual peer identities, distinct scoped group, both dedicated listener identities
and lifecycle; no live verifier is implemented here. The protected lifecycle
policy must pin actual provider/auth release and service-invocation identities;
the detached exact typed receipt must independently match every pin, both
listeners and mapping. A trusted service-manager AbortSignal must permanently
invalidate this instance on release, invocation, group or ownership changes.
A bounded (three-second) metadata-verification call receives that signal's
short deadline, never a provider API. Null, malformed, stale (>=30s), future,
rollback, mismatched or aborted evidence leaves the composition unavailable
without owner lookup. Only after this initial exact detached receipt passes
may the two existing owner checks run, with the same receipt revalidated before,
between and after them and before bridge creation. The bridge's configured
`available` is not alone proof of readiness. Only the existing maintained bridge
receives separately provisioned key buffers; this seam reads no credential file.

After infrastructure verification, the exact top-level page and script are
static: no provider, owner lookup, renewal or consent on mounting. Only the five
existing first-party POST actions, with unambiguous same-origin action headers,
may request fresh metadata verification against the same pinned lifecycle; the
existing gateway still verifies every original action and owner/session check.
No bearer, arbitrary routes, capture, MCP integration or broader Mem0 API.
Freshness is enforced at the route, every actual owner or socket callback and
response boundary by both wall and monotonic limits, with an idle one-shot local
expiry (no background renewal, owner or provider read). Replay of the same
observation cannot extend its original deadline. Expiry, rollback, verification
failure, trusted lifecycle abort or exact owner mismatch permanently closes this
instance: reject new owner/socket work, wipe bridge keys first, drop outstanding
results, and close local gateway state without sending a revoke to an unverified
peer. A provider operation that already started under valid readiness may still
finish; do not assert cancellation or confirmed revoke. Its independent short
lease expires. Normal explicit shutdown attempts existing ephemeral revocation
only while still verified, then wipes bridge keys; failures are not confirmed
revocation. A future trusted lifecycle manager must establish a new verified
instance after expiration or invalidation under the original protected approval;
a browser request cannot reactivate the old instance or keep it alive by stale
metadata. Actual lifecycle manager/transport shutdown behavior is still an
independent activation gate. This is not activation authority or proof of
availability. Actual active auth source lineage, independent provider lifecycle,
fixed owner binding and owner-approved dedicated credentials/group must be
reviewed before exact auth route/service integration; preserve old app, issuer,
general Mem0 and capture. The existing provider and all default grants remain
unchanged.
