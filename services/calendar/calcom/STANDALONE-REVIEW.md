# Cal.com standalone service — source-only review handoff

This package adds **neither** provider access nor a new tool to the shipping legacy runtime. It is an optional service candidate built from the existing selected Cal.com adapter; the package layout marks every new file source-only. The existing app/auth units, databases, Apple native sessions, reminders, and release ledger must remain untouched. Deployment is separate from the app-only v0.2.8 switch and is blocked while that release's ledger requires reconciliation.

## Actual prerequisites and supported data

- Official OAuth: https://cal.com/docs/api-reference/v2/oauth . Confidential client registered for the actual app; exact `https://waypoint.403.wtf/calcom/oauth/callback`, four personal **read** scopes only: `APPS_READ BOOKING_READ SCHEDULE_READ PROFILE_READ`. Cal.com app submission is currently pending admin approval; no owner grant has been obtained. Do not reuse the existing ChatGPT Cal.com grant, which is broader and not transferable. The provider-issued confidential client ID and secret are already saved under exact private repository Actions secret names `WAYPOINT_CALCOM_CLIENT_ID` and `WAYPOINT_CALCOM_CLIENT_SECRET`; never read or print their values here. Cal.com documents separate confidential (`client_secret`) and public (`code_verifier`/PKCE) exchange bodies. Public successor source `apps/api/v2/src/modules/auth/oauth2/inputs/{exchange.input.ts,token.input.pipe.ts}` explicitly rejects non-whitelisted fields, so sending mixed secret+PKCE parameters is not supported by the documented interface. The confidential mode uses state, exact callback, and the client secret in token exchange/refresh only; the disjoint public/PKCE mode remains separately fixture-tested, never automatically substituted. No access token or authorization code in source/GitHub/ChatGPT logs.
- Scope labels: View connected apps, View bookings, View availability, View personal info/primary email. Do not select write, team, organization, webhook, hosted Cal Events, or unrelated event scopes.
- Exactly five documented GET routes already fenced by `composition.py`: `/v2/me`, `/v2/calendars`, `/v2/calendars/busy-times`, `/v2/bookings` (2026-05-01), `/v2/schedules/default` (2024-06-11). The only POST is OAuth token exchange/rotation at `/v2/auth/oauth2/token`. No provider writes, booking creation/cancellation, profile or calendar connection changes, recordings, transcripts, or arbitrary URL calls.
- This is a Cal.com booking/availability board, **not** a full Apple Calendar mirror. Cal.com busy intervals are anonymous, selected connected calendar times; appointments are bounded account-owned bookings with neutral title by default and partial overlap coverage; schedule windows are availability, not events. No Apple event titles, recurrence records, or personal event bodies. Current public source of Cal.com successor shows Google-only unified event CRUD/list; hosted API availability/scope are not established. No new Google or hosted RSVP event scopes are needed for this first slice. Apple full event access is a distinct EventKit/CalDAV owner-approved integration.
- Initial profile-only `/v2/me` read requires a separate owner approval after callback. It returns the exact provider account ID and optional minimal username to the local root control peer for private owner confirmation; no calendar inventory is fetched yet. Only after the owner confirms that exact account ID and explicitly approves the compound scope may the inventory action recheck the same profile and read connected calendars transiently. Calendar names/account display remain private to the owner control peer, not the model/app. Persist only encrypted exact selected `(credentialId, externalId)` pairs. Inventory bounded 24, selected 1–8, only calendars already selected at Cal.com; comma-ambiguous identifiers rejected. Owner must confirm the exact account shown and exact inventory revision/ordinals, including explicit consent to the four compound bounded read types. Never claim Cal.com only returns the fields rendered.

## Review before any live installation

