# Parked selected-list v2 current-record socket transport

This source-only slice contains three exact reviewed transport files, separately
parked from the deployed v1/legacy reader and its existing socket units. The
reviewed v2 provider implementation belongs to the separate private
reminders-mcp repository; **it is not copied here**. The current release and
selected-list authorization do not imply this v2 mode is installed or active.
No provider account, live socket, configuration, secret, record or grant has
been queried or changed by this migration.

- The existing mapped `reminders/runtime/reminders_socket*.py` and
  `reminders/bridge/selected_socket_bridge.py` stay byte-exact in the private
  predecessor, and all original legacy assembly paths and service units are
  unchanged.
- The parked transport preserves successful v1 request/catalog/response
  semantics; diagnostics return only generic unavailability or a closed,
  non-sensitive stage code to the already matched selected peer. Unauthorized
  peer/scope is rejected before provider startup. v2 is a separate current
  schema and explicit local service-mode argument, disabled by default.
  No automatic v1 fallback, generated recurrence or coverage/occurrence
  assurance. Its separate current-record transport can only be selected in a
  future reviewed owner-bound composition.
- Provider task-read failure was separately diagnosed in an isolated task;
  the exact reviewed diagnostic and v2-compatible source changes are
  included here for future source review, not deployed state. No provider
  rows/logs, credentials, personal identifiers, local scratch paths, or
  production state are in this receipt.
- The original worker's live ordinal smoke command is intentionally **not
  included**. Any future smoke requires independent exact owner-selected
  alias, current manifest, scoped authorization and separate approval; no CI
  may invoke it. Source-only files must not enter the historical runtime
  assembly or be added to existing service units.

Fixture tests exercise real MCP SDK types over a temporary local Unix socket
with an in-memory fictional provider and selected aliases. Linux uses actual
kernel peer credentials; on other fixture systems peer UID is injected by
the test harness, not the source. They do not open the fixed production socket,
read the selected manifest, run provider stdio, or import the separate
reminders-mcp provider. The prior worker separately verified the exact
provider/socket combination against pinned SDK types in an isolated fictional
Linux environment. Passing either fixture is not a live provider test.

Only a reviewed future composition with independently proven selected-list
authorization, current v2 provider compatibility and exact release/rollback
plan may enable the explicit additional current-record mode. The current
`CurrentSelectedListReader` and Today contracts remain source-only, not
installed tools or new routes.

## Parked selected-list current-view display contract

The V1 application decoder accepts only `schemaVersion:1, view:"tasks"`;
it must not silently receive recurring records or invent schedule coverage.
The separate V3 account decoder is NOT a substitute for a selected-list grant.
`selected_current_view.ts` is the missing pure V2 read-side contract for
`CurrentSelectedListReader/project_current_view`: an explicitly reviewed
future host may supply the **independently authorized selected aliases**, home
zone and actual request/receipt clocks. It decodes only exact
`schemaVersion:2, view:"reminders-current"`, requires unavailable aggregate,
preserves unknown occurrence/account coverage, recorded due date and
record-only completion/linked recurrence descriptor. Flat records must be
open, bounded, unique, correctly grouped and from the exact selected scope.
A supplied nested graph must match that entire selected set, same-list
acyclic parents and bounded exact sorted open-record summary. No graph is
invented when the provider's graph was omitted. Freshness is capped by the
original 60-second server budget minus round trip, the observation's wall
deadline, and same home civil day. Decoded ready leases and every nested
record/repeat/list/graph/array are detached and frozen; only the exact decoded
object has private last-successful monotonic and wall clock watermarks.
The future app must use trusted current clocks and discard record payload
if `selectedCurrentViewFresh` rejects it before rendering or on
visibility/focus/pageshow/resume. Any rollback below the last successful
check, expiry or day rollover permanently invalidates that lease; a copied
object or re-decoding a captured response never serves as a renewal. A
sleep-paused monotonic timer is not permission to retain stale records. No stale
re-interpretation, future occurrence, completion inference, streak, habit
history, account-wide list discovery, write control or retry is implemented.

The existing source-only Calendar/Today projector already handles verified
CurrentItems and excludes the separately designated Habits alias. Do not
duplicate or bypass that server-side projection in the UI. This decoder is
**not imported by the live app**, not a new tool or public route, and not a
strict hosted UI build input. Its inclusion in the optional V2 source slice
does not mount anything. Before connecting it, independently prove the
provider-only V2 correction and exact private selected-list authorization,
review the actual app-only read envelope and supplied trusted scope, then
verify the live selected-list recurrence view with consent. No current-only
write grant or account scope is added.

## Activation readiness and concrete remaining owner boundary (2026-12-28)

