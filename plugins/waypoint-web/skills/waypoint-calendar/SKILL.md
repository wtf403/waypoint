---
name: waypoint-calendar
description: Use an installed and individually authorized Cal.com app for availability, scheduling links and supported booking workflows when verified; review calendar requests only with verified providers and get explicit confirmation for booking changes.
---

# Calendar

Dependency: the official Cal.com app must be installed, enabled, and individually authorized for the intended account. Verify its actual exposed tool descriptions and connected capability at invocation. The default standalone Waypoint client has no configured Cal.com provider; the Calendar tab is not a live feed until verified authorization is present.

1. Identify whether the user wants availability, an event type or scheduling link, a booking overview, or a meeting action. Resolve date range, duration and timezone without guessing.
2. Use only the available, approved Cal.com capability that matches this request: calendar inventory, busy times, availability, or bookings where exposed. Busy blocks do not identify private event titles; use neutral booking labels by default, and show a returned booking title only when separate explicit title-sharing consent is verified. A booking/availability response is not evidence that every personal calendar event was retrieved. Never invent a Cal.com tool or event identifier. If the user wants a full personal calendar and Cal.com cannot read it, explain the limitation and use a separately approved calendar provider only when the user wants that provider.
3. Fetch the minimum useful date range, slot or booking fields. Avoid exposing attendee contact information or event notes that are unnecessary. Distinguish confirmed bookings, tentative availability and unavailable/unknown time.
4. If the user wants a meeting booked, changed or cancelled, first present event type, date/time/timezone, duration, attendee/recipient and any note that will be shared. Require explicit confirmation and actual provider write permissions before committing, sending invitations or changing a booking. Do not create a new event when updating one; do not send messages or invitations on read requests.
5. Verify the returned provider booking state/link or action result before reporting it as saved. If Cal.com is unavailable or authorization is missing, explain the disconnected state and offer an unsaved scheduling outline rather than emulate it with guessed availability.