1. Have root confirm owner-approved OAuth confidential client and exact client identity/scopes/callback. A pending provider app is not an approved grant. The callback was absent at preflight. Record only public registration metadata and approval, do not capture secret material. No silent broadening or account login service.
2. Review the six deployment proposals. Create an independent static `waypoint-calcom` service identity, root-owned immutable source release and venv, and mode-0700 state directory only after explicit owner-reviewed maintenance/installation plan. Reproduce exact Linux dependency lock and pin wheel hashes; existing CI runtime fixture lock contains package versions, not current live production dependency proof. Do not copy credentials from other services or store them as tracked files. Generate the dedicated AES-GCM key locally under service-specific encrypted systemd credential storage; capture recovery-key custody/rotation/revocation requirements without exposing bytes. Keep credential directory under systemd; `client-config` contains only the exact owner reference, `clientKind=confidential` and boolean `enableBoard=false`. Under a separately reviewed protected owner-approved deployment job, map `WAYPOINT_CALCOM_CLIENT_ID` and `WAYPOINT_CALCOM_CLIENT_SECRET` to the two exact server-side encrypted systemd credentials `/etc/credstore.encrypted/waypoint-calcom-client-id.cred` and `/etc/credstore.encrypted/waypoint-calcom-client-secret.cred`. No plaintext staging artifact, secret echo, untrusted runner, environment dump, GitHub output or transfer in this candidate; a dedicated approved credential-provisioning path must be independently reviewed. The service reads only protected runtime credential files. Secrets never enter the authorization URL, provider read headers or vault. Existing grant binds exact client ID/type/callback/scopes, so changed client identity fails closed; rotating the secret for the same client uses the documented refresh flow. Vault is single encrypted authenticated state file, mode0600, atomic replacement/fsync. Do not grant the app vault access.
3. Confirm exact current Nginx and systemd loaded/static definitions and related owners, validate immutable config and unit syntax in isolated fixture, prepare backup for **only** the canonical Waypoint HTTPS server’s two exact callback/result locations and new independent units. Review current `NeedDaemonReload`/unrelated manager changes prior to requested daemon reload and Nginx reload; no blind reload. No app/auth restarts for enrollment. Exact new Unix sockets `/run/waypoint-calcom/callback.sock` (www-data only) and `control.sock` (root only); no public TCP listener. No general `/calcom/*` proxy. Callback and neutral result access logs off; error logs suppressed; request body and incoming browser header forwarding disabled; only explicit Host and Connection reach the callback service; cache no-store/no-referrer. The private service emits a byte-identical empty 303 for every callback outcome. At public Nginx, both upstream 303 and explicit errors are intercepted into the same fixed `303 Location: https://waypoint.403.wtf/calcom/oauth/result` with the same generic Nginx redirect body (no account state, provider body/error or query reflected). The static result location does not contact the service; it displays only a generic return-to-Waypoint instruction. The explicit error interception normalizes the response even when the upstream is unavailable. A direct result URL with a query redirects again to the same generic query-free result. This is response normalization, not a timing/privacy guarantee for upstream connections or requests rejected before location selection. Verify any outer proxy and default/oversized-request handling never log callback code/state; this requires an actual ingress review before consent. Peer credentials independently checked; service only nonroot. Stage first, verify actual owner and approved scope, then activate just the two enrollment socket units after root-reviewed approval. Verify anonymous malformed callback redirects to the exact neutral landing with no token call; no success/error inference from public response. Verify exact new process, exact source and socket owners, absence of public port, and generic response. **This document is not activation approval.**
4. The local root control protocol is one bounded newline JSON request per connection, never an externally exposed RPC or model tool. `status` returns only status/selected count/board flag. Owner-approved `begin` takes exact `ownerApprovalRef` and IANA `timeZone`, generates random one-use state and ten-minute pending expiration (PKCE verifier/challenge only for a genuinely registered public client), returns the normal provider authorization page. Root passes that URL only to the owner; owner authenticates/consents directly at Cal.com. Redirect callback consumes before exchange; wrong/expired/replayed state or denied consent makes no token call, scope mismatch, changed client identity or provider error returns no grant and requires fresh consent. The browser always receives the same neutral 303 and no provider error or secret; private root `status` is the sole approval result. An expired pending callback stays blocked: `begin` cannot overwrite it. After the owner explicitly approves discarding that pending local state, use one-use `revoke-local` and a separately approved new `begin`; never retry/replay the old code or regenerate state silently. No auth bypass or auto-retry.
5. After private callback status `authorized-needs-selection`, owner separately approves a profile-only check; exact root `account` action takes one-use `ownerApprovalRef`, calls only `/v2/me`, returns status `confirm-account`, exact `accountId` and minimal `accountDisplay` to the owner-control peer. Owner verifies that account is theirs (if display missing/ambiguous, stop until normal provider identity is independently confirmed; do not assume from email or app creator). A separate owner approval then binds that exact `confirmedAccountId` and compound profile/calendar inventory. `inventory` takes `ownerApprovalRef` and `confirmedAccountId`, verifies against previously confirmed account and re-reads `/v2/me` before `/v2/calendars`; wrong ID or changed provider identity denies without calendar reads. `select` accepts exact approval ref, `confirmedAccountId`, inventory revision, unique ordinals and `compoundReadApproved: true`; encrypted inventory binds exact account + revision, no provider call. `ready` means local selected grant only, **does not** mean plugin installed/linked. Owner control `revoke-local` clears local tokens, selection and used nonce state; provider-side grant is revoked normally from Cal.com account UI (no guessed endpoint). Refresh is serialized, durably invalidated before one exchange; uncertainty or changed scopes require reconsent, no silent retry. A changed selected state/account invalidates grant instead of substituting other calendars.
6. App-facing `board.sock` and board-auth credential drop-in are distinct, unactivated proposals. Owner's explicit separate app-only read scope registration and gateway must construct exact signed short-lived request claims (audience, owner, grant revision, singleton app scope, appOnly, action, expiry and nonce) from verified context; never user/tool args. Root supplies a separate HMAC key to service and audited gateway through protected credentials, not the plugin browser. No broad native/UI scope, no grant inference from Apple or Cal.com ChatGPT connection. Do not enable board until dedicated integration/revocation tests pass and peer identity (including DynamicUser lifecycle) is verified, with separate reviewed unit changes. Board response uses existing `BoundCalendarBoard`: summary only to tool/model, private board to app metadata, all provider-supplied IDs and personal profile/contact data excluded. Signed peer/action/owner/revision/scope/time validated, nonce persists and cannot replay; bound checks repeated during reads. `enableBoard=false` remains default.
7. Acceptance: local review tests, exact anonymous callback/result redirect and board/socket denial, real owner-approved grant status, count-only selected readiness, then actual authorized plugin app tool result and iPhone dashboard showing provenance and partial coverage. No titles or raw calendar rows in rollout receipt. Record release ID, source hashes, identities, status/counts, owner approval references and exact rollback path. Rollback only dedicated Cal.com units and two exact callback/result stanzas; never restore/overwrite unrelated DB state. Stop/control revoke requires owner-directed scope; no automatic token/data retry.

