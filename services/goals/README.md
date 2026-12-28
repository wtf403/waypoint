# Waypoint Goals (private source-only)

This is a dedicated owner-authored goal/milestone store, not a Ghost/other-provider integration and not inferred from Habits, Reminders, Calendar, Memory or Health. It does not import any personal data, mint grants, register tools/routes, or alter the currently disconnected UI. No default filesystem path, service startup or deployment. Keep these files in the **private services repository** only; do not migrate them into the native app or public fork.

## Existing read contract

The legacy `GoalsReader` is a source-only writer-store fixture/composition, not a safe production read-only mount: `GoalsStore` can create a missing file and opens writable connections. Do not instantiate the writer for a read-only mount or expose it through the generic `life_os.read(view='goals')`; that tool remains disconnected. The separate existing-only adapter `bind_existing_goals_readonly` is default-off and can read only after an independently reviewed actual read-only file/parent view, dedicated owner partition, current selected owner-browser `goals.read` authority and protected receiver/gateway are established (see [READONLY-REVIEW.md](READONLY-REVIEW.md)). No database creation, migration, writer instantiation or provider connection on read; only existing read projection methods are reused. Its version 2 projection is the same exact existing `plugin/web/apps-sdk-ui/src/contracts.ts` and `goals-contract.ts` read schema:

```json
{"status":"ready","schemaVersion":2,"view":"goals","day":"2027-01-01","timeZone":"UTC","data":{"items":[],"truncated":false}}
```

`day` and `timeZone` reflect the explicit operator-configured timezone, not a widget's clock. Real empty is different from disconnected/unavailable. Every goal's status is `active`. Goal and milestone IDs are positive numeric values within JavaScript exact integer range, generated server-side and always resolved inside the verified owner's partition. The service never sends owner/session IDs, mutations' versions, private confirmation tokens, or receipts in the existing read projection. Goals order by target civil date, undated last. Each milestone list prioritizes the first incomplete step by creation order, then completed steps. Done, total and percentage derive from persisted actual milestone states, including those omitted from the bounded view. A non-empty pending set always includes `nextId` in its shown milestone rows. Maximum 30 shown goals, 30 shown milestones per goal, each shown row complete; `truncated` also marks an early whole-goal cutoff to keep the escaped JSON envelope under 240 KiB. Home and detailed Goals derive counts and milestone progress from the same bounded decoded snapshot; details explicitly label shown/filtered counts rather than infer an omitted total. Actual zero goals in a ready snapshot is distinct from disconnected or unavailable. `canComplete` is always false because current app is read-only and write tools are not mounted.

## Authority and write contract (not enabled or exposed)

Proposed separate `goals.read` and `goals.write` scopes and exact audience `waypoint-goals-private-v1` are **not registered**. Neither `waypoint.mcp.read`, Apple widget read, Reminders consent nor possession of a goal ID grants this authority. `VerifiedGoalsContext` is a server-internal object, never created from tool input, client claims, passed-through headers, a supplied owner ID or email. A real gateway must separately verify issuer, active exact owner/session, audience, expiry, scope and request binding. The short-lived context admits only the exact scope set and exact known transport. The store does not itself issue or validate cryptographic tokens; do not mount directly. The parked existing-only read binding currently permits only an independently verified explicit first-party owner-browser selection and exact `goals.read`. A general MCP bearer, selected app tab, restored UI, or generic `life_os.read` invocation is not that authority. Any future app-private MCP read requires separately reviewed exact registered client/session/owner and app-origin proof; no bearer scope is enabled here. Any management/read-version/proposal must be an explicit first-party owner-browser action. Commit must be a distinct normal first-party owner confirmation with server-verified CSRF, session, request binding, exact action and user intent. No raw cookie-only, model-generated “confirmed” boolean or auth bypass. No automatic write, no sync from other providers.

- `edit_version(ctx, goal_id)` returns only the exact goal ID and current aggregate version in the first-party management path. The existing plugin read schema intentionally cannot include a version; this is a separate future write UI/API contract.
- `prepare(ctx, action, payload, request_id)` validates exact fields, checks ownership/version and caps, constructs short-lived intent with digest and nonce hash; **no goal or milestone changes**. Its intent is bound to owner, session, exact normalized action/payload and request ID; same-request re-prepare replaces nonce. Return nonce/preview only to the verified private first-party confirmation UI, never model, plugin tool transcripts, URL/query, logs, storage outside this service, or analytics. Maximum lifetime 5 minutes and no longer than authorizing context. No write via direct MCP tool.
- `commit(ctx, action, payload, request_id, confirmation)` rechecks the separate explicit-confirmation authority, owner/session, exact intent/nonce/digest/expiry, and expected version in one `BEGIN IMMEDIATE` transaction. On success consumes the intent and saves a durable exact idempotency receipt containing only action, goal ID, optional milestone ID, and version. Exact same owner/session/action/payload/request/confirmation can return prior receipt without repeating mutation, even after another edit; conflicting requests deny. No raw title/criterion or confirmation secret is retained in intent/receipt history. Digest/nonce hash is proof, not encryption. Future gateway must suppress these sensitive arguments from logs and bound request/response rate, payload size, authorization expiry/revocation, cancellation, and per-owner abuse. Write proposal/confirmation must not be triggered by dashboard mount or model-only tool call.

Allowed exact payload shapes:

