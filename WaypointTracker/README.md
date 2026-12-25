# Waypoint tracker widgets
An additive iOS module. The original NOOP app entry point, native Today/Trends/Sleep/Coach/More screens, sensor acquisition, scoring, consent and existing widgets are unchanged.

- More > Tracker widgets opens the scene selector, a local presentation of current widget totals, and the optional owner-entered widget launch destination. Scene selection changes artwork only. Fictional previews are never saved as totals.
- The existing widget bundle includes the additional WaypointStreak widget. The app and extension share the configured App Group through the WaypointAppGroup Info.plist key. No app-specific identifier, account, network endpoint, credential or external data provider is bundled.
- 104 scene IDs describe generic stylistic variants. The public build uses original procedural illustrations and system fonts; optional owner-authorized original assets can be packaged locally with matching scene IDs. No private artwork or font files are required.
- Widget totals are a local validated snapshot. Without a separately authorized producer, or after expiry, the widget shows unknown values. This module never reads health or reminder records, performs network requests, or automatically publishes data.
- Build with the original project generation and signing instructions. Use the owner's own app identifiers, App Group, appropriate HealthKit capabilities for existing NOOP behavior, and normal first-run permissions. The tracker adds no entitlements.
