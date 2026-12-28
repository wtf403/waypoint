# Selected device Calendar snapshot (source-only)

An optional native EventKit vertical slice for Waypoint. This is **not** a Calendar connector registration, upload route, signed app, or evidence of live access. It remains independent of selected-list Reminders, Health and Learning.

## Owner consent and wiring, intentionally not implemented here

1. After normal existing Waypoint native Apple owner sign-in, add an explicit Calendar connect flow. Explain before Apple's prompt that iOS 17+ requires **full Calendar access to read events**, including the ability to modify calendars at the OS API level. Waypoint will only read the individually selected calendars; it does not use those write APIs.
2. Include reviewed `NSCalendarsFullAccessUsageDescription` in that future target and request `requestFullAccessToEvents()` in response to the owner's deliberate connect action. Owner, not this module, approves the prompt. If denied/restricted/write-only/revoked, unavailable. Use the normal device calendar chooser, never ask for Apple Account passwords/tokens. Store the exact selected local IDs only in protected native app storage after explicit selection (1–16 unique valid IDs; never nil/unrestricted). The module does not enumerate a calendar list, invoke an authorization request or access an actual event store in tests.
3. Separately display/obtain approval for the specific export to owner-controlled Waypoint server: chosen calendars, seven civil days, title/date or times, local calendar and occurrence aliases, time zone, observation time and coverage. The native app must bind this choice to a fresh random per-consent binding ID (lowercase hex 32–64), current verified owner/signed session and exact sorted opaque aliases. App selection is not an Apple per-calendar permission or a server grant. The future trusted service must record the approved grant independently, bind it to the current authenticated owner and route, use a dedicated narrowly scoped native upload authorization, enforce request expiry/exact-body or equivalent anti-replay protection, validate current grant/revocation, separate storage, bounded retention, read visibility and disconnect/delete. No new scope, route, secret, persistence, key or grant was installed/registered here.
4. Only after these prerequisites build/run a real one-shot read. Native provider accepts an injected store, resolves selected IDs, checks full permission before and after, and invokes a selected-only `predicateForEvents(withStart:end:calendars:)` and `events(matching:)`. Apple's event fetch is synchronous; cancellation/elapsed-limit/permission changes discard any return but cannot interrupt that synchronous call. No network/background or write operation exists here. A native module must be compiled into the proper signed target and owner must separately authorize export; this source alone does not add the UI.

## Data and coverage

- Require the owner's selected home zone to match current device and process default zone throughout query. Apple's floating all-day dates use default time zone. Strict local midnight civil dates retain exclusive end (no 24h arithmetic; seven-day range across DST is 167h or 169h as appropriate); malformed ranges, unsupported zones or unknown ambiguity fail closed. Timed values use UTC RFC3339 milliseconds. Original occurrence date (not edited start) contributes to the locally derived recurring/detached occurrence alias. No inferred recurrence/history or cloud completeness. Apple's identifiers may change, so the aliases are binding-local observation identifiers, not durable cross-provider series IDs.
- Maximum 100 returned events, 5s elapsed/discard threshold; out-of-window/cross-scope rows, wrong/missing selection, duplicate identity, missing required data or permission/consent fail unavailable. Exact end boundary is excluded; known cancelled rows omitted. A title missing from provider alone is labelled Untitled event. No raw local IDs, notes, attendees, location, URL, attachments, alarms, organizer, recurrence rules or account IDs are serialized. Opaque aliases are SHA256 with per-binding framing; these are pseudonyms, not authentication.
- `CalendarExportSnapshot` represents **selected device query only**. An empty result must be labelled "No events returned on this device", not "no iCloud events". EventKit cannot certify a fully synced iCloud account. no network data is fetched by this code beyond the system EventKit local-store API. Existing read-only official-connector path remains separate.
- Pure server `validate_snapshot` accepts only exact fields/aliases, strict bounded UTC/floating-date coverage and typed owner/grant/request context, rejects stale/wrong-owner/wrong-scope/malformed/duplicate/out-of-window. It emits a private `validated-device-snapshot` (not current live `life_os.read` payload); root must review a distinct device-local coverage label and host binding before exposing it. The proposed upload scope string is not registered. Caller still needs real trust, one-use request validation and revocation. No actual upload/read is attempted.
- Integrate this directory under **sync/calendar/** as source-only. Keep it out of historical runtime assembly and existing four-file plugin archive until a distinct reviewed deployment contract is approved. Do not add it to current server startup, native Sign-in UI, Entitlements, Info.plist, Reminders service or storage.

## Reproducible fictional validation

Run from this directory on an authorized Mac; tests use only Foundation/CryptoKit and static fictional fixtures, never construct an EKEventStore:

```sh
xcrun swiftc -typecheck -swift-version 6 -sdk "$(xcrun --sdk iphoneos --show-sdk-path)" -target arm64-apple-ios17.0 CalendarSnapshot.swift CalendarEventKitProvider.swift
tmp="$(mktemp -d)"
xcrun swiftc -swift-version 6 CalendarSnapshot.swift CalendarSnapshotTests.swift -o "$tmp/calendar-test"
"$tmp/calendar-test"
"$tmp/calendar-test" --fixture-wire > "$tmp/fixture-wire.json"
cmp fixture-wire.json "$tmp/fixture-wire.json"
python3 -B -m unittest -v test_snapshot
```

Primary docs:
- https://developer.apple.com/documentation/EventKit/accessing-calendar-using-eventkit-and-eventkitui
- https://developer.apple.com/documentation/eventkit/accessing-the-event-store
- https://developer.apple.com/documentation/eventkit/ekevent/startdate
- https://developer.apple.com/documentation/eventkit/ekevent/occurrencedate
- https://developer.apple.com/documentation/eventkit/ekeventstore/predicateforevents(withstart:end:calendars:)
