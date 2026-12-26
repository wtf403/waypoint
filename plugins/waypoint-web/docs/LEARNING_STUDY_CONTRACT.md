# Learning client: study plan and recorded progress

The standalone Learning client defaults to a disconnected library.
Its explicitly chosen fictional-folder example and local drafts do not
configure a provider, persist progress or make external requests.

## Local draft

Only an explicit user action opens a draft. The user provides a topic, outcome,
15–240 available minutes and optionally a title and simple HTTPS material link.
The deterministic outline splits the entered budget 40% review / 40% practice /
remaining understanding check. All durations are estimates. These are generic
study steps, not course content or verified enrolment, generated assessments or
calendar appointments. User-entered material metadata is displayed as text
(title, hostname) without link navigation, fetching or uploading. A checked
step is only a temporary self-reported checklist; it is never promoted to
verified course progress. Drafts and example data stay in component memory, do
not persist, and clear on tab/visibility change, teardown, or explicit clear.

## Future selected-account snapshot

Keep the existing v1 library read contract for already-authorized folders and
items. Its absence of plan data is shown as unavailable, not zero progress.
Version 2 adds precisely one plans field to existing readiness metadata and
library records. The app must receive it only from an authenticated,
owner-scoped, user-selected learning library, not from arbitrary host input or
model text. This client does not configure or authorize such a transport. No provider app/tool
identifier is guessed, and this client schema does not authenticate or grant
anything.

Each plan contains a stable opaque ID, selected folder ID (wire key folderId),
topic, explicit target outcome, revision, and up to 40 steps; at most 100 plans
and 500 total steps. Each step has a stable ID, recorded title, estimated
minutes (integer 1–1440 or null), exact recorded progress state
(not_started, in_progress, completed, unknown) and same-folder resource
IDs; at most 20 resource IDs per step. Reject duplicates, missing/cross-folder
refs, unrecognized fields and malformed state. Version 2 resource locators are
plain HTTPS display metadata without credentials, query or fragment; the
provider must sanitize URL paths and must never send private or capability URLs.

The recorded plan view gives a completion percentage/progress indicator only
if every step has a known state. If progress is partially unknown, show count
recorded complete and how many are not recorded. Empty plans have no
percentage. Recorded views are read-only. No write method, confirmation flow,
calendar booking or external transfer is introduced; later writes require a
specific separate provider authorization and explicit user confirmation.

Future integration needs an authorized host to prove account/resource scope,
read consent/provenance, response correspondence and expiry, with strict
response decoding, cancellation on tab switch/teardown/account change, and
fresh authorized snapshots. Version 2 does not enable the currently
disconnected host. The client does not grant provider access.

## Offline test

- bun test tests/learning-study.test.ts: synthetic v1/v2, exact graph boundary,
  unknown-state projection, resource validation, budget/checklist plan, SSR.
- Use existing pinned dependency lock for strict TypeScript and self-contained
  Vite/inline build; no network or lifecycle installs required where cached.
- Browser acceptance should use a disposable sandboxed profile, fictional local host,
  network disabled and no signed-in user state; verify local draft/checklist,
  tab-reset behavior and responsive layout. Do not treat those checks as a live
  provider or account acceptance.

All fixtures are fictional. These tests do not establish an actual provider
connection, web/iPhone install, deployed release, persisted progress, or genuine
end-user completion.
