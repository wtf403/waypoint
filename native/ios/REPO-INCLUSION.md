# Native Waypoint source handoff

**Scope:** Source-only iOS companion + WidgetKit extension, from the exact previously unsigned simulator-built source. Place this tree under a distinct native path (e.g. `native/ios/`) in the private Waypoint source repository only after the deploy-kit owner has finished and the repository owner reviews the delta. Do not mix these targets into server images or server release ZIP. Preserve existing host/runtime workflows. No push performed.

## Build boundaries

- `WaypointCompanion`: native iOS application; App/ + Shared/.
- `WaypointWidget`: embedded WidgetKit app extension; Widget/ + Shared/.
- Xcode project and XcodeGen source retained. iOS deployment target 17.0; previously compiled in Xcode 26.6 / SDK 26.5 (generic simulator Debug).
- Both targets have signing disabled, no Development Team; illustrative bundle IDs `com.example.waypointcompanion.preview` and `.widget`.
- No provisioning profiles, certificates, secrets, user data, build output, binary, or production artwork included.

## Visual assets and font

Latest privately uploaded/reference flame artwork remains a **private design preview only**. This bundle does not contain that image, a traced derivative, or the rejected earlier mascot. The compiled placeholder is the standard system SF Symbol `flame.fill`, used natively, not exported or redistributed. Text uses the system SwiftUI rounded design, not a bundled font. Production replacement must be original commissioned artwork with sufficient rights, or a reviewed open-license asset with full required attribution and compatible distribution terms. If an independent font is introduced, use an appropriately licensed font (e.g. OFL) and include its license and attribution; never copy a proprietary font from a reference. Do not bundle private preview imagery in the app, production release, or source repo without a separate permission/license review.

## Device release gates

1. Confirm actual developer team and unique production bundle IDs in Xcode; register both as needed, without exposing account credentials.
2. Create approved common App Group; replace the placeholder in `Templates/AppGroup.entitlements.template`, configure both targets' entitlements and matching `WaypointAppGroup` Info.plist setting, and embed extension with correct signing. Template is inactive; no actual group yet.
3. Obtain owner's explicit approval and perform ordinary supported Apple signing/install workflow. No install or signing happened in this source stage.
4. Owner chooses Reminders/Calendar access on-device. Apple read access requires full-access authorization; companion reads only selected scopes after explicit owner action and never writes EventKit.
5. Verify selected today checklist/read and shared aggregate on authorized device; streak remains unknown until verified history, no US2 upload or account linkage. Home Screen widget remains disconnected until its protected group snapshot is available. WidgetKit refresh is scheduled by OS, not guaranteed instantaneous.
6. Complete snapshot freshness/expiry and permission-change device validation before any production release; current proof is unsigned build only. No new simulator build or live data access was needed for this handoff.

Prior successful build log SHA256: 887ea39eb050fe74111d1cf1d6831a7a6888f2fbd38ae578df4bbe7a0085ce1c.
Original reviewed component source manifest SHA256: a61c1e439165e44f1737b0cd6c72ef90f20789717a8f74fd797034041d3bf6c7.