HOLD, source review only. At the reviewed private source revision
`10241e99c6fb080ccfd5af626c4b35bd3bac92b9`, there is no existing independently
verified V2 owner/request lease to compose with. The following are distinct:

- The mapped `sync/runtime/serve_systemd.py` and `server.py` only assemble the
  legacy selected-list reader for the `tasks` view. The protected gateway's
  ordinary `waypoint.mcp.read` is not an independent current-record approval.
- The root-managed `configured_scope()` file contains only schemaVersion 1
  and selected aliases. It is a transport selection projection, not evidence
  of current owner session, consent revision, expiry or client authorization.
  In the parked bridge, `enrolled_scope()` and its private ephemeral
  account/selection equality check fence provider selection changes; they
  do not establish a Waypoint owner/request lease. The separate parked V3
  gateway is for account-wide discovery/read and must not be substituted.
- The existing selected-list service template uses its original V1 stdio
  entrypoint. The parked V2 transport explicitly requires a separately
  reviewed current-mode service, matching V2 socket framing, the separate
  provider's `owner_current_mcp` entrypoint and exact three-tool read-only
  catalog. The old independent provider-only correction is an unpinned
  HOLD, not a verified installed release. Its review receipt
  SHA-256 is `5a4019f920133446769c72aef6f9183ac77f006df7617eb2ae76d1a7ead85f91`;
  exact static source stage manifest SHA-256
  `f03b9fa3a0d0bd655c1f671ceaf68cbcff3bd44c2dcf0481f042dee3c6b83953`.
- Dependency qualification remains separate: the earlier consolidated
  handoff records an exact production lock requiring sse-starlette 4.0.1,
  versus 4.0.2 in a previously observed staged venv/wheel cache. The
  private monorepo's runtime fixture lock still pins 4.0.1. The old separate
  compatibility run used a documented fixture-observed lock, not an actual
  production-lock installation. Reconcile the exact production lock and
  candidate environment; this source review did not inspect the live venv,
  change pins or establish a current mismatch.

The smallest future selected-only composition must satisfy these gates in
order. These are required inputs from verified existing authorities after
separate review, not new issuers, grants, APIs or configuration:

1. **Provider/maintenance owner:** independently verify the actual selected
   V2 provider, service template, dependency lock and rollback provenance
   against the current protected runtime. Where correction is still needed,
   review a fresh exact provider-only maintenance plan and obtain the
   required approval before applying it. The prior unpinned operator,
   legacy owner enrollment and source CI are not permission or live proof.
   Do not change the selected set during maintenance.
2. **Owner authorization and host:** separately establish the existing
   authenticated Waypoint owner/session, the exact owner-selected provider
   account/alias set and home zone, explicit approval for *current records
   of that set only*, current consent revision/expiry, and a single fresh
   app-only request bound to the approved client/session and exact operation
   by a trusted server gate. Check current authority before opening the
   fixed selected socket and again before returning data; revoke or discard
   on any mismatch/change/expiry. The metadata must be supplied by the
   trusted owner/gateway/provider authority, never by the browser body,
   arbitrary list IDs, a caller-provided boolean, generic scope, widget
   token, or account-wide V3 consent. No extra grant or scope is implied.
3. **Read adapter:** only after those gates, the narrow future composition
   can use the existing parked `connect_current_selected`,
   `CurrentSelectedListReader` and `project_current_view`. Keep V1 and V2
   code/assembly identities separate (both transport trees contain modules
   named reminders_socket and reminders_socket_wire). No global import
   path switching or silent V1 fallback. Read the complete exact approved
   selected set under a bounded existing provider session, preserve the
   provider's current-mode selection revalidation and close it on failure.
   No writes, account-wide list discovery, occurrence expansion, aggregate,
   retries or raw error/record logging.
4. **Private display:** require actual app-only private delivery independent
   of tool visibility or metadata labels. Use only the reviewed V2
   `selected_current_view.ts` decoder with independent selected set,
   home zone and trusted original request clocks; apply the earlier of
   authority expiry and the existing nonrenewable 60-second record lease.
   Discard on revoke, account/session/client change, focus/resume clock
   rollback, expiry or day rollover. Never map its current records into
   V1 habit/history or V3 account views. Keep the existing Calendar
   projection independent; a Habits alias must be separately designated.
   Before marking connected, verify the real authenticated owner UI's
   selected-list read and recorded recurrence labels on one separately
   consented minimal case, reporting only non-sensitive status and proof.

Until gates 1–2 have verified evidence, implementing a callable adapter would
invent an authority supplier rather than consume an existing owner lease.
No new composition, app import, endpoint, service mount, provider request,
grant, scope or production action is included here.
