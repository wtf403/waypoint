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
