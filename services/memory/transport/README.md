# Dedicated private recent Memory transport — source-only, disabled

This optional source supersedes the **proposed HTTP transport** in
memory/activation/README.md with a tested finite local protocol. It depends on
the reviewed memory/recent and memory/activation source slices. It does not
themselves mount a route, start a listener, read credentials, or grant scope.
No current or actual provider data was touched. Existing mem0-private
memory.sock /v1/memory remains unchanged, no general credentials/group
distributed to Waypoint or SDK runtime. No new public hostname/TCP connection,
subprocess to read the production database, package installation or scope.
The only real socket test below was a separate synthetic local Linux
fixture, not an existing service socket.

## Exact split

Provider code is protocol.py + provider_socket.py. A later reviewed Mem0
service composition passes existing m,g from pinned open_components,
fixed ProviderBindingPolicy, current exact service identity SocketPolicy and
separately approved already-protected control/read 32-byte keys. This
constructor calls the existing reviewed ProviderConsentLease and
compose_recent, which uses the SAME pinned Gateway RLock, existing Memory
instance/client, fixed private_memories collection and exact provider owner.
No second Qdrant instance or general operation (except the synthetic fixture
in this source) and no owner discovery. A wrong store/owner/Gateway/collection
or missing config fails disabled. create_recent_sockets is inert unless
approved=True with exact dependencies; then only explicit start() opens
its two local listeners. Do not call in existing service before reviewed
activation. On Linux verify kernel SO_PEERCRED exact expected nonroot UID
and effective primary GID before reading any frame (PID positive). No MAC,
socket header, browser field, local UID fallback or alternate OS identity
is accepted as substitute. Same-group different UID is denied. Credentials
are independent second proof, not a group privilege. Both listeners serve
at most one connection at a time (backlog 2), control independent of read so
revoke can run during provider read. Query acquires existing Gateway RLock
non-blocking and preserves normal general operation semantics.

Production proposed directory **/run/mem0-recent** fixed at trusted service
composition (PATH constant; policy injection only for protected configured
identity/synthetic fixture). Exact socket basenames **recent-control.sock**
and **recent-read.sock**. No relation to existing /run/mem0-private/memory.sock.
Parent mode 2750, provider UID owner, independently scoped bridge GID group,
canonical path/no symlinks; child sockets mode 0660 provider UID/group and
single link, exact inode through lifecycle; never replace a pre-existing
socket. Only own inode cleanup. Node bridge validates same parent/socket
identity pre-connect, after connect, and before accepting response. Node
does not expose SO_PEERCRED; provider proves response possession of dedicated
channel key, protected server path/identity checked in client, and provider
checks actual client kernel UID/GID. Dynamic service UID/GID must resolve to
actual currently verified waypoint-auth primary service UID/GID; not a static
guessed UID, request field, broad group, root or another process. Distinct
bridge directory group allows auth process traversal; exact actual UID/GID +
credential still required. Existing mem0-client group and old runtime/DB
modes untouched. Parent and modes/OS ACL, narrow write sandbox, service-
manager credentials/UID lifetime and post-restart identity re-binding
require separate operator review; not installed here.

Waypoint side bridge.mjs only runs in authenticated owner authority
(waypoint-auth), not sidebar SDK runtime, browser or model. Static
createRecentBridge approved flag, protected fixed directory/provider/peer
policy and distinct buffers for proposed systemd credential names
MEM0_RECENT_CONTROL_KEY and MEM0_RECENT_READ_KEY. No secret loading/generation
here; use only newly provisioned dedicated per-channel key material, each
exact 32 bytes, distinct, never general Mem0 token/app key/MCP context key.
No credential in a URL, git source, logs or response. Fixture keys are
fictional deterministic bytes only. available means configured source object,
not successful connection or permission. Node maps bounded owner-browser
gateway callbacks only: control.approve(exact grant), control.revoke(exact
grant), read(exact grant with short proof). No user-chosen destination, IDs,
owner namespace, filters, count, arbitrary URL, file, general socket or
fallback. One connection/one frame/one response/EOF, deadline 9s, no
automatic retry; cleanup key copies on close.

## Finite wire protocol v1

AF_UNIX stream, exact one network-big-endian uint32 byte length followed by
compact JSON envelope and orderly half-close (EOF). Request envelope
<=2048 bytes; response <=8192 bytes; exact length, duplicate fields,
trailing frames, malformed UTF-8/JSON, key/nonce/proof, invalid fields and
unknown actions rejected. Python strict JSON duplicate detection plus
canonical base64url; Node canonical reserialization rejects duplicate and
ambiguous response fields. Outer fields exactly body (unpadded canonical
base64url UTF-8 inner JSON) and mac (base64url HMAC-SHA256).
MAC domain: UTF-8 "waypoint-mem0-recent-v1" + NUL + channel (control/read)
+ NUL + direction (request/response) + NUL + exact raw inner JSON bytes,
using channel-specific dedicated key. Constant-time verify. Request proof
covers version 1, audience waypoint-mem0-recent-v1, channel, action, fresh
43 URL-safe character nonce, integer second issuedAt <= now < expiresAt,
validity <=30s, and fixed payload keys. Signed responses bind version,
audience, channel, exact originating nonce, issuedAt within request window
and bounded result. No provider error text. Bad peer/frame/auth => close
with no response; verified denied request => signed unavailable (where
safe). Never echo request/secret/nonce to browser/model; no logs.

