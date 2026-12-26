# Owner-local private registered-app packaging (not public CI)

The public source-review artifact is deliberately noninstallable. **The primary
web/iPhone/sidebar route is a genuine eligible registered remote MCP app**,
not a bundled direct MCP fallback. For the existing authenticated-review
stage, an already-registered private/workspace app may be packaged on an owner-controlled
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

## Primary web/iPhone registered install candidate; recipient OAuth later

A genuine existing registered-app reference may be wrapped **before the
recipient's OAuth consent**. The plugin includes root `plugin.json`, the
actual account/workspace registration mapping in `.app.json` (required),
seven reviewed skill texts and the referenced Reminders contract. The
changing UI remains a hosted MCP resource: this wrapper does not bundle the
UI, a local executable or an arbitrary iframe. The owner must verify the
actual eligible registered remote app's canonical HTTPS /mcp and resource,
documented native global sidebar entrypoint, responsive mobile resource
contract and declared read-only authority before preparing the candidate.
The registration/profile review is not proof that the recipient has installed,
signed in, or can see the sidebar on iPhone. A real host/surface check remains
a separate post-install step.

Use an exact private install-stage receipt, separate from the
authenticated-review receipt above. Retain its actual technical registered
app ID and registered MCP URL, UTC review timestamp, existing package slug,
reviewed version/description, exact eight text hashes, `same_account_verified`,
`package_metadata_approved` and `skills_approved`. Omit
`oauth_connection_verified` and `read_only_scope_verified` entirely.
Add `review_stage` exactly `registered-web-install-auth-pending`, and the
following JSON true fields only after the corresponding real evidence is
verified:

- `current_registered_app_identity_verified`: an actual current technical
  app reference in the intended account/workspace, not a guessed ID, old
  deleted mapping, or public directory identifier.
- `registered_remote_resource_metadata_reviewed`: actual deployed remote
  /mcp and matching registered resource profile; not a planned URL.
- `eligible_web_ios_app_profile_reviewed`: real eligible registered app
  profile, not a Desktop-only catalog entry. This does not replace actual
  installed-surface verification.
