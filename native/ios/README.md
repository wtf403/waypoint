# Waypoint iPhone companion + Home Screen widget

Native SwiftUI application and WidgetKit extension in one checked-in Xcode project. iOS 17+, systemSmall only (one layout; no timer). Approved composition: full square artwork; rounded streak flame with transparent central teardrop, natural visible 68.5/83.2876 aspect ratio, equal visible numeral cap height, central streak row at 12% / 16.7%, numeral 20.2% width (four digits 91%), caption at 30.3%, progress group 72% wide and 7% from bottom, line height 2.6%. The original Waypoint Digits TTF is bundled in the app and extension: exact source from the private widget-font/ tree, registered in each process only. CoreText measures actual digit outlines and normalizes the visible cap to 16.5% of card width; the flame has the same visible height, fitting the fixed score row and available width. Dosis Medium (500), exact licensed OFL variable font, is used for the caption at 8.2%. System rounded font is the fallback, and unknown em dash uses system text because original digits font has no punctuation. No proprietary typeface binaries. All 104 reviewed private mood assets are included in a shared Xcode asset catalog, with original vector fallback when an asset is missing.

The companion contains explicitly labeled fictional previews outside the card with a selector for all 104 moods. Sample numbers vary coherently by selected mood; unavailable and planned-rest previews have no claimed progress. Production placeholder, gallery snapshot and actual timeline use only verified local stats; no fabricated zero, 16-item assumption, or sample. Planned rest has no claimed progress; missing, expired, wrong time zone/date or synthetic stats are unavailable. Numeric transitions occur on changed data, not a continuous timer; Reduce Motion respected.

## Build
Open Waypoint.xcodeproj, scheme Waypoint. Unsigned simulator:
    xcodebuild -project Waypoint.xcodeproj -scheme Waypoint -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath /tmp/waypoint-derived CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO -jobs 4 build

project.yml is the maintained XcodeGen source. No external package dependencies.

## Owner signing and install (not performed)
Choose an existing authorized Apple Developer team, register/choose production application and extension bundle IDs (com.example.waypoint.preview placeholders illustrative), enable ordinary signing for both targets and extension embedding; the included original opaque 1024×1024 flame icon is app target only; configure authorized device and Developer Mode if required. No actual account/team/certificate/profile selected. Do not change account credentials. After owner-approved signing and install, add Waypoint from the Home Screen widget gallery.

## Local snapshot and optional future source
Wire follows the repository widget-stats contract: schemaVersion=1, kind=waypoint.widget-stats, availability=ready|stale|unavailable, observed_at UTC ISO-8601 Z (nullable), date YYYY-MM-DD (nullable), timezone IANA (nullable), scheduled_total/done/streak_days integer or null, state complete/in_progress/not_started/unknown, synthetic boolean. Ready only, synthetic=false, current local date and timezone, fresh under 900s, 0≤done≤total and valid state. For total=0 (planned rest), state unknown and progress —/—; a verified known streak may remain. Streak history not inferred.

Use same explicitly authorized App Group capability on both targets, replace inactive entitlement template with exact group, set WAYPOINT_APP_GROUP in both targets. Group aggregate waypoint-widget-stats-v1.json <=4KiB, no item titles, credentials, raw history, or personal records. Approved producer can call WidgetStore.publish then reload WidgetCenter; writer rejects synthetic/unverified data. No producer or group configured now, real widget remains unavailable. At expiry or midnight provider schedules disconnected entry; iOS may defer refresh and cannot guarantee instantaneous change. No network, account grant or Apple data permission invoked. Future approved data transport must follow separate exact route/auth contract, reject redirects and other hosts and not trust client-supplied owner IDs.

## Widget artwork gallery

The separate private widget-art/ aggregate manifest at verified source commit de26eb588815a93a76392906fcc263052747ad91 has 104 actual scene assets and 72 SVG alternatives. ASSET-SOURCE.json pins exact source manifest SHA-256 0f7151d7921eea7ebeee67c037217696a5c11e3ad7f1a5fe190e7795fd941dbf, selected byte hashes and catalog paths. All 18 previous IDs preserved; four previously visually verified vector SVG sets retained and 100 PNG originals used for all other scenes (the manifest prefers PNG). Shared/MoodArt.xcassets and exact sanitized MoodCatalog.json are included in both targets. No original reference screenshot, proprietary Duolingo font, or unreviewed art imported. Private personal-use only; no public redistribution rights asserted.

