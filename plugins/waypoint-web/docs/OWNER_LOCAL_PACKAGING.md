# Owner-local private registered-app packaging (not public CI)

The public source-review artifact is deliberately noninstallable. An
already-registered private/workspace app may be packaged on an owner-controlled
local computer, after the actual canonical endpoint, same-account app reference,
OAuth read-only scope, existing package slug/version/description and exact text
skills have been independently verified and approved. This helper implements no
registration, OAuth, provider, network, upload, or deployment step. It cannot
establish the truth of an app identity by syntax alone.

The optional owner-local helper rejects CI environments, public-checkout
receipt/output locations, insecure permissions and symlinks. The actual
owner-reviewed registration receipt belongs in a regular owner-only file
outside the public checkout; nothing in this repository supplies a real
registration ID or an approved receipt. Keep the existing plugin identity,
and ensure the receipt explicitly records the verified registered app technical
ID, canonical HTTPS URL ending in the exact /mcp path (no credentials, query,
fragment or noncanonical port), UTC verification time, original package slug,
reviewed release version and description, same account/OAuth/read-only and metadata/skills
approval true, and exact SHA-256 for all reviewed skill/reference text.
Optional third-party app references are omitted from this minimal wrapper.

Create an owner-only external output directory and run the owner-local helper
with the already reviewed receipt and private output directory. It writes
only the private portable registered-app ZIP and checksum, never replacing
existing output. Members are exactly two manifests, seven non-executable
skill texts and the one referenced Reminders contract Markdown. Text source
hashes must match the owner-reviewed receipt. The remaining generic docs,
runtime code, UI source and build files are not included. Do not upload the
private receipt, ID, ZIP or account metadata to the public repository or its
Actions artifacts, and do not install a ZIP without verifying the supported
same-account web import/update flow. A public submission is a different process.

The helper is intentionally disconnected from public Actions; the public
workflow runs synthetic tests and builds only a source review archive.

## Direct portable ZIP, no Store submission

For direct owner-controlled distribution, a different portable package may
declare one **fixed verified HTTPS MCP** in root `mcp.json`, plus the root
`plugin.json` identity. Treat the resulting package as a **Desktop
candidate**: importing a bundled remote MCP can receive Desktop-only
classification even if the transport is HTTPS. A separate registered-app
reference is needed for the existing account/workspace web path; a
registered reference does not itself create the connection or guarantee
mobile availability. Verify actual surface/access in the intended account.
No Store review is initiated by either local builder.

The optional direct helper reuses the existing owner-only local path and
CI guards. It produces only these two manifests and a separate checksum,
with no native NOOP source/assets, compiled UI, third-party assets or
dependencies, skills, provider credential, registration mapping or
private backend. Server logic/UI and OAuth remain on the authorized
remote service. No real host, OAuth client ID, provider URL or account
value appears in this public source. Do not publish the owner-local
candidate with those connection details in public CI or Git while the
scope to disclose them is unapproved. A direct package is not a replacement
for the separately registered web/iPhone wrapper.

The owner must approve actual redistribution rights/metadata and verify the
canonical HTTPS /mcp endpoint, same-origin provider authorization/token URLs,
the provider's actual **CIMD plus PKCE S256** support, or separately verified
**protected, non-anonymous DCR** plus PKCE S256 as the fallback, and exact read-only base scope through
normal authorized client consent. The client object contains only its
verified mode; DCR additionally requires the actual registration URL, while
CIMD does not. The actual provider/client flow must prove protected DCR
works without anonymous/open registration; manifest syntax does not prove
ChatGPT can use that protected provider. No app or client ID belongs in this archive. Do not guess a
registration URL, turn on anonymous access, embed a static bearer, include
a client secret or claim support from manifest syntax. Current provider
compatibility is not proven here. No actual verified canonical
connection is provided by this source. Its fields stay in an owner-only
external file; the builder refuses placeholder endpoint domains, future or
older-than-90-day verification, extra fields, unreviewed source identity or
metadata, and mismatched receipt digest.

Required receipt fields (all actual owner-reviewed values, no sample IDs):
`existing_package_slug`, `version` (new explicit x.y.z),
`previous_version`, `mcp_url`, `authorization_url`, `token_url`,
`client_mode` (CIMD preferred, DCR only when explicitly authorized/verified),
`registration_url` (JSON null for CIMD, actual verified HTTPS endpoint for DCR),
`protected_dcr_registration_verified` (JSON null or false for CIMD; true only
after actual protected, non-anonymous provider/client registration proof for DCR),
`read_scope`, `verified_at_utc`
(YYYY-MM-DDTHH:MM:SSZ), and JSON true only after actual review for
`endpoint_read_oauth_verified`, `pkce_s256_verified`, `actual_client_mode_verified`,
`desktop_only_may_apply_acknowledged`,
`metadata_and_distribution_approved`. Use the same account-approved
package identity and a reviewed higher version where updating an existing
listing; do not inadvertently replace the web wrapper with a Desktop-only
package.

After the actual owner review, in a private local environment outside all
Git worktrees (owner-only receipt and output directory), calculate a binding
digest with:

```sh
python3 scripts/direct_remote_package.py --reviewed-receipt "$PRIVATE_RECEIPT" --review-hash
```

Add the digest as `reviewed_fields_sha256`; this binds metadata but does not
prove access or registration. Reverify on endpoint/client/scope/version
changes. Build only when all gates are met:

```sh
python3 scripts/direct_remote_package.py --reviewed-receipt "$PRIVATE_RECEIPT" --private-output-dir "$PRIVATE_OUTPUT_DIR"
```

Output is a private `waypoint-direct-remote-DESKTOP-CANDIDATE.zip` and
checksum; share only with approved recipients. Follow supported direct
import/install and real harmless read checks. The actual canonical endpoint
and provider/client configuration are a separate deployment/connection
gate; no real archive, install or registration is claimed here.
Public Actions still publishes only the noninstallable source artifact.

Official references: [Package your plugin](https://developers.openai.com/plugins/build/plugins),
[Desktop-only and registered app references](https://learn.chatgpt.com/docs/enterprise/plugin-management).
