# Manual first-party one-note capture, default OFF

Review-only optional source. No public listener, scope grant, actual
credential/config, owner record, provider query or write, startup activation,
plugin tool, session sharing or live deployment. This slice reuses existing
capture core, fixed protected provider binding and exact prior AF_UNIX
peer/path/finite-receiver helpers (not recent keys/actions or general API).
Do not include in legacy assembly. Owner's existing private Mem0 provider
and recent reader unchanged.

## Minimal owner workflow

Proposed canonical URL (not live):
https://waypoint.403.wtf/auth/integrations/memory/capture

Normal existing verified first-party Waypoint owner cookie/session, no
additional Mem0 login. Paste/type one note (max2048 UTF-8 bytes) into the
form, click Review memory, see exact text and local processing destination,
then Confirm and save (proposal valid 120s; consumed once). Plain text
only in this minimal form, pasted links retained literally, no fetching,
file read, upload, URL processing, model use, autonomous capture or auto
save. Existing plugin local draft can be copied/pasted manually, no silent
handoff or broad tool. Plugin Save stays disabled until trusted private
app-to-owner review transfer independently supported and approved.

Page/script are exact GET paths with owner-only current cookie, no
bearer/iframe, same origin and no query; three exact POST paths
/api/integrations/memory/capture/{proposal,save,cancel} require exact same
origin, one raw cookie, content type, intent header
X-Waypoint-Memory-Capture-Action (single exact action), no authorization
bearer, canonical bounded JSON and exact input shape. Trusted normal
ownerSession factory rechecks actual issuer current owner/session; no
client proof/owner/scope parameter. Content/nonce kept only one short
server-memory draft, no URL query/body echo outside private no-store
owner form, no browser persistence. Render reviewed text via textContent,
no HTML injection or auto submit. Editing clears the local review; a new Review replaces the prior pending draft, cancel consumes it, and unconsumed server proposal expires.
Expired/wrong session/replay/changed text rejected. A separately verified
normal owner action consumes exact review and mints one short authenticated
write proof. Button click is a UI affordance, not a standalone server
permission grant. If already dispatched, no undo/cancel promise; ambiguous
transport/expiry/session loss returns uncertain, no auto retry or
unverified success. Only status/count response, no point ID/excerpt.

Explicit approved save invokes existing provider capture core once, with
proof and exact text/digest; current fixed owner Namespace, current
processing attestation and provider shared Gateway lock. No existing record
search/list/read: direct infer=False and exactly returned new ID verification
(owner, text, digest, source kind), durable protected receipt ledger prevents
duplicate retry, and a fresh request for the same unresolved owner/digest/
processing receipt is also blocked until reviewed reconciliation. Unknown
remains uncertain. Read preview has independent
recent scope and owner action; no automatic read following save.

## Separate narrow transport and activation gates

Canonical protected dedicated provider directory /run/mem0-capture
(provider uid:dedicated group, mode2750), single write.sock mode0660.
New distinct mem0-capture-bridge group must be separately approved (do not
broaden general mem0-client or existing recent-read group). Exact current
auth process UID/GID and provider static UID pinned, Linux SO_PEERCRED on
receiver; exact canonical parent/socket ownership+modes+inode pre/post on
caller, no proxy/fallback/public TCP. Frame 4byte length + compact JSON
envelope; max8192 request/1024 response, exact separated HMAC domain
and audience waypoint-mem0-capture-v1, independent 32-byte raw
MEM0_CAPTURE_WRITE_KEY matching only two trusted endpoints (proposed name,
not provisioned). No recent control/read keys or current general bearer.
Exact fixed scope memory.ingest_explicit, one HMAC-authenticated request
with account/session/consent/binding/digest/text/decision, proof <=30s
and decision fresh <=5s, HMAC response exact audience/nonce/status/count.
Transport trusts only protected owner mapping and checked first-party
bridge; no browser/model-provided namespace/account/token key. In-process
bounded replay fence plus existing durable exact receipt. One receiver
thread, shared provider lock nonblocking; on shutdown stop closed before
shared provider close, if unresolved worker do not close shared Memory
under it. HMAC/write proof is a deliberate one-shot action, not ongoing
session synchronization; subsequent auth session revocation cannot
guarantee undo of already admitted save, result suppressed/uncertain.
Distinguish this committed save from revocable/passive recent preview.

Actual operator must separately approve fixed existing Waypoint owner
accountRef→Mem0 principal/store_ref (not merely membership), write scope,
local exact pinned processing/telemetry-off/inference-disabled and raw
debug/log suppression (installed Mem0 SDK includes raw text debug in
create_memory). Independently authorize dedicated write key/group/socket and
separate protected durable ledger (current trusted connection must be
receiver-thread-usable under same Gateway lock, protected exact schema).
Both auth/provider policies default absent/false; only verified protected
operator config, exact owners/identity and required key metadata permit
activation. No current provider service.py, auth service.mjs, HTTP
adapter, group, key, credential, store, listener or enrollment changes.
Proposed owner page is NOT live. Future startup composition must explicitly
invoke owner gateway with exact existing normal Waypoint ownerSession
factory and narrow bridge, preserve current Apple/GitHub/MCP/Notebook/recent
routes, map five exact paths from CAPTURE_PATHS and only the
X-Waypoint-Memory-Capture-Action raw intent header to its HTTP context.
Provider source composition after protected review loads the exact new
write socket factory, uses existing Memory/Gateway and approved isolated
ledger/attestation, never opens a second instance or changes general API.
Auth-first, then verified current dynamic peer pin for provider restart,
separate explicit maintenance approval, no user data read on mount/page
load. No new consent scope in MCP or model-callable tool. Rollback only
this optional source/policy/key/socket, preserve existing stores/receipts
and unrelated auth/session state, do not delete uncertain record.

## Fictional evidence

owner_gateway.test.mjs: 4 owner-page/draft/session/action/replay/uncertainty
checks (no writes on mount, page, proposal, invalid actions).
test_protocol.py + prior test_provider_binding.py: 12 pure stdlib tests (including a new request cannot repeat the same unresolved write).
Actual source-only Linux fixture uses isolated network namespace with lo
down, no external routes, distinct nonroot provider/auth UID/GID and only
synthetic shared group/key; a wrong effective peer with group and valid fake
frame is rejected. Existing real Node gateway/bridge and Python socket
receiver conduct owner review→explicit confirm→one verified fake add/new
ID get, generic receipt, replay rejected. Exact source/fixture hashes
checked before/after, test socket closed, no real provider state/access.
Fixture supports temporary paths only through explicit source fixture
entrypoint; production factories enforce exact canonical paths. No
autonomous ingestion; no production activation by these tests.
