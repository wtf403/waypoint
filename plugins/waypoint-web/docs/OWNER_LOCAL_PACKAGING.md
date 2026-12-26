# Owner-local native Connect-only wrapper — no public installer artifacts

The only Waypoint installer builder in this public source-review subtree is
the native-compatible registered **Connect-only** wrapper, intended for an
actual current eligible ChatGPT web/iPhone/sidebar app. Recipient OAuth occurs
after installation. The hosted provider must already be genuinely configured;
setup-pending, a deleted/unavailable required app, unknown web/mobile
availability or unverified Connect action do not qualify. Do not substitute
a direct MCP archive, a desktop-only package or a previously deleted mapping.

The existing public NOOP fork source-review workflow validates source and
fictional contracts and retains only its clearly NONINSTALLABLE source ZIP.
It must never receive a current private app reference, credential, private
receipt, actual endpoint configuration, approved owner-private icon or
installer output. No Store submission, backend publication, new repository,
provider configuration, OAuth call, App/Device data or native app change.

## Current real private owner review

Use the supported ChatGPT web app registration interface for the intended
account/workspace. Review actual current nondeleted technical app reference,
actual Web/iPhone availability and required app access, the actual configured
Connect action/provider and canonical HTTPS /mcp route/resource, exact
read-only scope and official global sidebar responsive MCP UI resource. This
is a creator/owner/app contract review, not evidence that a recipient has
signed in. The host may still classify or install it differently; verify both
actual surfaces later. Do not use an unrelated existing app ID, a guessed
reference, a broad/persistent/write scope or a fallback direct connection.

Prepare a private owner receipt outside *all* Git worktrees, regular owner-only
file within an owner-only external directory. The exact new native-format
review JSON fields are:

- `app_id`: actual verified current technical app ID; `plugin_` prefix can be
  normalized, no guessed or listing ID. `endpoint` and `resource`: exact same
  reviewed public canonical HTTPS `/mcp` URL, no userinfo/query/port/fragment.
- `slug` precisely `waypoint`, `version` reviewed semantic package version,
  `repository` precisely `wtf403/waypoint`, `reviewed_at_utc` real UTC
  timestamp within 90 days, `package_format` `registered-web-connect-v1`,
  `profile_state` `configured`, `distribution_scope` `authorized-recipients`,
  `recipient_authentication_state` `pending`, `user_oauth_consent_verified`
  strict JSON `false`. No prior recipient OAuth claim.
- `sidebar_resource_uri` actual reviewed hosted UI resource URI,
  `sidebar_tool_name` exactly `life_os.open`, `sidebar_entrypoint` `global`.
  `scopes` exact single canonical read-only
  `["waypoint.canonical.read"]` verified by the current app contract. The
  separate shared legacy read scope or any other scope is forbidden here;
  matching the name alone cannot prove authorization. `icon_sha256` exact owner-approved
  private original icon bytes.
- Strict JSON `true` only after independent actual review of each named fact:
  `app_registration_current_verified`, `required_app_access_reviewed`,
  `web_mobile_app_availability_reviewed`, `connect_action_available_reviewed`,
  `provider_profile_reviewed`, `global_sidebar_contract_reviewed`,
  `responsive_resource_reviewed`, `artifact_audience_reviewed`,
  `recipient_distribution_authorized`, `same_account_verified`,
  `package_metadata_approved`, `icon_rights_confirmed`,
  `read_only_scope_reviewed`, `owner_approved_private_archive`.
- `reviewed_fields_sha256` is generated only by the owner-local review-hash
  operation after the above review. It binds all exact fields and SHA256 of
  each of the four rendered members. A digest is not proof of a valid account,
  provider authorization, app rights or host eligibility.

