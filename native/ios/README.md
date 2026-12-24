# Waypoint native companion + widget (unsigned prototype)

Minimal small/medium Home Screen widget with a dominant streak number, compact today count, light/dark appearance, neutral SF Symbol flame, and numeric data-change transitions. Fictional previews are disclosed outside the card. The old mascot was removed. No copied third-party character art.

The companion includes explicit user-triggered Apple permission buttons. Apple requires full access to read EventKit calendars/reminders, even though this prototype never writes them. The user selects up to eight reminder lists and eight calendars. Today-only incomplete-due and completed-today predicates populate choices for explicit selection. Earlier-completed/recurring reminders are excluded from the pilot; the user must confirm the complete *selected* checklist, not an inferred whole-account plan. Calendar events for selected calendars are queried for today's local day, only on explicit refresh. Titles are transient local UI only. No account access or on-device permission occurred in development.

The exact selected reminder binding adapter and projection came from colleague's reviewed source; ReminderBinding acquired Codable only for application-local persistence. On refresh it looks up exact local IDs, verifies external IDs, list, due day, and nonrecurring record. Unknown/missing evidence fails closed; it never broadly searches fallback history. Calendar source IDs and reminder binding IDs are stored app-local with file protection; no title, raw events, token or account data stored. The widget snapshot contains only version, timestamp, time zone, local date, done, total and nullable streak. No fabricated streak: until an independently verified habit plan/history exists, streak remains unavailable. Actual widget stays disconnected in this unsigned source configuration because App Group is not provisioned.

## Build
Open WaypointCompanion.xcodeproj, scheme WaypointCompanion. iOS 17+. To build unsigned, simulator only:
```
xcodebuild -project WaypointCompanion.xcodeproj -scheme WaypointCompanion -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath DerivedData CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build
```
Neither simulator nor iPhone installation is performed. No live data used.

## Future real install, owner action
Use a real registered team and unique app/extension identifiers; provision the same explicitly approved App Group on both targets, copy the inactive entitlement template (replace placeholder), set the matching WaypointAppGroup Info.plist string in both targets, then sign/build/install with owner approval. Only app aggregate goes in this group. On explicit refresh, app atomically writes snapshot and asks WidgetCenter to reload. No server or remote upload. Widget rejects stale/malformed, wrong-date/zone aggregate, and provides disconnected timeline entry. System may defer timeline updates; never claim guaranteed immediate revocation or continuous background sync. App can clear local selection/snapshot; revoke OS permissions in Settings. This prototype intentionally does not automate background reads, include verified history, or sync US2.
