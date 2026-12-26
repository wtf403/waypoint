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
