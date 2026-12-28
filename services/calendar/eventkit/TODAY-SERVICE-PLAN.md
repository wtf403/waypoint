# Calendar for real Today agenda — source-only enrollment and transport readiness

## Verified current boundary

Previously verified read-only metadata at the original review time on reviewed target (not queried again in this source-only follow-up): existing waypoint-caldav service
active, sole private listener 127.0.0.1:31127; Habits timer active, worker
inactive between runs. Exact known owner collection capability metadata (no
calendar objects, VTODO rows, collection titles or account records opened)
shows **one VTODO-only collection and zero VEVENT collections**. This is
Radicale serving habits, not a feed of Apple Calendar appointments. Do not
convert its collection, create a new one silently, expose its listener, or
infer that a CalDAV account configured on the iPhone mirrors iCloud.

ChatGPT iCloud Calendar tool metadata has an exact selected-calendar event
search and explicit incomplete/has_more semantics. Its named app permission
metadata is found, follows the current default, and this inspection returned
no separate portable Calendar grant or connection scope. No calendars or
events were enumerated. A host connector capability/permission is not a
server credential, and the app cannot call a different plugin's connector
behind the owner's back. Cal.com Primary metadata shows a broader read/write
booking grant; no actual profile, bookings or calendar rows were accessed.
Cal.com availability/bookings are not a mirror of Apple event titles.

The independently reviewed private services private-source-review-required source inventory still has the
existing default-off selected iCloud Calendar adapter, local VEVENT CalDAV
reader, EventKit snapshot validator and Cal.com preview as separate sources.
The plugin's existing app identity and current release remain untouched.
No new calendar route, collection, scope, service, live provider call, account
authorization or credentials were created in this task.

## Recommended first real event source: native Apple Calendar

**Use Waypoint's existing native app and Apple's EventKit.** It is the easiest
privacy-preserving path to real events on the selected calendar(s) the phone
actually knows, with no Apple Account password or iCloud browser/cookie
session on reviewed target. This is separate from Sign in with Apple, which identifies the
user but grants no Calendar access. A first-time owner action in the native
app is required:

1. After ordinary native Waypoint sign-in is working, show a clearly labeled
   Calendar connect action in settings or Today. Request Apple's normal
   EventKit full event access on iOS 17+; explain that Apple grants the app
   full event access, not OS-enforced selected-calendar read-only permission.
   Write-only permission cannot fetch events. Register the appropriate usage
   description in the independently reviewed native target; never edit
   entitlements or prompt from this source.
2. Show available calendar choices **locally on the device only** after that
   genuine permission; Max selects the exact calendar(s), or refuses. Do not
   select all calendars, request Reminders access, or send the full list to
   reviewed target. Bind selected aliases, approved home IANA zone and exact current
   owner/device/selection revision to a protected grant. Ask separately for
   sending the minimal current-day event titles, all-day flags and
   start/end/opaque IDs to his private Waypoint server for Today. No notes,
   participants, locations, attachments, external links, native source IDs or
   other calendars; explicit selection may be revoked or changed. No broad
   Apple permissions are inherited by the server.
3. The earlier isolated exact native EventKit provider/alias contract passed
   Swift fixture and iOS SDK typecheck, but was a seven-day Calendar query.
   The separate companion **Today-only native source patch** now adds
   `todaySnapshot(selected:challenge:)` with explicit authenticated
   transport-supplied day, zone and <=120-second expiry (not authorization
   on their own), narrowing the existing selected predicate to one civil day
   in the approved zone with exact strict wall-midnight, skipped/ambiguous
   boundary denial, DST 23/25h and <=100 returned occurrences. The existing
   seven-day snapshot/default wire remains unchanged. Source Swift fixtures
   typecheck against the real iOS SDK; no EventKit store is constructed or
   accessed by tests. Preserve exclusive all-day end and opaque
   per-selection event aliases; refuse permission denial, missing calendar
   selection, timezone mismatch or over-limit instead of taking an arbitrary
   subset. The unchanged server snapshot validator already checks format,
   identity, freshness and upper bound; the new inbox additionally rejects
   any row that doesn't intersect today's selected local date. It is not a
   duplicate of the Today UI projection.
4. With an independently approved exact native upload and separate app-only
   read grant in place, one explicit native sync obtains a one-use challenge,
   reads only its approved current-day calendar selection, exports the
   bounded response through the existing first-party HTTPS owner-auth gateway.
   No background or implicit provider call has been implemented; native
   permission prompt/selection UI, dedicated upload authorization and
   actual transport remain unmounted. The Calendar
   service inbox is volatile, same civil day, at most five-minute readability;
   phone may be asleep/offline or device sync incomplete. Display "from this
   device" and stale/disconnected/unknown as appropriate. Empty device
   snapshot does not establish empty Apple iCloud account. Do not claim
   continuous server-side sync or cloud completeness. Owner can reopen/refresh
   native Waypoint; background sync would need separate design/authorization.

### Independent service path (proposal only)

