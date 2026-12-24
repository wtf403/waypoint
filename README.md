# Waypoint

Private app source for Waypoint, including the integrated Memory tab. This local review branch proposes the graphical Today/Goals design on top of the exact reviewed UI and SVG icon. It is not yet selected, published, deployed, or connected to a new data source.

## Provenance

Imported from the private shared-host release [sidebar-apps v0.1.5](https://github.com/wtf403/sidebar-apps/releases/tag/v0.1.5), commit `8bdec7645d58aa0084a188955e9355521ab4ea14`.

- `app/index.html` is derived from upstream `apps/life-os/index.html` (base SHA256 `85218b9ad0c8cc2458754fb2cdc12eb2791a938c92e05924e35b9d7cd8d36ce6`); candidate SHA256 `9f4e4916d82a8160eccee991587eebd70b62700e8d95e5ca7fdaa83cff7cfa74`. The 12-area design is inspired by the public [Blanc.Note post of 6 January 2026](https://t.me/callmeblanc/233). No author image or personal rating is copied.
- `app/icon.svg` matches upstream `apps/life-os/icon.svg` (SHA256 `73c8e44f9c722bf913ecb63e7ebbafb5f5273c5c6926c98d2665bded284f50a7`).
- `app.json` keeps the exact app identity but updates the resource URI and HTML hash for this unselected review candidate. The former standalone Mem0 UI is not included.

## Shared hosting contract

The existing shared host is responsible for private owner authentication, fixed route registration, HTML digest verification, MCP resource serving, and the reviewed pinned Python SDK/runtime. This repo is app-only: it does not run a new HTTP/SSH service, hold credentials, supply an account, expose an endpoint, or deploy itself.

- Route: `/life-os/mcp`; server identity `life-os-preview`, current shared-host version `0.1.6`; proposed `0.1.7` only after independent integration approval.
- Global app tool: `life_os.open`, title Waypoint, resource `ui://life-os-preview/today-v0.1.7` (proposed cache-busting key; shared host mapping not updated by this branch). Its global entrypoint and read-only annotation are defined by the shared host.
- App-only `life_os.read`: exact view parameter in today/goals/tasks/calendar, returns disconnected state for that view. No owner store is connected.
- App-only `memory.metadata_list`: no parameters, returns `{"state":"disconnected"}`. There is no observer credential, transport, actual memory content, or mutation capability.
- Resource MIME `text/html;profile=mcp-app`, no external connect/resource/frame domains. Preserve the global tool and server identity. A breaking UI change requires a newly versioned resource URI and matching host registry update.
- Shared server.py SHA256 `3778a16a6fd2be4c9c56afe81245dc265da859439b560237fb42ef8817a66a5e`; its Linux CPython 3.12 hashed wheel lock SHA256 `40abd81b23ac3b40625f90b109ecbd1beb52c1b8681f1a21d4296ab7caea6827` at the cited commit. Dependencies stay in the shared hosting project.

The actual private Mem0 gateway, direct MCP, observer candidate, stored data and credentials remain separate and untouched. Integrating an authorized real read-only observer is a distinct future decision. No source here implies account enrollment or data access.

## Package source

`SHA256SUMS` covers the three exact app source/descriptor files. The review branch proposes the shared private tag-release recipe: a fresh owner-created, non-forced exact version tag on approved main triggers deterministic packaging of four exact committed members, including the checksum manifest. The package receipt binds the source version, commit and member/archive digests. The workflow verifies the private repository and exact tag, creates a private draft once, validates its two uploaded assets by exact ID and digest, and then publishes only that release. No tag or publication is created by merging source. An ambiguous or failed release leaves the draft for owner review. No app execution, dependency install, external publication or US2 deployment occurs.

The former manual packaging workflow is retired in this review branch. `package.py` is retained solely as a local historical source-package helper; the release workflow instead uses `.github/scripts/package_app_source.py` and its separate exact-ID publication helper. The shared host must separately review, pin and import the verified source release before any deployment.

## Visual review candidate
Today adds a blank seven-day habit heatmap with optional clearly labelled illustrative examples; Goals adds a twelve-domain radial wheel. Personal self-ratings begin unfilled, can be edited only in the current UI view, are never saved or sent to any backend, and clear on teardown. Existing Memory, Goals, Tasks, and Calendar read-only tool contracts are unchanged. The visual proposal is not a live data source or an authorization; no user data was used.
