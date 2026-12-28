# Notebook selected metadata → Waypoint Learning (source-only)

An independent read-only Notebook projection for the existing Waypoint Learning dashboard. This is **not** an import into local Learning folders/course/link CRUD, a NotebookLM Q&A/assessment system, or an activated provider/MCP tool. The official API's owner-selected notebook/source metadata is the only upstream input. The default is disconnected; nothing is fetched on module import, app mount, background polling or an MCP read. No actual provider credential, token, user file, notebook contents, source bodies or data grant used by this module.

## Exact boundaries

1. Existing first-party private Notebook gateway, once independently connected through normal Google OAuth `notebook.readonly`, can read the explicitly owner-selected notebook IDs. The owner must **separately approve sharing selected notebook titles/source counts with the exact Waypoint Learning app client**, not just provider access. Share is bound to verified owner, provider grant/selection revision and exact app client, with explicit expiry, revocable revision and mode `owner-selected-learning-read-v1`. No broad list, account sync, new Google scopes, generic Memory sharing, or auto-refresh is implied. The owner must explicitly read selected metadata; an existing first-party browser action and current verified sharing receipt are trusted server-side input, never form/HTTP owner strings or booleans. Actual share controls/grant storage and new MCP authorization are not created here.
2. `project_selected.mjs` is the pure default-off Node producer, adjacent to the existing official provider adapter. The returned callable's `authorizePublisher(ctx)` is injected by trusted composition, verifying the owner browser/session, request binding, independent choice to share, exact selected-read provenance, expiry and current provider/share records. It compares the exact adapter `readSelected` result to the verified selection (same complete IDs, order and approved link). Candidate list response, omitted/extra/reordered rows, changed selection, expired observation, unknown schema, overbroad scope or invalid sharing denies. It re-verifies authorization after reduction; **no provider calls from this producer**. The adapter's raw selected source metadata stays inside the provider service; only a minimized, bounded private materialized envelope crosses a future reviewed local integrity/authentication boundary. No browser cookies, Google token/client secret, source title/ID/URL, raw notebook payload, or account identity in that envelope. Internal opaque owner/client/grant/share references and selection digest are not UI content.
3. `learning_projection.py` implements the actual local cache and app-only projection reader. Production producer integration uses `publish_materialized(verifiedOwnerSelectedRead, privateEnvelope)` **only on a trusted authenticated local receiver** (e.g. reviewed private service-to-service bridge with explicit peer identity and envelope integrity, not a public request). It validates the exact current owner/client/grant/share/selection revision, digest, projected row key/link, count/nullable fields and expiry independently, and rechecks current share before storing. No source rows allowed. `publish_selected` is a same-process/direct-adapter fixture seam; do not forward the raw provider snapshot across process boundaries. The isolated source package does not mount the private bridge; this still needs review/authorization. Trusted current-share metadata may include the exact selected notebook IDs and owner-confirmed links, but no provider tokens or source rows. Both callbacks supply verified local metadata only, never provider transports.
4. The ephemeral immutable row cache holds at most 16 owner/client projections and at most 12 rows each; raw provider input never stored. Binding includes provider grant, selection revision & exact selection fingerprint, share ref/revision and client. Older delayed projections cannot replace newer ones. Cache expiry is original provider observation TTL (max 5 minutes), bounded by current provider grant and share expiry; reads do not extend lifetime. No database, credentials, network, jobs or background worker. Stale/disconnected/revoked/changed share denies and evicts applicable cache. After restart/expiry, owner explicitly refreshes their selected metadata. A real empty shared selection is `ready` with no courses; unavailable != empty.
5. Future dedicated tool **`notebook.learning.selected`** (zero/empty arguments) must have `_meta.ui.visibility:["app"]`, readOnlyHint=true, destructiveHint=false, idempotentHint=true, openWorldHint=false. Exact verified audience `https://waypoint.403.wtf/life-os/mcp`, independently approved app client, owner/session and app-only dispatch, request-bound short-lived context with **`waypoint.mcp.read` plus proposed `notebook.learning.read`**. That pair is the admitted projection of the verified grant, not client claims. Existing `learning.read`, widget/native Apple, generic MCP, progress write or browser cookie does not grant Notebook sharing. Do not advertise/register the new tool/scope until separately reviewed existing issuer+gateway layering verifies the actual grant. App visibility metadata alone is not authentication or proof of a human gesture; gateway must supply verified owner/app/client/scope/session/audience and exact request-bound tool context. Existing private transport and app-only host user gesture restrictions must remain intact; no new public route/scope/credential in this patch. UI should ask for the local projection **only after explicit owner interaction** (e.g. open Notebook section/action), not on mount, hidden tab or model-side autonomous read. The local read cannot trigger provider API even if UI misbehaves. `read_selected` rejects nonempty arguments, wrong scope/client/context, expired/revoked share, and rechecks both current app request and local share before response. No share/owner or private grant refs in public result.