The Waypoint app opens Choose widget artwork to see the actual widget preview and lazy thumbnail grid of all 104 images. Filter by state, season, time or occasion. Tap an image to pin it (visual only); tap Automatic to return to verified progress-state selection. Auto with style applies explicit season/time/occasion filter choices only to scenes eligible for the actual progress state; no inferred time, occasion, season, health, exercise or focus state. State filter is browsing only. If no compatible style candidate exists, fall back to original deterministic verified-state mapping. No timer, random cycling or calendar/health access. Dark/light foreground derives from reviewed per-scene recommendation.

Pin/auto/style preference is bounded 2KiB local JSON in the same protected App Group, validated stable IDs/tags, written atomically, and reloads WidgetCenter. Actual stats are independent: unknown always —; planned rest never false 0/0; selected art cannot mutate habit stats or streak. The explicitly labeled app-only fictional toggle demonstrates sample figures without saving them. Widget timeline archives selected artwork ID independently from stats, including at expiry. Unavailable group preference falls back to automatic. No personal data observed.

## Typography and icon provenance
- WaypointDigits-Regular.ttf from private widget-font commit 5ef2855aa5c81258b4006da76dec87a4d5720e7e, exact SHA256 1a553f29ae1003d7d8d029d8620607da0ac41ac66158cdcc455696b42c5bf786. Original private project glyphs, no third-party font copy. Register only within app and widget process.
- Dosis-Variable.ttf official Google Fonts https://github.com/google/fonts/tree/main/ofl/dosis exact SHA256 b2238eef0b3464904fed097ef274c704bc63d21407369b7d7a5be7b0821a0e82; accompanying SIL OFL exact SHA256 6dfa3951f0c829518b284608fcc1acb196cba1536b1ae1713a49deccde1ccc53 retained in both resources. Select named Medium face or CoreText weight 500 variation axis, fallback if font unavailable.
- AppIcon.png original flame path designed in this source, SVG under Templates/AppIcon.svg; 1024 opaque RGB, generated locally, no brand or borrowed screenshot. PNG SHA256 70c8f29e8b6562218eaafb7fce4cf0d080571ff61e2ba4a3ec0d68df724c789d. No system-wide font installation.

## Tap / ChatGPT launch setting
Default widgetURL opens the containing companion (waypoint-preview://widget). In the Waypoint app, scroll to Open in ChatGPT, paste the full documented iOS deep link, and tap Save link. Allowed format chatgpt://plugins/<plugin-id>[@<marketplace>]/app/<tool-name> with optional percent-encoded app-relative path (e.g. ?path=%2Ftoday). Only plain local route segments accepted; no nested query strings, fragments, extra parameters, external URLs, user information or tokens. The owner must supply the actual account plugin URL; no invented ID. Clear resets to Waypoint. No URL opened by save or validation; no network request.

The optional canonical URL is the only stored value in dedicated App Group waypoint-launch-url-v1.txt, bounded to 512 bytes, atomically written with complete file protection and revalidated before each read. No app-group-less local fallback. Missing, invalid, locked or inaccessible group falls back to containing app. Saving or clearing asks WidgetCenter to reload timelines. OS rendering can be deferred; wait for widget refresh. The saved destination is emitted on next timeline entry, using widgetURL. Apple documents widgetURL routing into containing app; direct cross-app behavior requires real iPhone verification. If Waypoint receives its exact saved configured URL, it forwards only that explicitly selected link; companion also has an Open in ChatGPT now button. Unrelated incoming URLs are ignored. No actual plugin account connection or mobile eligibility claimed.

Official references:
- https://developer.apple.com/documentation/widgetkit/linking-to-specific-app-scenes-from-your-widget-or-live-activity
- https://github.com/openai/mcp-extensions/blob/main/docs/spec.md#deep-links
- https://developer.apple.com/documentation/widgetkit/keeping-a-widget-up-to-date

## Current server integration

The app includes the native OAuth client enrolled on US2, with sign-in enabled
in Info.plist. The server stores Waypoint progress and uses the owner timezone
Asia/Riyadh. The signed build still needs a provisioned App Group and actual
authentication/widget verification on the phone. The simulator build alone
does not prove those capabilities.

Widget destination also accepts a named shortcut using Apple’s
`shortcuts://run-shortcut?name=...` URL. Additional input and callback parameters
are rejected. WidgetKit controls the final launch behavior; a direct hop without
the containing app becoming visible has not been verified on the phone.
