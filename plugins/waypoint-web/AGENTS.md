# Optional Waypoint web client source-review scope

Keep this directory separate from the native fork and its offline/device
architecture. Do not change native code, app permissions, BLE/HealthKit,
data export, dependencies or native build/release workflows for a plugin task.
No server-side auth/provider code, personal data, real registered app IDs,
credentials, private config, secret-derived artifacts, live endpoint probing,
or deployment in this public subtree.

Preserve the repository's existing LICENSE, Required Notice, attribution and
third-party licenses. Newly authored client or scaffold additions need owner
rights confirmation and accurate licensing before public publication. Do not
copy private implementation or third-party assets whose rights are unclear.

Change only reviewed public source files. Keep the explicit source allowlist
current when adding an intended file; reject unknown tracked paths. Test in a
synthetic isolated environment. No automatic registered-app archive on public
CI, no real receipt or account mapping, no generated bundle artifact. Record
actual substantive changes in the root CHANGELOG with UTC timestamp, distinguish
source validation from release, and inspect triggers before a main push.

Use only the owner-local native four-member Connect-only registered-app
wrapper for current eligible web/iPhone/global-sidebar apps; actual provider
must already be configured with independently reviewed canonical
`waypoint.canonical.read` only,
required app access and actual Connect action/availability. Review the exact
`life_os.open` global opener with empty object arguments and the registered
read-only fullscreen resource; tool name, resource and global entrypoint are
bound by the receipt. Preserve matching registered app and package branding;
both manifest logo/composerIcon references must agree with one rights-approved
square PNG of at least 48 px. Recipient OAuth
occurs after install; explicitly pending and consent unverified. No setup-pending, direct archive/desktop fallback or
legacy authenticated-review entry point. Actual private app reference, receipt,
icon (owner-supplied rights-cleared original) and candidate output remain
outside all Git worktrees and public Actions. Bind exact current repository
and fresh review fields plus all four exact member hashes. Do not add hosted
backend, account mapping, native asset, arbitrary permissions or UI/runtime
code to that archive. Never claim successful host classification or real
mobile acceptance from structure alone. Retain the documented Apps SDK UI
bridge for the separate source client.
