# Today agenda (source-only, default off)

The visible tab is **Calendar**. Today is its selected-home civil-day
projection, independent of a flexible sleep schedule. This does not
rename, replace or overload the existing progress `today` or Calendar
`life_os.read({view:"calendar"})` tool identities. It adds no endpoint, tool,
scope, mount-time read, background polling, filesystem, storage, OAuth client,
new provider request or consent flow. The current deployment/selection gates
remain exactly as they are. Do not interpret this source patch as a connected
calendar or Reminders integration.

## Existing observations only

The private composition may project a Today response only from already
independently authorized, current selected-provider observations. It injects
the trusted server clock, selected home IANA time zone, exact review-approved
`CalendarGrant` and matching `VerifiedCalendarObservation` produced by the
existing selected iCloud Calendar reader, and/or the exact selected Reminders
scope plus the independently verified Habits list alias in the **same alias
namespace**. The alias is not a list title, a caller-supplied value, a guessed
default or a newly generated identity. `ReminderSelection` and
`VerifiedReminderObservation` are server-internal and not deserialized from a
tool argument. No binding IDs, selected raw calendar IDs or list aliases are
returned. No new caller input or broader authorization is implemented.

- Calendar: project only already returned event occurrences intersecting
  today's civil day in the selected home zone. All-day end is exclusive;
  timed end at midnight does not leak into the next date. Zero-duration
  instants count only on their actual local date. Ongoing/all-day events are
  retained; unrelated future events and cancelled events are not displayed.
  No recurrence generation, provider-wide discovery, task import or bookings
  synthesis. Calendar freshness cap is 5 minutes from the original observed
  read, on the same civil date; no timestamp refresh on projection.
- Reminders: actual open provider record with dueDate exactly today's civil
  date, excluding the designated Habits list by opaque alias, not its display
  name. Overdue/future/undated/completed are not included; nested child may be
  due independently, and a repeat rule never creates a date or occurrence.
  V1 verified scoped graph or V2 current-record graph reconcile with exact
  existing bounded flat records. V2 flat can safely show its available records
  using exact list aliases; V1 flat has only listTitle and is unavailable for
  this exclusion. Missing Habits alias, alias namespace mismatch, scope drift,
  inconsistent graph or no verified snapshot => unavailable, not guessed.
  If the known exact Habits alias is outside the independently authorized
  selected list scope, all selected lists still safely differ. Reminders
  freshness cap 60 seconds, same civil day. No time-of-day is invented for
  current date-only due records. Provider coverage remains **unknown** even
  when the returned bounded graph is locally consistent and empty.
- Both parts independently stale/unavailable/ready. Keep visible rows when
  bounded/truncated, expose that limitation; don't claim "all your events" or
  "all your reminders are done." Calendar coverage is only the selected
  window, not entire Apple account. Never add additional provider calls simply
  because Today is mounted. Do not log personal fields or exception details.

## Optional future app-only wire (no live registration)

```text
schemaVersion: 1
view: "today-agenda"
day: "YYYY-MM-DD"
timeZone: "<approved IANA home zone>"
events:
  ready: {status, observedAt, expiresInMs, coverage:"selected-calendar-window",
          items:[{key,title,allDay,start,end,firstDay,lastDay}], truncated}
  unavailable: {status:"unavailable",reason}
  stale: {status:"stale"}
reminders:
  ready: {status, observedAt, expiresInMs, coverage:"unknown", habitsExcluded:true,
          items:[{key,title,listTitle,dueDate}], truncated}
  unavailable: {status:"unavailable",reason}
  stale: {status:"stale"}
```

Ready event start/end are UTC timestamps for timed events, civil dates for
all-day; firstDay/lastDay are inclusive home civil presentation bounds derived
from exclusive event end. No raw calendar/event/recurrence source IDs.
Reminders use already scoped opaque task keys only, no raw list identifier.
Reasons are fixed non-sensitive categories: not-authorized,
snapshot-unavailable, habits-designation-required,
exact-list-identity-unavailable. A top-level invalid trusted home date/zone
returns {schemaVersion:1,view:"today-agenda",status:"unavailable"}.

All returned Today lane TTLs are capped by the actual next selected-home
civil boundary as well as the original read/provider/context limits, with no
fixed wake/bedtime or 24-hour assumption. A repeated midnight is capped at
its earliest verified instant; if a midnight has no verified representation,
withhold the lane. UI must still expire independently at received monotonic
TTL minus tool round trip and withhold previous-day Today rows after a wall
date change. No day rollover without a new current verified snapshot. There is no new tool
or UI route in this patch; until an explicitly reviewed private composition
wires the projection, existing UI should preserve disconnected messaging. No
new source-only module can enter the existing deployment ABI. On eventual
private migration, explicitly register these three files as a complete
source-only Calendar/Today slice in the source inventory and CI fixture only,
keeping them out of historical legacy assembly.

## Fixture check

From this directory, against the exact existing private adapter sources:

```sh
PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH="$PRIVATE_SERVICES/calendar/icloud/runtime:$PRIVATE_SERVICES/reminders/runtime" \
python3.13 -B -m unittest -v test_agenda
```

13 fictional tests include real existing selected Calendar and v1/v2
Reminders reader composition using in-memory mock transports; one existing
Calendar call and per-selected-list reminder calls are recorded before
projection and identical afterward. No account, provider, real events or
reminders, entitlement, credential, network, server process or file of actual
data is opened.