## First-party owner control and Today read — readiness HOLD

Source audited against private main
`private-source-review-required` (2026-12-28 UTC).
**Default OFF. No executable adapter, route, socket, new scope, client/grant,
credential provisioning, live provider access, account record or deployment
is added by this design.** No actual current provider/client approval or
private account association was re-verified. The prior standalone review
recorded the provider application awaiting approval and no owner grant;
do not reinterpret that as current eligibility.

### Exact missing authority

| Existing reviewed source | Boundary |
| --- | --- |
| `service.py:control / allowed_peer` and `standalone.py:CalService._approval` | The bounded enrollment/account/inventory/select/revoke protocol admits only the existing local root peer. `ownerApprovalRef` checks format and one use; it is an externally confirmed operator receipt, **not** a signed browser/session consent proof. Retain this operator path; do not expose or forward the root control socket to HTTP, the app, model, provider, or a generic command executor. |
| `sync/auth/native-apple-activation.mjs:createLocalOwnerApproval` | Existing in-process authority is sealed to the exact native Apple owner-link request and `approve-link` action. It cannot approve a Cal.com enrollment, account selection or read; do not reuse the Apple marker, subject, key, session or grant. Existing Waypoint client enrollment is also registration-specific. |
| `sync/auth/issuer.mjs`, `memory/activation/browser_gateway.mjs` | An exact current Waypoint owner/session and same-origin action-validation pattern is available for later review, not a current first-party Cal.com approval issuer, route or trusted cross-service transport. A GitHub sign-in, ChatGPT connection, existing Waypoint token, or raw owner identifier alone is not a provider decision. |
| `standalone.py:CalService.read_board` and `composition.py:BoundCalendarBoard` | Exact app-only signed board claims and the selected-grant gate exist in parked source. The service currently returns the seven-day board summary/private result; it does not construct the Today supplement's trusted internal observation. No verified active sender, dedicated service lifecycle, app-only scope registration, key provisioning or private result dispatch exists. |
| `today_calcom.py`, `ui/today-board.ts` | The projection and bounded display decoder are parked, not imported into the shipping Calendar/Today component. `plugin/web/apps-sdk-ui/src/host.ts` asks for the existing named Calendar view; `TodayAgenda.tsx` renders that Calendar. The standalone browser host is intentionally disconnected. Never reinterpret either as a Cal.com booking/availability feed. |

