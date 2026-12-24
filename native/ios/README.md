# Waypoint iPhone companion + Home Screen widget

Native SwiftUI application and WidgetKit extension in one checked-in Xcode project. iOS 17+, systemSmall only (one layout; no timer). Approved composition: full square artwork; smooth streak flame 13.61% width × 15.03% height, central streak row at 12% / 16.7%, numeral 20.2% width (four digits 91%), caption at 30.3%, progress group 72% wide and 7% from bottom, line height 2.6%. Native rounded heavy system font and original temporary SwiftUI flame vector stand in for the private reference art and font. No reference or proprietary character/font binaries included.

The companion contains an explicitly labeled fictional preview (372 days / 10 of 16) outside the card. Production placeholder, gallery snapshot and actual timeline use only verified local stats; no fabricated zero, 16-item assumption, or sample. Planned rest has no claimed progress; missing, expired, wrong time zone/date or synthetic stats are unavailable. Numeric transitions occur on changed data, not a continuous timer; Reduce Motion respected.

## Build
Open Waypoint.xcodeproj, scheme Waypoint. Unsigned simulator:
    xcodebuild -project Waypoint.xcodeproj -scheme Waypoint -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath /tmp/waypoint-derived CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO -jobs 4 build

project.yml is the maintained XcodeGen source. No external package dependencies.

## Owner signing and install (not performed)
Choose an existing authorized Apple Developer team, register/choose production application and extension bundle IDs (com.example.waypoint.preview placeholders illustrative), enable ordinary signing for both targets and extension embedding; configure authorized device and Developer Mode if required. No actual account/team/certificate/profile selected. Do not change account credentials. After owner-approved signing and install, add Waypoint from the Home Screen widget gallery.

## Local snapshot and optional future source
Wire follows the repository widget-stats contract: schemaVersion=1, kind=waypoint.widget-stats, availability=ready|stale|unavailable, observed_at UTC ISO-8601 Z (nullable), date YYYY-MM-DD (nullable), timezone IANA (nullable), scheduled_total/done/streak_days integer or null, state complete/in_progress/not_started/unknown, synthetic boolean. Ready only, synthetic=false, current local date and timezone, fresh under 900s, 0≤done≤total and valid state. For total=0 (planned rest), state unknown and progress —/—; a verified known streak may remain. Streak history not inferred.

Use same explicitly authorized App Group capability on both targets, replace inactive entitlement template with exact group, set WAYPOINT_APP_GROUP in both targets. Group aggregate waypoint-widget-stats-v1.json <=4KiB, no item titles, credentials, raw history, or personal records. Approved producer can call WidgetStore.publish then reload WidgetCenter; writer rejects synthetic/unverified data. No producer or group configured now, real widget remains unavailable. At expiry or midnight provider schedules disconnected entry; iOS may defer refresh and cannot guarantee instantaneous change. No network, account grant or Apple data permission invoked. Future approved data transport must follow separate exact route/auth contract, reject redirects and other hosts and not trust client-supplied owner IDs.

## Artwork pipeline
Separate private repository widget-art/ manifest is the source of reviewed artwork. Build intentionally independent of it. Verify approved PNG IDs/hash/rights, then owner-controlled build step can copy ONLY approved files into a folder reference WidgetArt/ in both targets, naming by stable ID (keep-moving.png, first-light.png, golden-burst.png, planned-rest.png, data-unavailable.png). Renderer reads fixed names from its own main bundle. No downloader or generated artwork pipeline enabled. Rebuild before use. Do not import reference character/font binaries; replacement font requires verified appropriate license.

## Tap / ChatGPT
Default widgetURL points to companion waypoint-preview://widget. Optional build setting WAYPOINT_CHATGPT_PLUGIN_ID must be real approved account plugin ID; default blank. This constructs official iOS ChatGPT app-relative entrypoint chatgpt://plugins/<plugin-id>/app/life_os.open (directly published plugin, no marketplace component), without invented ID or token. Candidate via widgetURL; Apple documents widget URL routing into containing app, so direct cross-app opening requires real iPhone verification. Companion exposes explicit Open Waypoint in ChatGPT button when configured, as fallback. No automatic URL opening or remote tool invocation. No registered or installed iOS ChatGPT plugin or mobile access claimed.

Official references:
- https://developer.apple.com/documentation/widgetkit/linking-to-specific-app-scenes-from-your-widget-or-live-activity
- https://github.com/openai/mcp-extensions/blob/main/docs/spec.md#deep-links
- https://developer.apple.com/documentation/widgetkit/keeping-a-widget-up-to-date
