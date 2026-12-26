# Waypoint optional MCP web client — source review

This directory is an isolated optional Waypoint web client and public
noncommercial source-review scaffold. It is not connected to the native NOOP app, its
Bluetooth sync, on-device database, Apple Health/watch data, or build/signing
targets. It does not modify the project's native local-only/anonymous behavior,
and it is not intended as an upstream NOOP hosted-service contribution.

**Not an installable ChatGPT plugin archive or a live service.** No account,
provider, endpoint registration or OAuth client is packaged here. The hosted
MCP server, authorization backend, actual device/account records and deployment
belong to a separately approved environment. The client communicates only
through the documented app-host JSON-RPC bridge; no browser-side provider token,
direct provider request, account storage or native hook is embedded. Health and
Learning local examples are deliberately synthetic or unsaved; provider views
remain disconnected until authorized data is supplied through supported host
contracts. A valid client result schema is not proof of authorization.

The optional client source was authored for the Waypoint dashboard; the public
fork previously included an unrelated editable dashboard input at commit
1b9404dc0cce9dc319b4f122e4a8564a7af91bf6 (app/index.html). This directory
contains the reviewed client source only, not the deployed/bundled asset,
native app source, private hosted runtime, authentication code, real fixtures
or third-party font/icon/image assets.

## Source validation

The public workflow validates the explicit public-source allowlist, fictional
UI/contract tests, strict TypeScript and a transient Vite build using the
pinned package lock. It produces only a deterministic source-review archive
of committed allowlisted source files and its checksum. It is marked
NOT INSTALLABLE and deliberately contains neither plugin.json, .app.json,
nor mcp.json. The generated HTML and installed dependencies are not published.
The workflow has no deployment, provider, authentication, registration,
account, credential or release operation. It runs on the owner's main pushes
and leaves all native build/release workflows unchanged.

An actual public submission requires a separate reviewed supported remote MCP
declaration, verified live endpoint, authentication/OAuth metadata, read-only
permissions, and correct license/distribution rights. A separate account-bound
registered-app wrapper may be generated privately after same-account app
registration is independently verified. Never put its actual mapping,
authorization receipt, credentials, personal information or ZIP into this
public repository or its Actions artifacts. A source build is not a web/iPhone
registration, deployment or live provider test.

Official documentation: https://developers.openai.com/plugins/build/plugins
and https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/2026-01-26/apps.mdx .
The public submission route and existing-account private wrapper are distinct.

See docs/OWNER_LOCAL_PACKAGING.md for two separate owner-local offline helpers.
The primary web/iPhone/sidebar route is the actual eligible registered-app
wrapper with its hosted responsive MCP Apps resource and documented global
sidebar entrypoint. An install-first registered candidate requires that real
current app/profile, but waits for recipient OAuth after installation. The
direct fixed-HTTPS remote package is only the fallback and may be Desktop only. Both
are forbidden in CI, require explicitly approved external private receipts,
and never write account-bound output inside a Git worktree. The direct
helper distinguishes the authenticated-review stage from an install-first
candidate for a verified deployed profile (recipient OAuth pending), and
an explicit setup-pending candidate for the genuinely approved intended
CIMD profile (deployment and OAuth unverified). Neither pending stage is
proof of successful import, web/iPhone availability or connection. Public
Actions retains source only. No Store submission, private endpoint
disclosure, or live install is implied.

See SOURCE-PROVENANCE.md for applicable existing repository license, source
ownership and dependency review boundaries. Do not publish new source outside
those rights, or assume the native project's noncommercial license permits
commercial use.
