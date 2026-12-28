# Parked Cal.com Today UI contract

This optional source-only slice consumes the exact **private app-only**
`project_calcom_today` result, not generic Calendar results, model text or a raw
provider response. No MCP tool, HTTP request, auth grant, app route or
provider access is registered. The shipping host, real Calendar gate, app
resource and bundle are unchanged.

`decodeCalcomToday` accepts only the bounded current civil-day wire. Busy
intervals are anonymous clipped occupancy, and account-host bookings are
separate accepted/pending appointments with neutral labels and always partial
coverage. An unavailable or stale lane cannot become a verified empty lane;
even empty ready data cannot prove there are no calendar events or that a
time is free. Custom booking titles remain rejected: the currently reviewed
standalone service does not enable their separate title permission.

`calcomTodaySections` provides two display sections (Busy blocks, Cal.com
bookings) and an explicit "Calendar events not provided by Cal.com" notice.
Keep those separate from the independently authorized named Calendar/Apple
event timeline. No all-day flag, event identity, title or free-interval
inference from availability. The in-memory view must recheck freshness on
expiry, foreground/resume, civil-day rollover or clock changes; discard it
on close, session/owner/scope loss or disconnect. Do not persist it.

Later integration needs the separately owner-approved Cal.com OAuth grant,
selected account/calendar binding, reviewed isolated service, app-only
gateway and host dispatch with an immutable verified request context.
This decoder's shape validation is not authorization. Do not mount it
automatically, move it into the constrained plugin artifact or change the
real Calendar event decoder. Actual integration must independently review
size, owner binding, cancellation, expiry and mobile presentation.

## Synthetic acceptance only

Run from the reviewed private source root. Python 3.10+ uses only the existing
in-memory fictional Cal.com transport (no account/provider/network reads).
Bun consumes the actual generated backend projection:

    fixture=$(mktemp)
    python3 -B calendar/calcom/ui/fixture_today_ui.py > "$fixture"
    CALCOM_TODAY_UI_FIXTURE="$fixture" bun test calendar/calcom/ui/today-board.test.ts
    rm -- "$fixture"

This complete optional source group depends on the existing Cal.com adapter
and Today supplement. The current shipping host/source archive has no
import of this module.