Separate private Calendar source/service owner under `calendar/eventkit`,
never modify the existing VTODO CalDAV service or Reminders provider.
Review-only Calendar workflow in the private repository is the build/fixture
boundary. A future separate exact Calendar deployment needs independently
reviewed receiver/artifact/rollback/health proof. Prefer a dedicated
`waypoint-calendar.service` non-root identity and protected local Unix IPC
or equivalent existing private transport. No extra public domain, port,
service account, listener or unit created in this patch. Use the canonical
existing waypoint.403.wtf HTTPS auth gateway only after scoped route review.

Proposed native upload audience `waypoint-calendar-private-v1` and exact
`waypoint.calendar.snapshot.write` scope; separate app-only
`waypoint.calendar.snapshot.read` scope; none is registered now. Existing
native `widget.stats.read`, Waypoint MCP read or Cal.com/iCloud host consent
is insufficient. Real gateway must independently verify issuer, audience,
active owner/device/session, expiry and request binding. Exact selected
calendar grant, same alias namespace, current selection revision and explicit
owner authorization come only from a protected trusted store, never caller
JSON. The private upload challenge and payload use separate fixed routes
(e.g. future reviewed POST /api/native/calendar/v1/challenge and
POST /api/native/calendar/v1/snapshot), owner-auth stand-alone route review
before making any live registration. No general provider command, arbitrary
path/tool forwarding, raw browser cookies, or connector token exposure.
Restrict IPC peer authority and exact methods: only verified native gateway
may produce the separately scoped upload contexts, only verified app
gateway may consume app-only read; no world-readable local socket. Do not
invent UID/groups before examining actual dynamic service identities.

Source-only `today_inbox.py` is a proposed transport core for this approved
composition: default disabled, injected trusted current enrollment/clock,
one exact owner/device/session-bound random challenge hash with <=120s lease
and one-use consumption before validation; no replay/fallback. Recheck
owner/grant/revision/expiry before and after exact upload. Bounded 256 KiB,
<=100 rows, same selected day/zone, future clock skew cannot extend receipt
retention. It keeps only minimized volatile selected-event observation
(no provider calendar aliases, no state/control record, no DB). Status-only
ack. App read requires separately verified exact read scope, explicit app
action and app-only context, never obtains provider data or refreshes
device. The private result preserves `selected-device-query-only` source
coverage. The parked `calendar/today/device_events.py:read_device_events` now
returns exactly (status/count-only summary, private Today event lane).
It consumes one already verified inbox read, never triggers the device or
provider, rejects wrong owner/scope/context/zone, caps TTL by inbox,
observation and current app session expiry, validates/ orders local-day
occurrences, caps displayed rows at 30 with truncation. Existing Today
Reminders projection remains independent; reviewed app composition may
substitute only this actual selected-device event lane, not infer it or
fallback from CalDAV/Cal.com. The UI must explicitly support the distinct
`selected-device-query-only` coverage and display device-local provenance.
Never expose row fields in model-visible tool content. Do not label this as `selected-calendar-window` authoritative
iCloud data or overload existing progress `today` identity. Do not mount a
new tool while the existing Today app-only/UI route remains unverified.

Memory-only TTL expiry is enforced on each use, with trusted local
`expire()` supervisor hook and `clear()` on revocation/logout. Future
composition must invoke local-only expiration at deadline (or short interval)
to drop idle rows, not a provider poll. No persistence, backup or export.
Restart empties inbox. Exact fixture scope and 100-row cap is not a whole
calendar account claim. No upload/router/storage installed here.

## Other options, only if explicitly preferred

**Server-direct iCloud CalDAV for an always-on feed without depending on the
phone:** Apple documents normal account data sharing for supported third-party
apps and app-specific passwords for other apps. A generic Waypoint third-party
Apple Account/CalDAV OAuth authority and exact supported endpoint have not
been verified. Sign in with Apple is not that grant. If Max explicitly
prefers a direct always-on independent service, establish a dedicated normal
Apple application authorization or dedicated app-specific password with him;
never reuse Reminders account session, primary password, existing chat
connector grant or browser cookies. Such a credential must be treated as
potentially broader than a selected calendar or read-only scope. A local
read-only client can enforce exact permitted collection and REPORT methods
but cannot narrow the underlying provider authority. Max must accept that
tradeoff, credential stored only in reviewed protected service configuration,
not chat/repo/UI. Normal owner enrollment must verify supported provider
origin, collection metadata and selection and ask separately for bounded
compound event reads. After selection, exact HTTPS origin/selected VEVENT
collection only; no writable commands, broad collection discovery, other
calendars, URL fetch, cross-origin redirect, or arbitrary principal path.
Use standard CalDAV Depth:0 component metadata and one bounded current
civil-day REPORT with recurrence expansion/property projection, UTC
instants/floating all-day dates, strict response/XML/byte/range/duplicate
checks. If provider ignores property projection or expansion/incomplete
results, refuse; separately approved compound scope may permit narrow
projection without storing extra fields. Existing checked adapter is
**loopback Waypoint Radicale only**, and its path/coverage must not silently
be repurposed to guess iCloud URLs or assume server capability. Distinct
source review/fixture, dedicated provider grant and direct connection test
needed before real content. This is an alternative, not another
simultaneously connected account.

