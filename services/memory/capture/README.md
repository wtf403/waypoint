# Selected dated Memory rows and explicit drop capture — disabled source contract

Source-only contracts. No listener, upload endpoint, real credentials, provider configuration, OAuth issuer change, broad memory listing, actual file reading/fetching, date/content exposure or active tool registration. Keep it out of legacy runtime assembly. The active owner-private Mem0 service's general add/search/delete/get surface is not a Waypoint authorization. No live selection, ingestion, preview or date read was performed.

## Verified provider capability

Mem0 OSS is a self-hostable engine for scoped messages, metadata, configured model and embedding provider. Official [OSS overview](https://docs.mem0.ai/open-source/overview), [memory flow](https://docs.mem0.ai/core-concepts/how-it-works), and [Python OSS source](https://github.com/mem0ai/mem0/blob/main/mem0/memory/main.py) distinguish fact extraction (default inference) from direct literal memory storage (infer=False). Current OSS add accepts messages, user_id and metadata; a generic arbitrary file path or URL retrieval argument is not part of that verified signature. Provider record models include metadata and creation/update time ([OSS model](https://github.com/mem0ai/mem0/blob/main/mem0/configs/base.py)). Verify exact installed SDK/version and result shape on synthetic fixtures before any configuration; this does not claim capability of the live pinned private release. Self-hosted storage does not guarantee all-local processing. Direct infer=False still embeds text via the configured embedder, so exact processing destination and owner consent must be independently verified and bound to policy. Never reuse a general Mem0 credential or broader ChatGPT connector grant.

File/URL ingestion and memory extraction are different jobs. A dropped link is not its web page and a PDF is not automatically safe text. No HTML fetch, filesystem path open, DNS, redirect, private URL retrieval, signed URL retention, PDF/Office/archive/image parser, automatic crawl, LLM summarization or file uploader here.

The official [Apps SDK file APIs](https://developers.openai.com/plugins/reference#file-apis) are optional ChatGPT-specific capabilities, not the current raw MCP Apps bridge. Future actual user-selected file transfer requires supported host capability, independently reviewed owner authorization, narrow authenticated transfer, size/content/format checks and exact host origin. A picker ID/download URL is not a write grant. Never use these to implement arbitrary network retrieval. No current host file access verified and no data transferred.

## First-party drop and write contract

Recognize a deliberate drop immediately and stage a review-only draft:
- Plain text or locally supplied UTF-8 bytes from specifically selected .txt/.md with matching text/plain or text/markdown; maximum 2048 UTF-8 bytes. No filesystem paths, binary files or decompression. Reject wrong type/encoding, empty, hidden controls or obvious credential markers; user must review the actual text. Filename sanitized display-only, never saved in provider metadata.
- Bounded HTTPS link reference (no userinfo, query/fragment, explicit port, IP, internal-looking name or percent escapes); draft explicitly says content not fetched. Never fetch the link, store reference only after approval.
- Mixed/multiple/oversized or unsupported items: show unsupported, let owner select one bounded excerpt. Do not silently summarize, truncate or auto-chunk.

A deliberate drop stages data, not silent writes. Current app host doesn't attest first-party human submission to backend. Show exact text/reference and processing destination; require normal owner authentication, trusted current same-origin session/CSRF/body/replay confirmation and explicit Save. Later clearly labelled drop-to-save could use the same trusted action contract once specifically approved; no arbitrary tool call or client boolean can authorize writes. No automatic conversation capture or saving.

Pure prepare_drop creates a draft with kind, text, source_label, digest (SHA-256 canonical kind/text/sourceLabel). Keep draft ephemeral in first-party review, not logs or model context. Scope memory.ingest_explicit is separate from metadata/preview, exact verified account/session/consent/request ID, content digest, short expiry, explicit submit proof supplied only by trusted server, owner-approved processing policy reference. No read grant implies this write.

MemoryCapture remains disabled unless actual owner consent resolver, protected dedicated ledger and exact narrow writer provided. ReceiptLedger rejects unrelated/malformed SQLite schema; trusted operator must provision a separate private durable connection/storage with review, appropriate permissions and durability/retention. No raw content/URL/filename/token stored in ledger; only opaque claims, digest/status, provider-binding digest and internal confirmed ID. Exact replay returns saved receipt; conflict denies; pending/ambiguous claim returns uncertain, never repeat add automatically. An exception after a write might mean commit: no guess, automatic retry, broad search or delete. Reconcile specific receipt only under review.

Provider-side pinned direct writer performs precisely one add(messages,user_id=approvedOwner,metadata={waypoint_source_kind,waypoint_ingest_digest},infer=False) within trusted provider. No general Mem0 client in Waypoint. Require actual ADD result with one UUID, then point-confirm exact *new* ID/current owner/text/digest before marking saved (write receipt proof, not broad read). Current grant checked before/after I/O; revocation after possible write blocks further reads and marks uncertain. Unknown exact provider shape fails closed. Receipt only {status:saved|denied|uncertain|unavailable,count:0|1}; no raw memory/body/URL/date/user ID. Newly saved item not automatically added to read selection. Real processing and persistence need separate specific owner approval.

## Dated read display contract

Existing metadata IDs-only schema and preview v1 unchanged. No date/title/text invented from metadata. Proposed separate memory.preview_selected_dated scope consent to exact 1–5 selected UUIDs, preview plus recorded creation date. Same owner/session/consent/short expiry/current scope. Provider-side exact ordered point reads, verify returned ID/owner/expiration and current consent before each and after all; no search/list. Output CallToolResult content=[] and structuredContent={status:ready|unavailable,count}, dates/text only in private app metadata memoryPreviewRowsV2=[{id,text,createdAt}]. Plain text <=180 Unicode chars. createdAt is *provider-reported memory record creation*, timezone-aware timestamp normalized UTC or null ("Date unknown") for missing/malformed/ambiguous/future. Not the event date, current time, last edited time or inferred date. New schema not mounted until actual supported host app-only delivery and separate consent proven. UI styling/list grouping separate.

## Verification and activation

Run isolated fictional tests python -B -m unittest -v memory.capture.test_capture in reviewed MCP fixture environment. No network or provider, synthetic in-memory/temp SQLite only. Initial private commit and current deployment unchanged. Optional source-only module, no new route/tool or granted scopes. Real activation requires actual first-party consent and submission authority, protected exact provider transport, verified processing destination, durable idempotency/reconciliation, private host metadata delivery and explicit owner approval. No bulk memory import, general account reads, auto-fetch, auto-save.

## Existing private provider binding — minimal activation path, still OFF

No duplicate capture or recent implementation: provider_binding.py composes
the existing MemoryCapture, PinnedMem0DirectWriter and ReceiptLedger in the
existing pinned Mem0 process, fixed existing private_memories collection,
same actual Gateway._memory and shared Gateway RLock (non-blocking admission,
no queue). Existing approved process model source confirms local CPU
all-MiniLM-L6-v2 pinned embedding, LLM disabled, telemetry disabled and
network restricted; exact actual activation must separately re-verify
pinned local processing and no content-bearing debug log. The pinned SDK
has a raw-content DEBUG statement in its record creation function; ensure
it is disabled before capture. Do not enable debug or attach raw payload
logging/trace. The binding requires a trusted processing attestation, not
a client boolean, and rechecks it before/after provider operations. It binds
the receipt/grant processing reference to the exact protected account,
existing provider owner, fixed store reference and approved local model.
Existing membership alone does not prove owner relation: use independently
verified protected mapping; no real namespace read here.

The core now imports only the shared dependency-free recent provider
primitives; the actual narrow Mem0 provider environment does not need the
Waypoint MCP package. In future isolated provider release namespace map
memory/capture/{ingestion,provider_binding}.py and already mapped
memory/recent/provider_recent.py together using the same package structure
(as waypoint_recent/capture and waypoint_recent/recent). Do NOT import
dated_preview.py or the rest of the Waypoint UI/server into the provider.
Trusted startup supplies a separately approved private durable SQLite ledger
connection (thread-safe connection with all access serialized by same
Gateway lock, exact schema and protected location), handles shutdown under
that lock; no new database path or startup binding in this patch.
New test_provider_binding.py is stdlib-only and exercises the fake provider,
not live Mem0 or Qdrant. Keep all optional files outside legacy assembly.

Minimum actual owner-facing functionality: plugin local draft stays local
while unconnected. A normal first-party authenticated owner page may accept
a user-deliberately supplied approved single text draft (or bounded local
text-file excerpt or approved HTTPS reference with no fetch). Show exact
content and local processing destination, issue one-use server-side
digest-bound proposal against fixed account/session/namespace and independent
memory.ingest_explicit scope. Only explicit owner Save/Confirm creates
short server-attested per-item proof and approval (proof <=30 s, grant
<=5 min). Then call the narrow dedicated write transport, distinct from
recent read/control sockets and general Mem0 credentials; no arbitrary
model-visible MCP tool or browser-supplied proof. This missing transport
and first-party consent/draft bridge require separate source review and
approval before Save is enabled. Until a supported app-only private handoff
is verified, user may copy/paste the draft into first-party trusted page
after activation, not send it to a general tool or hidden automatic fetch.
No current owner page/transport is implemented by this patch.

The provider processes exactly one infer=False add and verifies only newly
returned ID, current approved owner/text/digest; no broad read, search,
listing, update or delete. Result contains only status/count; if uncertain,
no auto-retry, cleanup, next ID search or claim success. Recent view refresh
is independent explicit read consent, not triggered automatically by write.
Actual source or provider activation, credentials, write grants or private
data remain untouched by this source candidate.