| Action | Required fields |
|---|---|
| `create_goal` | `title`, `targetDate` (date or null) |
| `update_goal` | `goalId`, `expectedVersion`, `title`, `targetDate` |
| `add_milestone` | `goalId`, `expectedVersion`, `title`, `completionCriterion`, `dueDate` (date or null) |
| `update_milestone` | `goalId`, `milestoneId`, `expectedVersion`, `title`, `completionCriterion`, `dueDate` |
| `set_milestone_done` | `goalId`, `milestoneId`, `expectedVersion`, `done` (boolean) |

Each successful subsequent edit advances the goal's aggregate version, including milestone changes; repeated same request does not. Stale concurrent edits conflict without any partial mutation. The explicit complete/reopen action changes only the selected existing milestone. No automatic goal completion, delete/archive, recurrence, inferred progress, goal history, sharing, or bulk import. Add these only under a separately reviewed owner-confirmed design.

## Storage/activation gate

Explicit absolute path in a dedicated canonical, unprivileged service-owned 0700 directory, file 0600. Reject root activation, links, swapped paths/parent, manifest mismatch, unrelated schema or unexpected SQL objects; SQLite application id/schema version checked before normal use. Composite owner IDs, foreign keys, transaction CAS and private bounded receipt history. 120 goals per owner, 120 milestones per goal, 16 pending intents and 4096 receipts per owner. Refuse additional writes at receipt limit instead of silently dropping retry proof; review retention/maintenance and owner deletion/export/backup policy first. Personal data is plain SQLite under protected local permissions (not application-level encryption); independently approve encrypted at-rest storage and recovery before real production data. Preserve isolation from other providers and the existing Waypoint auth/runtime. Future release should have no default enablement, no shared user scope, no account mutation without normal user grant, and verify disconnected/denied paths prior to actual selected owner testing.

## Fixture verification (no real data/provider)

From the private source root, unprivileged:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v goals.tests.test_goals_store
PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python3 -B goals/tests/fixture_wire.py | bun goals/tests/test_goals_wire.ts
```

Both use fictional identities/titles and scratch DBs only. The latter passes the actual store response into the existing plugin's unmodified `decode('goals',...)`. Optional source-only inventory must explicitly include **all five files** under `goals/`; no additions to live legacy assembly, auth, tools catalog, workflows or credentials from this patch. Separate review needed for actual mounting/authorization and owner-confirmed editing UI.

## Source-only owner review and long-term planning extension (schema v2)

The same owner-bound goal store adds a **separate** life-area read projection,
not a change to the existing Goals v2 envelope. No new scope registered,
tool mounted, automatic provider read, or write UI enabled. No live store is
known here. New fresh source-only schema uses application ID WGP1 and user
version 2; a pre-existing schema v1 file fails closed. Do not implicitly
migrate; any real owner file would require independently reviewed versioned
migration, recovery backup and explicit authorization.

Twelve fixed review dimensions (Health, Mind, Career, Money, Study, Love,
Family, Friends, Home, Rest, Community, Purpose) use explicit owner-entered
satisfaction ratings 1–10 or null (unrated, never zero). No health, reminders,
calendar or activity metric becomes a subjective rating. Append-only dated
reviews use one owner-authorized snapshot per civil date, no overwrite, at
least one rated dimension, no future date and bounded to 120 records. Latest
review is returned in the separate optional projection; history is retained
for a later independently reviewed read. No averaged "life score" inferred.

Goal planning stores one optional life area and explicitly authored horizon
(near/year/multi-year) for each goal ID in the owner's same database, with
composite owner/goal foreign key, aggregate version CAS and confirmation
receipt. Null clears optional metadata. Do not derive a person's horizon or
life area from title/target date. Existing milestone and progress contracts
remain unchanged.

New exact owner-confirmation actions (still source only):
- `set_goal_plan`: goalId, expectedVersion, areaId (known key or null),
  horizon (near/year/multi-year/null). Same CAS, idempotency and owner check.
- `record_life_review`: reviewDate, ratings (exact all twelve keys with
  integer 1–10/null). Existing prepare/confirm nonce and exact-request
  idempotency; receipt only review ID/date/action, never rating contents.

`GoalsReader.read_life_areas` is separately default-off. Future verified
owner read may call it only after reviewed owner scope and explicit selected
view action, no background mounting. The optional result is
`{schemaVersion:1,kind:"waypoint.goals.life-areas",status:"ready",review:null|{date,ratings},plans:[{goalId,areaId,horizon}]}`.
Disconnected and unavailable envelopes carry only version/kind/status.
No owner/session IDs, private confirmation material, external URLs or raw
body logs. The widget only receives the optional selected projection after an
independent route/consent review. The current dashboard shows an unplotted
wheel when no authored review exists. Real writes still require normal
first-party explicit confirmation and separate gateway activation. No charts
or owner data embedded in a production fixture.

Visual/structure references only: MIT CAPD Wheel of Life reflection exercise
(https://capd.mit.edu/resources/career-toy-chest/); public
aniolquer/wheel-of-life (https://github.com/aniolquer/wheel-of-life) for category
ratings and target links; jontkaufman/LifeOS (https://github.com/jontkaufman/LifeOS)
for dashboard assessment vs concrete goals; life-console
(https://github.com/TJ-coding/life-console) for long-view milestone planning.
No reference code, assets, licenses or private account data were imported.