The following is a dependency contract for a **future separately reviewed
composition**, not a proof schema to mint from a request or a host-supplied
boolean. Enable no control or read mounting until actual issuer lineage,
dedicated peer/service identity, provider approval, protected transport, and
owner approval are independently established. Missing, failed, revoked or
ambiguous authority returns disconnected/unavailable before provider account
reads or provider transport. Use the existing unchanged route and unrelated app services.

### Owner decisions and private read

1. **First, preserve current operator control.** A future authenticated
   owner page may display only neutral connection state, prepare an exact
   scoped intent, and show the necessary decision; no GET, page mount or
   refresh triggers enrollment, inventory, provider read or background
   polling. No open browser endpoint to root. The reviewed owner/session
   verifier must use the actual existing server-side session, independently
   verify current exact owner association and expiration, and deny enrollment
   windows, bearers, client-supplied owner IDs, ambiguous origins/headers and
   lost sessions. A separate trusted, reviewed mediator (not a generic
   privileged helper) must receive a server-issued, exact one-use approval
   for the explicit action before the root-only operator receipt is ever
   produced. No such mediator/issuer is implemented in this source.
2. **Provider registration/consent remains its own decision.** Confirm the
   prior proposed confidential Cal.com client has actually been approved
   for the exact callback `https://waypoint.403.wtf/calcom/oauth/callback`
   and four personal read scopes `APPS_READ BOOKING_READ SCHEDULE_READ
   PROFILE_READ`; reject write, team/organization or unrelated grants.
   Verify the reviewed dedicated callback and neutral query-free result,
   protected provider token vault, independent service/key and actual
   lifecycle first, only after an approved deployment plan. If any is
   unavailable, remain disconnected; the broader existing ChatGPT Cal.com
   authorization is not transferable. On the owner's Mac, the future normal
   Cal.com connect flow presents the provider consent page, and Max
   explicitly consents there as the correct owner. Pending/denied/uncertain
   callback stays unavailable; never retry a consumed authorization code,
   auto-enroll a client or copy browser sessions.
3. **Separate bounded account and selection confirmation.** Preserve
   existing root-mediated profile-only `account` first, followed by owner
   confirmation of that exact provider account and approval of bounded
   compound profile/inventory/booking/schedule reads; only then show the
   separately approved inventory through a reviewed owner-only view. Select
   1–8 exact, already-provider-selected calendar pairs against the current
   inventory revision; no arbitrary IDs, substitute account/namespace, names
   or contacts to the model, or implicit Apple access. Titles default
   neutral. A local revoke is a distinct owner-confirmed operation and
   provider grant removal uses the genuine Cal.com UI.