The existing `global_sidebar_contract_reviewed` fact requires the creator to
verify the actual hosted tool catalog declares exactly one Waypoint homepage
opener, `life_os.open`, with `_meta["ui"].resourceUri` matching the registered
MCP Apps UI resource and `_meta["openai/ui"].entrypoints` containing global.
The opener must successfully accept exactly empty object arguments and load
its real read-only fullscreen resource. App-only tool visibility is supported;
no model-visible action or thread/file entrypoint substitutes for global.
Review this with the actual creator-approved scoped connection. A faithful
source-protocol fixture can corroborate the contract, but cannot substitute
for actual registered app eligibility and current hosted catalog review. This
does not require or prove a particular recipient's install or sign-in. Use the registered app logo matching the reviewed package art;
the host uses that logo for a hosted app without a specific tool icon. No
large icon payload or external icon URL added to the tool metadata.

Official references:
- https://developers.openai.com/plugins/build/extensions
- https://github.com/openai/mcp-extensions/blob/main/docs/spec.md

No `oauth_connection_verified` or recipient logged-in attestation is required
before import. The actual current provider/access/read-only contract must be
reviewed, not a fictional profile. Old two/ten-member reviews, old digest,
legacy direct or already-authenticated receipt shape are not accepted.

## Icon and exact archive format

This public source subtree deliberately contains no native NOOP art, third-
party brand assets or actual owner-private icon. Provide the existing
rights-cleared owner-approved original Waypoint icon as a **private** external
square PNG, owner-only regular file in an owner-only directory, not a tracked
asset. Preserve the exact approved bytes; no redesign or native app icon
change. The helper checks the approved SHA, bounded 8-bit noninterlaced
RGB/RGBA square pixel stream (48–1024 px), chunk CRC and excludes text/private
metadata. If the icon has unsupported ancillary/private metadata, obtain an
approved clean lossless PNG export and review its new exact digest before
packaging. Do not assume rights to upstream native artwork, redistribute
protected content or put the owner's image into public source.

Run on the owner-controlled checkout of the existing public repository only,
with genuine receipt and icon supplied in a protected external directory.
The builder refuses CI, wrong Git remote, symlinks, insecure owner inputs,
paths inside any Git worktree, and replacement of existing output.

```
python3 scripts/owner_local_package.py --reviewed-receipt "$OWNER_REVIEW" --approved-icon "$OWNER_ICON" --review-hash
```

Review the digest and include it in the owner-private receipt as
`reviewed_fields_sha256` before building. Create an owner-only external
output directory and run:

```
python3 scripts/owner_local_package.py --reviewed-receipt "$OWNER_REVIEW" --approved-icon "$OWNER_ICON" --private-output-dir "$OWNER_OUTPUT"
```

The resulting private `waypoint-owner-local-WEB-APP-INSTALL-CANDIDATE-CONNECT-PENDING.zip`
and checksum contain exactly root `plugin.json` (portable Agent Plugins),
root `.app.json` (one required existing actual registered app mapping),
`.codex-plugin/plugin.json` (matching native compatibility overlay), and
`assets/icon.png` (the exact approved icon). There is no `mcp.json`, local
process, embedded skills, lifecycle hook, executable, credential, native
code, UI bundle, backend or OAuth settings in this ZIP. The reviewed hosted
app and its responsive UI/global sidebar provide the actual functionality.
The separate client and skill source documents remain public source review
material, not embedded in this thin Connect-only wrapper. Both manifests
share the same identity/version/presentation and relative app/icon path;
`logo` and `composerIcon` both point to `./assets/icon.png`, as supported
by the documented package presentation fields. Preserve the exact same
rights-approved image in both, not a second generic asset.
See https://developers.openai.com/plugins/deploy/submission#icons.

Do not upload the private receipt, icon, registered reference or ZIP to
public GitHub or Actions. Distribute only to explicitly reviewed authorized
recipients via an approved private channel. Actual recipient installs/imports
through supported ChatGPT web interface then Connect/signs in and consents.
Verify actual web installed classification, same-account iPhone global sidebar,
responsive view and harmless permitted read separately; no claim from bytes
or schema alone. No public submission. Direct URL-only imports and desktop
local packages are not the target and no direct/archive fallback CLI remains
in this source scaffold. Do not replace a missing required app with a fake ID.
