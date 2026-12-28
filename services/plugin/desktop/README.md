# Waypoint desktop 0.1.1
Separate local Codex UI package using the actual pinned owner Waypoint dashboard source. Home, Goals, Reminders, Calendar, Memory, Health and Learning remain present; account and provider data stay explicitly disconnected. The desktop-only source recipe removes the fictional Calendar/Learning/Health samples from the bundle, independently of the existing Web and native app builds. No fake records or provider calls.

The fixed Open Waypoint in browser button requests the documented MCP Apps host-mediated open-link for https://waypoint.403.wtf/ on a trusted user click. If unsupported or denied, it displays the address for manual opening. No automatic navigation, browser authentication grant, or data transfer. Dashboard sign-in may be required; the desktop connection remains disconnected.

The existing 48 px rounded-outline SVG icon is retained. The deterministic desktop ZIP contains exactly the five installable source/resource members, not build recipes, fixtures, credentials or app data. The Web shell is a separate distribution with independent version and live registration gate.

## Stable release lifecycle

Desktop 0.1.1 is an immutable, previously reviewed five-member shell. Ordinary
hosted UI source or service changes verify the existing released ZIP and its
pinned SHA-256, exact tracked member bytes, old owner hash, wrapper and Desktop
protocol without recompiling hosted React or emitting another Desktop ZIP.
The separate Web review/source retention lane still runs. Existing Desktop
users retain the same download and open the updated hosted dashboard through
the browser link.

For a deliberate change to one of the five installed Desktop members, review a
new higher Desktop version and exact owner/wrapper pins. The original
`build_desktop.py` (offline reviewed inputs, no examples) and `package_view.py`
build must then match the new tracked view exactly. Hosted-only updates
do not trigger it. After independent review of the new bytes,
`python3 -B plugin/desktop/package_release.py --derive-pin` prints the new
deterministic candidate archive digest without writing an installer; update
`PINNED_VERSION` and `PINNED_ZIP_SHA` in `package_release.py` to those approved
values. Only this intentional version-change path emits a Desktop candidate,
with the same member/readback checks and immutable release collision guard.
Do not replace an old release or treat a hosted UI repin as Desktop approval.