4. **Future exact first-party approval boundary.** The approved provider
   grant and selection are necessary but not an app read lease. Use distinct
   short, single-use server-side intent/decision records from the current
   verified owner/session, binding the exact action, provider-client/owner
   association, grant/selection/inventory revision, explicit scope, expiry
   and consumed nonce to the one confirmed decision. Resolve provider and
   selected account server-side, never from tool/browser claims. Recheck
   exact context and service revision at the action/response boundary;
   expiry, revocation, change, lost session or disconnect invalidates.
   Status is separate from approval and read; no implicit approval or
   reusable browser bearer. Actual implementation needs a reviewed issuer,
   storage/replay/expiration semantics and dedicated transport trust, not
   merely adding `ownerApprovalRef` to submitted form data.

### Minimal projection seam after those gates

Retain existing `read-calendar-board` action and its current summary/board
wire verbatim. A separately reviewed explicit **Today busy/bookings read**
may later use an independently issued exact app-only claim, distinct action,
owner/current grant revision and short expiry over the existing reviewed
dedicated peer boundary. Neither a generic `life_os.read` Calendar action nor
an existing Apple-selected grant may be substituted. Do not add endpoints
or broaden the fixed provider call allowlist.

Within the already-authorized service read, consume the signed nonce and
verify exact owner, app-only scope, live selected provider grant, consent
lease, current trusted lifecycle/revision and request binding. Capture the
trusted wall/monotonic read bounds; reuse **one** exact
`BoundCalendarBoard.read` and the same selected grant/context, rechecking
them and the actual request lifetime before and after that call. Construct
`AuthorizedBoard` internally from that exact result and read bounds, not from
client/tool-supplied, persisted, replayed or generic board JSON. Pass it once
to existing `project_calcom_today` with the actual current grant, same
verified context and selected civil time zone; reject expiry, midnight,
clock rollback or owner/revision change; preserve partial/unavailable lane
labels and never mint verified calendar-event rows. Recheck the current authority
again before returning only the existing separate Today busy/bookings
projection through the future **private app-only** response; no provider
record becomes model text, stored cache, screenshot evidence or a generic
Calendar event.

Use the parked `decodeCalcomToday` /`calcomTodaySections` only when the owner
explicitly opens the separately labeled Cal.com read surface and the private
result arrives under that same verified request. Preserve its finite TTL
from the original read start; the browser's wall/monotonic bound can shorten
but not renew it. Clear on expiration, focus/resume, visibility, civil-date
change, owner/session/scope loss, disconnect, error or teardown. Reject
stale/in-flight results rather than treating absent rows as free time.
Render "Busy blocks", "Cal.com bookings" and "Calendar events not provided by
Cal.com" distinctly from the existing actual Apple Calendar/EventKit/CalDAV
event list. No provider endpoint, booking write, occurrence/UID, title,
availability completeness, or other calendar event is inferred.

**Acceptance gate:** first independently verify exact protected current
issuer, consent/selected-owner and transport capabilities; no real records
or credential material are needed for source review. Then, only with
separate approved live activation and genuine consent, use actual user
browser/iPhone acceptance to show disconnected, authorized count-only
readiness and private selected busy/bookings, including expiration and
disconnect behavior. Do not render private row content in evidence, test
by changing data, or call actual provider on an unavailable gate. No
integration or deployment is approved until these prerequisites exist.

## Tests

The callback policy fixture always verifies that 303 is intercepted and incoming headers/body are disabled, with exact Host/Connection. When an independent local Nginx binary is available to a nonroot test process, the additional fixture starts only a fresh loopback listener and temporary Unix socket, compares normal/upstream-unavailable/result-query 303 bodies/status/Location/cache/referrer policy byte-for-byte where relevant, verifies that only Host/Connection reached the stub and checks fictional query markers are not reflected or access/error logged. It stops only its own processes; no provider access or production ingress changes. This is not a substitute for actual ingress/default/oversized-request logging review.

`python -B -m unittest test_standalone` runs fictional fixture only. `test_calcom` and `test_composition` verify actual existing adapter/exact-app-only tool binding; independent CI calendar workflow runs all without live provider or auth startup. Unit and Nginx files are proposals, not deployment scripts; no actual production service, app-gateway binding or credential enrollment verified by these fixtures. `service.py` only runs via direct invocation in a future approved systemd unit; CI must not invoke service startup.