**Existing local CalDAV:** a distinct owner-authorized VEVENT-only shared
collection can be useful if Max explicitly wants a new Waypoint-managed
calendar and deliberately adds it to Apple Calendar. It would display
events placed/synced into that collection, not automatically mirror his
existing iCloud account. Do not create it now, alter Habits VTODO, copy
existing calendars or start a new CalDAV MCP. Existing local Radicale
fixture proved recurrence expansion but ignores property projection and
floating DATE boundary semantics; separately reviewed compound/UTC-home
union consent and strict bounds required. No provider access here.

**Cal.com:** existing selected-calendar read-only API composition remains
source-only, independent scheduling board. Requires dedicated normal Cal.com
OAuth client and reviewed exact callback/consent (APPS_READ, BOOKING_READ,
SCHEDULE_READ, PROFILE_READ only, no booking.write or team scope); the current
ChatGPT connection's broader scopes cannot transfer. Booking/busy intervals
and schedules are not the user's Apple appointment feed. Keep optional
Cal.com board separate, not an event-source fallback for Today.

## Exact activation and acceptance gates (none executed)

- Freeze exact private source/artifact, reviewed Calendar-specific deployment
  receiver and source provenance, isolated synthetic tests, known pre-change
  service state. Verify immutable existing VTODO collection/service and old
  app/auth behavior; no global or full-source surprise restart. Explicit owner
  approval for exact source, narrow data scopes, service/route changes,
  independently reviewed static configuration, and actual provider consent
  before any live access. No access from existing widget/host scopes alone.
- Verify first actual native owner device session and exact selection consent
  without querying other calendars; explicit owner action creates dedicated
  Calendar grant. Verify native calendar authorizations and local selection,
  independent server app read scope, nonce one-use, request binding and
  revocation/expiry/clock boundaries. Never issue or reuse broad credentials.
- Test an isolated fictional gateway/IPC flow with exact scope and peer
  identity, route denied by default, no unknown method/list/URL/selector,
  other-owner/session/revision denial, one-use/expiry/replay rejection,
  malformed/incomplete/stale/empty and current-day all-day/DST boundaries,
  no titles in model output or logs. No native health/reminder grant changes.
- Only after owner selects and approves actual data access, one bounded
  real selected-device observation and read of that exact observation.
  Verify receipt/source/timezone/day/expiry and actual owner-visible Today
  shows correct selected appointments plus independently authorized due
  reminders except designated Habits; unknown/missing part stays unavailable.
  No fake rows, no broad scans, no unapproved extra provider requests, no
  model-visible private text, no unsupported cloud completeness. Verify
  logout/revocation clears memory and native/app scopes deny independently.
- Actual release receipt requires exact active process/artifact/health
  and preserved other services. A fixture, staging or green CI does not
  constitute a provider connection or real installation. Retain rollback for
  this new Calendar service only; no data rewind, unrelated restarts or
  modification of original VTODO service.

## Evidence and references

- Exact current reviewed target VTODO-only capability metadata rechecked without reading
  any task/date/event contents. Named ChatGPT app permission metadata only;
  no list/search events or Cal.com profile/bookings actual read.
- Source `today_inbox.py` and 12 fictional tests against existing exact
  `snapshot_contract.py` on Python 3.13.12. No listener, actual account,
  provider, device or gateway. Add these three files only as an independently
  reviewed optional source-only Calendar slice and pure fixture CI; leave
  legacy assembly and current app identity/asset unchanged.

Primary docs:
- https://developer.apple.com/documentation/EventKit/accessing-calendar-using-eventkit-and-eventkitui
- https://developer.apple.com/documentation/EventKit/accessing-the-event-store
- https://developer.apple.com/documentation/eventkit/ekeventstore/predicateforevents(withstart:end:calendars:)
- https://support.apple.com/en-us/102654
- https://support.apple.com/en-us/121539
- https://www.rfc-editor.org/rfc/rfc4791.html
- https://cal.com/docs/api-reference/v2/oauth
- https://cal.com/integrate


### Companion fixture and integration handoff

The Swift-generated fictional `fixture-today-wire.json` enters the actual
one-use TodayInbox and private lane decoder tests. Native Swift files stay
on the actual private native target lane; the six new server paths
(today_inbox.py, test_today_inbox.py, TODAY-SERVICE-PLAN.md,
fixture-today-wire.json, calendar/today/device_events.py and
calendar/today/test_device_events.py) form one parked backend-only source
family with existing snapshot_contract and agenda dependencies. Update only
source inventory and scoped fixture workflow after root approves integration.
Keep them out of legacy runtime/application package, not live until separately
reviewed real gateway/consent/enrollment/route and native UI upload support.
No Apple Calendar credentials, data, actual permission prompts or new service
installation.