Control only approve or revoke. Payload accountRef/sessionRef/consentRef/
bindingRef/scope (memory.preview_recent_selected), windowDays 7/30/90,
decisionAt/grantExpiresAt (integer seconds, <=300s). From actual first-party
owner gateway's reverified exact action and ephemeral grant; provider
separately pins exact account/binding and provider owner mapping, no raw
Mem0 owner selected by caller. VerifiedControl sealed by trusted receiver.
Respond result status ok/unavailable; no data. Provider lease replay fences,
short exact grant and revocation; new approval cannot overwrite active
different grant. Existing owner gateway proposal/approval must be explicit,
no read on page mount/connect/approval/status.

Read only recent. Payload exact accountRef/sessionRef/consentRef/bindingRef/
scope; no filters, IDs/window/count/namespace/record requests. Provider
checks account/binding and admitted single-use VerifiedRecentRequest,
resolves window from approved lease, previous authorized ordered metadata
+ at most five owner-verified exact point reads (no paging/full lists/semantic
search/vectors). Each read checked before/between/after, bounded projection
once more at transport. Separate control connection can revoke during query
or point reads; result then discarded. Final bounded send linearized under
same lease lock, so revoke ACK cannot overtake successful already-ordered
send; receiver owner gateway independently invalidates in-flight display
on disconnect, rechecks current owner/session/grant. Shared Gateway
operation lock unchanged. Slow reads not force-aborted; discard result,
no automatic retry. Socket reads 2s, write max2s, provider operation budget
from prior adapter <=5s. Provider close() closes lease/listeners, waits for
worker termination and unlinks own paths. If close returns false (stuck
synchronous read), caller MUST NOT close shared Memory/Qdrant object while
worker active; lifecycle process-manager shutdown remains separate review.

Read result only unavailable or ready with rows up to 5
{id,createdAt,text}, windowDays, observedAt. Bounded exact data, actual
provider creation, <=180 chars plain text, correct date range/order, no
raw provider records/vectors. Bridge re-verifies response shape/order/
freshness; browser gateway drops point IDs, only date+text exposed to
authenticated owner browser. No model-visible excerpts/tool registration;
future app-only metadata envelope is a separate consent/session/host-proof
gate in earlier Memory recent contract. No actual scope granted.

## Evidence and independent rollout remaining

8 Python protocol fixtures, 3 Node bridge fixtures on Mac. Actual isolated
reviewed target nonroot/nobody with no-network namespace and empty fixture HOME used
pinned Gateway source SHA d2a63571dc0ae800f4167efdeffc4562d8a24943f1f30c16d56b30290a4ba414
and exact Qdrant-client1.21.0 :memory: on all fictional rows; existing
Gateway code instantiated with only synthetic owner digest/record mock and
in-memory receipt ledger, never actual Mem0 state. Wrong nonroot UID (same
permitted socket directory group) ran only synthetic client in same isolated
namespace and failed SO_PEERCRED despite valid fixture key. Real signed
control/read nonce replay refused, incorrect channel/key/framing/expiry/
foreign binding refused, no query without consent/after revoke; actual Node
owner browser gateway -> dedicated control/read sockets -> provider ordered
reader showed five dates+short texts without point IDs. Revoke concurrently
with synthetic in-flight point read, discarded output. Precisely three
fictional bounded metadata queries, 2 admitted reads x5 plus revoked
in-flight 1 point read, excluded foreign/older rows; no production
collection open, provider credential, actual consent or data. Sockets
closed and only created exact fixture inode unlinked.

**Still not a production activation:** reviewed real owner mapping, exact
peer UID/GID current authoritative service identity, dedicated keys and
protected path/group, separate service-manager provisioning, normal
provider/waypoint-auth release packaging and lifecycle, safe disabled
candidate startup/legacy API parity, idle-safe restart/rollback and explicit
owner approval. Start only after prior provider open_components complete;
stop dedicated threads before close_components. No existing unit or process
modified. Waypoint auth original protected config + current owner API must
explicitly enable the separate browser gateway using bridge callbacks;
browser cookie not MCP grant, reject arbitrary model/browser headers. Actual
owner/namespace approval and one explicit read only through reviewed
first-party page. If any gate fails leave disconnected; no general route,
new service listener, group or permissions created. Future exact per-app
MCP scope/host-private proof is independent and not implemented.
