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

Keep install-candidate preparation separate from recipient OAuth and
authenticated release verification. Explicitly label intended but unverified
provider setup and pending recipient sign-in; never infer real deployment,
registration, scopes or successful import from manifest syntax. No actual
owner-local candidate, receipt, provider URL or account-bound values in the
public source, GitHub variables, logs or public Actions artifacts.
Default to the actual eligible registered remote MCP app wrapper for web/iPhone
and native global sidebar, with a responsive hosted MCP Apps resource. Direct
portable MCP is only a fallback; no mobile eligibility inference. Recipients
may authorize after import; registered candidate preparation still needs the
actual current eligible app reference and reviewed host profile. No fake
registration or local host imitation. Use the documented Apps SDK UI bridge.
