# Cal.com Calendar preview — private default-off composition

## Actual account and source status

A dedicated Cal.com integration requires separate owner-reviewed minimum read-only booking, event-type and profile access as needed by the selected UI. An existing ChatGPT or other provider connection is not proof of Waypoint consent; never copy its credentials or grant write access as a shortcut.

Cal.com is a scheduling/booking availability surface. Provider-selected connected calendars supply busy intervals, Cal.com-created appointments supply bookings, and a schedule supplies configured working windows. Booking slots require separately scoped event type/link availability. Apple Calendar and CalDAV store actual calendar events; this board is not an iCloud event mirror and does not expose full Apple event titles/descriptions.

## Source and trust boundary

- Exact existing `calcom_calendar.py` and original fixture tests preserved; composition.py adds an independently selected owner-bound gate around them. Default `mount(server)` adds **no tool**, leaves existing runtime catalog unchanged. The optional `waypoint.calendar_board` is read only, app-visible only, zero input parameters, private board metadata only; host still processes app metadata. It MUST NOT be wired to generic model-visible MCP, shared bearer or user-supplied context.
- Future trusted app gateway injects current verified owner, request-bound consent context, app-specific read scope and exact current provider revision. Independent dedicated Cal.com grant scopes must be exactly APPS_READ, BOOKING_READ, SCHEDULE_READ, PROFILE_READ. Any write or unrelated team/organization scopes rejected (including current ChatGPT connector grant). Only explicitly approved 1–8 exact credentialId/externalId pairs, also selected in provider, may appear or be sent in busy query. No names/email/contact/location/URL/description data passed to output. Title display defaults off/neutral; separately user-approved title flag optional. Connected-calendar inventory and booking/schedule/profile endpoint responses can include compound private fields; owner must consent to bounded reads, no raw retention or disclosure. Incomplete inventory or missing/revoked selection returns reauthorization rather than false availability. No arbitrary URL, route, request, credential, provider client, OAuth or token store implemented.
- Five fixed HTTPS read endpoints, bounded page/time/byte limits; private provider transport remains injected, owner-specific and vault-backed. No real external network or booking operation. Actual endpoint contexts and identity must be independently verified per request; metadata cannot establish authentication. Recheck grant/context before each call and after final projection.
- Existing Cal.com candidate UI contract decodes actual composed result with only selected rows, generic booking labels and partial booking coverage. Preserve distinct busy/booking/schedule semantics and unknown coverage. Root must merge its Calendar presentation into current new flat navigation without wholesale overwrite; do not add multiple provider routes or make a fictional example look connected.

## Owner's concrete next step, after defining reviewed callback

The later parked standalone plan now proposes the fixed callback and exact
client/selection controls, but its provider approval, actual service and
first-party owner read authority remain unverified. Follow the
[standalone owner-control readiness HOLD](STANDALONE-REVIEW.md#first-party-owner-control-and-today-read--readiness-hold)
before any connection or read. Existing operator approval references, Apple
link markers and the broader ChatGPT grant are not browser Cal.com consent.

Official Cal.com docs confirm provider's developer page: https://app.cal.com/settings/developer/oauth . Existing account owner (no new account needed) registers a dedicated Waypoint OAuth client there with exact literal HTTPS callback hosted by Waypoint, **only** APPS_READ BOOKING_READ SCHEDULE_READ PROFILE_READ; provider reviews pending client before activation. This repository does not yet have the actual callback or vault transport, so don't submit a guessed callback or create duplicate client. Once reviewed and approved, open normal Cal.com consent page; owner approves read-only grant and the exact connected calendars, bounded compound profile/calendar inventory/bookings/default schedule reads; booking title opt-in separate. Verify returned scopes, provider account ID and exact selection. Never inherit booking_write from ChatGPT, copy tokens/browser session or impersonate owner. Use official authorization-code/PKCE or confidential client flow as reviewed; no broad generic forwarding, no secret in app/web source, no posting booking/availability changes. Full service connection and actual phone launch remain unverified.

Official references:
- [OAuth client registration and scopes](https://cal.com/docs/api-reference/v2/oauth)
- [Cal.com integration and badge](https://cal.com/integrate)
- [Official hosted MCP](https://cal.com/docs/mcp-server) (toolset filtering is not OAuth scope control; separate host grant, not persistent Waypoint integration)
- [API introduction](https://cal.com/docs/api-reference/v2/introduction).

## Verification

Re-run `python -B -m unittest -v test_calcom test_composition` in reviewed MCP 2.4.1 fixture environment. 16 prior backend/actual SDK tests + 7 new composition/actual SDK tests passed with fictional profile, calendar, schedule and booking fixtures. Prior 13 UI contract tests reran; independently serialized actual new app-only MCP result decoded in prior JS UI contract, exact one selected calendar, neutral booking titles, no raw IDs, partial booking coverage. Local source-only, no credential reads, account grant, actual API calls, live service modifications or deployment. Integrate as **sync/calcom/** optional source-only; not a legacy release artifact until separately reviewed owner-bound gateway and deployment path.