## Exact future app wire (independent from local Learning contract)

```json
{"schemaVersion":1,"kind":"waypoint.notebook.learning","status":"ready","observedAt":"2027-01-01T00:30:00.000Z","expiresInMs":280000,"courses":[{"id":"<opaque hex64 row key>","kind":"notebook","provider":"gemini-notebook","title":"Fictional Notebook course","createdAt":null,"sourceCount":1,"sourceCountTruncated":true,"openUrl":null,"thumbnailKind":"notebook-placeholder"}]}
```

Disconnected/unavailable contain exactly `schemaVersion`, `kind`, `status`. On ready, `courses` bounded to 12 and row keys stable within owner/provider grant, **not** Google notebook IDs or access tokens. Nullable `title`, `createdAt`, `openUrl` stay unknown; UI can display its generic “Untitled notebook” label locally, not invent a title. `sourceCount` is page count 0..50, `sourceCountTruncated` means at least N, not exact total. `thumbnailKind` is a **local glyph/placeholder marker**, no thumbnail image API or URL; `kind/provider` are local display labels, not Google course/assessment functionality. `openUrl` exists only when expressly confirmed by owner and matches exact same notebook UUID on `notebook.google.com` or `notebooklm.google.com`, HTTPS no credentials/port/query/fragment. Render text safely; no prefetch/link preview, no image generation/cropping/fake progress. Optional user-initiated external open through normal supported host `ui/open-link` only. Existing local course/folder/item CRUD and Notebook metadata stay distinct; no duplicate/materialized write into Learning persistent store.

## Verification (fictional data/transport only)

From private repo root (unprivileged, Python 3.10+, Node with Response/Fetch APIs):

```sh
fixture_dir=$(mktemp -d)
node notebook/projection/fixture_selected.mjs > "$fixture_dir/selected.json"
node notebook/projection/fixture_selected.mjs --materialized > "$fixture_dir/materialized.json"
WAYPOINT_NOTEBOOK_FIXTURE="$fixture_dir/selected.json" \
  WAYPOINT_NOTEBOOK_MATERIALIZED_FIXTURE="$fixture_dir/materialized.json" \
  PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v notebook.projection.test_learning_projection
```

Fixture invokes the **existing actual Notebook adapter** with a fictional injected transport and verifies only selected notebook and source page GETs (plus a fake token response), no external connections. It also verifies default-off/revoked/changed producer authorization, selected-order rejection, private reduction with no source data, then crosses the actual minimized JSON wire to Python receipt validation. Tests cover app-only independent scope, owner partition, exact selection, expiry/observation, revoked/share revision, no implicit cache materialization, stale/newer snapshot, unsafe links/title, no invented rows, actual empty state, and adversarial private envelope identity/row fields. No live provider/consent, identities, credentials or route. Optional source-only inventory should include all five files under `notebook/projection/`; do not alter live legacy assembly or mount until separate authorization/review.


## Private app result wiring (source only, OFF)

Future registered app-only notebook.learning.selected dispatcher must call
read_app_result({}), not return read_selected raw wire publicly.
read_app_result delegates to existing scoped current-share/materialized
reader, emits content=[], structuredContent={status,count}, and exact
_meta.notebookLearningV1 containing the validated selected metadata wire.
No title/date/link/provider rows in model-visible content/structuredContent.
The pending app host uses this private envelope only after trusted explicit
"Show selected notebooks" click within Learning, independent from local
folder/course CRUD. No mount/poll/provider access, cache refresh, scope
registration, real grant or automatic authorization. Production gate stays
false; absent/expired/revoked result renders disconnected/unavailable.
Actual deployment still requires explicit owner-selected share and supported
app-only host metadata delivery; optional app integration remains parked.
