# Cal.com in Today: what the official read API actually provides

Reviewed 2026-12-26, public provider documentation and source only. No
account/profile/calendar/booking data or credentials read; no OAuth/client
creation, browser mutation, route, deployment, or live service changes.

- [Calendar inventory](https://cal.com/docs/api-reference/v2/calendars/get-all-calendars)
  identifies connected accounts and calendar IDs/selection state, not events.
  [Busy time endpoint](https://cal.com/docs/api-reference/v2/calendars/get-busy-times)
  accepts exact selected credential/external ID pairs, home timezone and date
  range, but output is intervals and a source string. It does not supply title,
  calendar event UID, event recurrence, all-day flag, or completeness of a
  full event diary. Even an empty busy array is not proof of no events.
- [Bookings](https://cal.com/docs/api-reference/v2/bookings/get-all-bookings)
  returns Cal.com scheduling records. Existing private board already reads
  finite padded dates with cursor pagination and selects only appointments
  whose hosts include the enrolled account. Pending and accepted are distinct;
  filters constrain start/end rather than exact overlap, so coverage remains
  partial. Bookings are **not** evidence of membership in an owner-selected
  connected calendar.
- [Calendar meeting details](https://cal.com/docs/api-reference/v2/cal-unified-calendars/get-meeting-details-from-calendar)
  currently documents Google only, using a previously known provider event
  identifier, e.g. one obtained via an existing booking reference. The compound
  returned record may contain titles, descriptions, meeting access details and
  participant private contact data. It is not an Apple calendar list by date.
  Do not add this request to the private read-only board or derive event UIDs
  from busy intervals. Public [cal.diy source](https://github.com/calcom/cal.diy/blob/main/apps/api/v2/src/modules/cal-unified-calendars/controllers/cal-unified-calendars.controller.ts)
  also contains a connection-scoped Google-only event-list code path, not
  proof that the production Cal.com account exposes that endpoint or OAuth
  scope. It does not establish Apple or Outlook list support.
- [Unified Calendar product page](https://cal.com/unified) promotes more
  provider functionality and a waitlist; not an exact currently granted
  hosted event-list contract. No broadening or assumed route.
- Existing board requires independent dedicated APPS_READ, BOOKING_READ,
  SCHEDULE_READ, PROFILE_READ grant. [OAuth docs](https://cal.com/docs/api-reference/v2/oauth)
  show these cover compound reads; BOOKING_READ also reaches other resources
  such as recordings and transcript links, and some public actions do not
  require token scopes. Preserve existing strict GET/path/parameter allowlist
  and never inherit write scopes, generic forwarding or prior ChatGPT grant.

## Parked source-only supplement

`today_calcom.py` consumes only an internal AuthorizedBoard after the existing
BoundCalendarBoard returned to the exact owner/device-independent selected
Calendar/Cal.com app read context. It does not create an observation or fetch
data. Current trusted grant/revision/app-only request must still match; observe
only current home civil day, exact existing seven-day range and UTC-millisecond
record shape. Independent freshness per existing board and trusted start,
maximum 5 minutes, capped at the verified end of the selected home's current
civil day (not a sleep/wake schedule or fixed 24-hour elapsed period);
expire/stale fail honest. No provider raw identifiers,
calendar names/email, source string, descriptions, attendee or schedule
details. Existing title opt-in respected, neutral booking titles default.

Never inject its data into existing `project_today.events`, since that lane's
`selected-calendar-window` means actual authorized Calendar event records.
Instead a future reviewed UI composition may render two distinct Today
sections:

- `view: "today-calcom"`, `calendarEvents: "not-provided"`.
- `busy` lane: start/end intersect current day, clipped to current day only;
  coverage `selected-busy-intervals-only` or `selected-busy-intervals-partial`;
  no inferred event title/identity/all-day/free gaps.
- `bookings` lane: overlapping account-host accepted/pending bookings,
  original start/end; coverage always `account-host-bookings-partial`.
- An unavailable provider lane remains unavailable, not zero; a ready empty
  lane does not imply no calendar events. Response-local keys have distinct
  prefixes, not persistent provider event IDs.

Existing actual Day agenda remains a separate selected Calendar provider route
(e.g. native EventKit approved selected-calendar snapshot). If Max wants
fully named Apple Calendar events, normal Apple access/selection is required.
No new provider read or default runtime activation. Run only isolated fixture
`python -B -m unittest -v test_today_calcom` from the calcom source directory:
uses exact existing selected-board implementation and fictional Fake transport;
no network, no token, no external account records. No changes to existing
`calendar/today/agenda.py` or release ABI. Future assembly may park these three
files as an optional complete source group, not mount in current app.