- `native_global_sidebar_entrypoint_reviewed` and
  `responsive_mobile_resource_contract_reviewed`: the registered app's
  actual supported MCP Apps UI resource and documented global sidebar
  entrypoint, including responsive mobile behavior (not a simulated host
  control). See [Plugin extensions](https://developers.openai.com/plugins/build/extensions)
  and [ChatGPT UI](https://developers.openai.com/plugins/build/chatgpt-ui).
- `declared_read_scope_contract_reviewed`: actual declared authority and
  reviewed server contract, not recipient authentication or proof of a
  successful private read.
- `private_artifact_audience_approved`: exact authorized recipient/account
  or workspace audience and rights.
- `recipient_oauth_pending`: per-recipient consent and authenticated use
  remain unverified, to be completed after supported installation.

All actual account-specific values stay in an owner-only external receipt
and output directory; never place them in the public repository, public
Actions variables/artifacts or logs. There is no setup-only registered
mapping: an actual eligible app identity and remote resource profile are
required. No new registration is performed by this builder, and a
registered mapping does not transfer permission between unrelated accounts.
The pending review expires after 90 days and a changed app/profile/manifest
or skill set requires a new review.

Calculate the digest, add it as `reviewed_fields_sha256` to the exact receipt,
then build locally:

```sh
python3 scripts/owner_local_package.py --install-candidate --reviewed-receipt "$PRIVATE_RECEIPT" --review-hash
python3 scripts/owner_local_package.py --install-candidate --reviewed-receipt "$PRIVATE_RECEIPT" --private-output-dir "$PRIVATE_OUTPUT_DIR"
```

The digest binds the exact reviewed receipt and exact deterministic ZIP bytes.
The output is `waypoint-owner-local-WEB-INSTALL-CANDIDATE-AUTH-PENDING.zip`
and checksum. The manifest description explicitly marks pending recipient
OAuth. It contains no `mcp.json`, direct endpoint credential or UI runtime.
Use the supported same-account import and verify the registered listing,
then let the recipient sign in personally and verify actual read access,
disconnect/retirement, sidebar behavior and iPhone/web availability.
Only then use the distinct authenticated-review receipt. There is no
automatic promotion or proof of actual installation here.

## Direct portable ZIP fallback, no Store submission

As a fallback for direct owner-controlled Desktop/Codex distribution, a different portable package may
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

For the existing **authenticated-review** stage (no pending flag), the owner
must approve actual redistribution rights/metadata and verify the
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
changes. Build the authenticated-review candidate only when all of those gates are met:

```sh
python3 scripts/direct_remote_package.py --reviewed-receipt "$PRIVATE_RECEIPT" --private-output-dir "$PRIVATE_OUTPUT_DIR"
```

Output is a private `waypoint-direct-remote-DESKTOP-CANDIDATE.zip` and
checksum; share only with approved recipients. Follow supported direct
import/install and real harmless read checks. The actual canonical endpoint
and provider/client configuration are a separate deployment/connection
gate; no real archive, install or registration is claimed here.
Public Actions still publishes only the noninstallable source artifact.

## Install first; OAuth sign-in after installation

A private direct ZIP can describe the intended remote OAuth connection before
a recipient has signed in. Do not change `auth.type` to `none`, request broad
scopes, include credentials, or misrepresent a server as deployed to get past
an import. Importing the manifest and connecting the recipient account are
separate stages; a host may scan the server before it accepts the import.
Desktop-only classification can still apply, and native web/iPhone
availability is not established by import.

The existing authenticated-review receipt and command above remain unchanged.
Use one of two explicit **owner-local pending stages** instead:

| Receipt stage | Required evidence before ZIP preparation | Not yet proven |
| --- | --- | --- |
| `install-auth-pending` | Actual deployed canonical protected /mcp challenge, matching resource/issuer metadata, real supported OAuth client profile (CIMD preferred; actual protected DCR only), S256 and read-scope contract review, approved identity/audience/rights | Recipient consent, authenticated tool use and host surface availability |
| `setup-pending` | Exact genuine owner-approved **planned** fixed canonical /mcp and same-origin OAuth profile, intended supported CIMD + S256 design and narrow read-scope contract, approved identity/audience/rights | Provider deployment, actual discovery and connectivity, acceptance by the host, recipient consent, authenticated read |

The setup-pending stage deliberately supports CIMD only. A protected DCR
fallback requires actual reviewed protected provider/host registration support;
do not attest protected registration for a provider that is not configured.
An intended endpoint/profile is owner-supplied review information, never a
guessed host or placeholder. The setup-pending artifact uses the same
documented direct portable manifest structure, but its package description and
filename explicitly state that setup is pending. It is not an assertion that
the current canonical endpoint is enabled, will pass the import scan or can
sign in. A recipient may still need to wait for the supported provider profile
before importing or connecting.

Both pending receipt schemas keep the identity/version/endpoint/scope fields,
the DCR field, `verified_at_utc` (time of **that stage's review**),
`desktop_only_may_apply_acknowledged` and
`metadata_and_distribution_approved` from the authenticated-review receipt.
Remove exactly the three actual-authentication proof fields
`endpoint_read_oauth_verified`, `pkce_s256_verified`,
`actual_client_mode_verified`; do not mark them true or include them.
Add the exact `review_stage` string from the table and the following
stage-specific booleans only after the required actual evidence is reviewed:

- `install-auth-pending`: `endpoint_challenge_and_resource_metadata_verified`,
  `deployed_oauth_provider_profile_reviewed`, `pkce_s256_profile_reviewed`,
  `declared_read_scope_contract_reviewed`, `recipient_oauth_pending`.
- `setup-pending`: `planned_canonical_https_profile_owner_approved`,
  `intended_cimd_pkce_s256_profile_reviewed`,
  `intended_read_scope_contract_reviewed`, `provider_setup_pending`,
  `recipient_oauth_pending`.

Each listed boolean must be JSON true. For setup-pending, both DCR fields
remain null/false as in the CIMD receipt. The exact reviewed intended profile
is not an assertion about actual OAuth capability; the declared read scope
does not prove the server's permissions. Extra fields, stale review, unknown
client modes and fixture/placeholder domains remain forbidden. The receipt
and output stay owner-only outside every Git checkout.

Set the stage option for **both** the review digest and the subsequent build:

```sh
# Actual deployed profile, recipient OAuth still pending
python3 scripts/direct_remote_package.py --install-candidate --reviewed-receipt "$PRIVATE_RECEIPT" --review-hash
# OR intended owner-approved CIMD profile, setup and OAuth both pending
python3 scripts/direct_remote_package.py --setup-pending --reviewed-receipt "$PRIVATE_RECEIPT" --review-hash
```

Insert the resulting `reviewed_fields_sha256` into the exact reviewed receipt.
In a pending stage this binds both the exact receipt and the exact deterministic
ZIP bytes. It does not prove deployment or connection. Then run only the
matching build command:

```sh
python3 scripts/direct_remote_package.py --install-candidate --reviewed-receipt "$PRIVATE_RECEIPT" --private-output-dir "$PRIVATE_OUTPUT_DIR"
# OR
python3 scripts/direct_remote_package.py --setup-pending --reviewed-receipt "$PRIVATE_RECEIPT" --private-output-dir "$PRIVATE_OUTPUT_DIR"
```

The output is respectively `waypoint-direct-remote-INSTALL-CANDIDATE-AUTH-PENDING.zip`
or `waypoint-direct-remote-INSTALL-CANDIDATE-SETUP-PENDING.zip`, plus checksum.
There is no automatic promotion to authenticated release. After the real
supported import, users consent in their own account and the owner verifies
actual provider/client behavior, authenticated least-privilege tool use,
retirement/disconnect and intended host surfaces; only then prepare the
separate authenticated-review receipt and candidate. Do not convert a
pending-stage attestation into a claim of actual successful authentication.

Public Actions MUST continue to emit the noninstallable source review only.
Public repository artifacts are not a private installer delivery boundary;
do not introduce secret-backed installer jobs in this public repository.
Actual private candidate distribution requires an approved owner-local
destination (or a separately authorized private artifact boundary, not
provided here). There is no actual profile, receipt, candidate, upload or
sign-in in this public source.

Official references: [Package your plugin](https://developers.openai.com/plugins/build/plugins),
[Remote OAuth manifest fields](https://developers.openai.com/plugins/deploy/submission),
[Desktop-only and registered app references](https://learn.chatgpt.com/docs/enterprise/plugin-management).
