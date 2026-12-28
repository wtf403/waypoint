# Standalone web host — optional source-only review module

This recipe reproduces the separately reviewed **owner-disconnected** shell
and the **fictional** dashboard example against the exact 54 UI source files
from private base private-source-review-required plus the frozen combined dashboard/demo source overlay
(its SHA is recorded in reviewed-inputs.json). It deliberately does not start a listener, use browser or
account sessions, access providers, change application registration, mount
local progress, provision credentials, update ingress, or deploy.

The canonical React App and Apps SDK style remain the source for the owner
build. A browser-only alias replaces its host with the inert read-only
transport; Vite explicitly removes optional provider UI. Current local
progress fallback is included only as dormant UI. The demo uses a separate
fictional App, synthetic fixture source and an iframe wrapper without
same-origin access. Serve the demo only on an independently reviewed host
with the reviewed matching no-store/no-referrer/CSP connect-src none headers.
demo-shell.html is a small source template, not a generated demo artifact.
The generated inner HTML is inserted at exactly one placeholder. The V3 mock
returns private list data only in its fictional SDK result metadata envelope;
status-only structured content and the malformed negative route are intentional.
Direct owner theme follows system appearance; the separate fictional host
propagates its explicit/system mock theme without contacting any provider.
Calendar, Goals, Memory and Learning project one typed fictional local
source per tab into Home and detail; additions affect only the example.
The Learning overlay is applied to the disposable demo tree only.
The owner and constrained MCP builds never receive these fixture modules.

From a clean private checkout, with the **reviewed** Node 26.7.0 and npm
11.19.0 (the toolchain of the byte-for-byte Mac review) and an already
populated npm *package cache*:

    python3 -B plugin/web/standalone-host/test_build.py
    python3 -B plugin/web/standalone-host/build.py --review-only \
      --npm-cache /path/to/prepopulated-npm-cache \
      --output /path/outside/checkout/new-private-review-dir

The command takes fixed source inputs from this checkout and checks each
hash in reviewed-inputs.json first. It installs the pinned UI lockfile
offline into disposable scratch, does not run package lifecycle scripts or
read user npm configuration, typechecks, builds separate owner/demo trees,
and verifies exact expected whole-HTML digests and demo inline script digest.
The output directory must not exist and must be outside the checkout. The
owner HTML stays within 524288 bytes; the distinct demo stays within 1 MiB.
Neither artifact is copied to plugin/app/ or included in the four-member
plugin package, or consumed by the normal service/deploy workflow. Output
policy explicitly leaves local progress and all real access off; the receipt
expressly is **not** activation authority. No generated HTML or dependency
cache is tracked. New UI, SDK, fixture or toolchain changes require a fresh
source/artifact review; do not relax the exact pins to make a build pass.

The root route and real signed-in owner integration require a separately
reviewed current auth baseline and explicit release approval. This optional
module neither changes nor includes auth/issuer/ingress/runtime source.
Existing delivery-ledger and current auth-release drift remain independent
production blockers.

## Parked public-owner no-example overlay

`owner-disconnected-overlay.patch` and its exact pre/post source manifest
`owner-disconnected-overlay.json` are a **review-only** proposed public owner
surface. They reuse the actual Desktop's previously reviewed Calendar,
Health and Learning no-example transformation, plus a concise visible,
noninteractive notice in the owner's existing status element:
“Disconnected preview · Sign-in unavailable”. The real per-view status
remains available to screen readers. This is not an authentication action,
session, connection, provider request, demo link or new CTA.

The overlay is deliberately not wired into the current reproducibility recipe.
Before any new owner HTML is qualified, independently verify its overlay hash,
exact six source before/after hashes and unchanged remaining 48 reviewed UI
source pins. Apply the exact zero-context overlay with `git apply --unidiff-zero`
only after those preimage checks in a fresh disposable **owner** tree after the
existing saved-progress patch, then freshly pin the separately reviewed owner artifact
and policy. Preserve the existing 54 source pins, fictional iframe and all
demo bytes, MCP package, Desktop source and existing immutable installer.
Never apply the overlay to the canonical UI checkout or another build profile,
or relax the original artifact checks. The previous strict recipe and its
existing deployed owner bytes stay unchanged.

Actual owner-first-party UI acceptance after a separately qualified build:
all seven tabs and stable navigation at desktop and 390px widths, visible
notice and per-tab empty/disconnected state, no sample controls or sample
record sentinels in owner HTML, no external assets, provider calls, writes or
sign-in action; demo remains separately labeled and populated byte-identical.
A genuine owner login CTA requires independent current owner-route/session
binding and normal authorization review before it can promise connection.

### Explicit owner-only candidate preparation (separate review gate)

`build_owner_overlay.py` is the isolated recipe to prepare only that parked
owner overlay for visual acceptance, after separate exact source review and
authorization to build on the reviewed Mac. It is not invoked by ordinary
CI, the strict historical standalone recipe, Desktop or MCP packaging.
It refuses a dirty or different reviewed commit and less than 4.5 GiB of
fresh system TMP headroom. Use the already populated authorized npm cache,
exact locked Node 26.7.0/npm 11.19.0, no network, lifecycle scripts, runtime
credentials, account or provider connections. All disposable sources and
dependency/build files are inside that invocation's temporary lease.

After the separate build decision, run only on the authorized Mac, with the
independently approved exact source commit and a fresh canonical system TMP
output path:

    python3 -B plugin/web/standalone-host/build_owner_overlay.py --review-only \
      --reviewed-commit <exact-approved-40-character-commit> \
      --npm-cache <authorized-prepopulated-npm-cache> \
      --output <fresh-canonical-system-TMP-directory>

The script checks the eight exact previous host/recipe/overlay inputs and all
54 pinned canonical UI files, then checks the seven postimage changes
(six owner overlay sources plus the existing saved-progress Habits source).
It does not build the demo or stable Desktop shell, change active app source
or descriptor, or edit the original expected artifact pins. It emits only
`owner-overlay-REVIEW-ONLY.html` and a separate
`OWNER-OVERLAY-CANDIDATE-RECEIPT.json` after required owner HTML constraints
pass. The receipt lists the actual new owner byte count/SHA-256 and the
prospective owner-only policy SHA-256 derived from those bytes and the
unchanged exact demo/inner-script pins. Those values cannot be known or
approved before the build; it writes no deployable policy and explicitly
marks visual acceptance, pin refresh, access and deployment false.

Next qualification: open that candidate through an isolated authorized
browser preview, verify actual 390px and desktop views including status,
all seven tabs and disconnected behavior, no sample controls/data or
credential action; independently verify the exact retained demo,
desktop/MCP artifacts and existing public owner SHA remain unchanged.
Only after actual review may a distinct release candidate repin the
new owner/policy hashes and preserve the old demo pins, with a separately
approved rollout. Do not substitute this recipe or receipt for those steps.
