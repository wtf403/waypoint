# NotebookLM first-party owner controls — parked, default OFF

This two-file optional review slice is **not imported, mounted, or deployed**.
It does not create OAuth clients, owner/Google grants, storage, provider calls,
credentials, app-only scopes, or a new provider API. The existing reviewed
[private Notebook gateway](../integration/GATEWAY.md) and official selected
read-only adapter are the sole future transport. The active dashboard, issuer,
Learning store, legacy assembly, and ChatGPT shell are unchanged.

## Exact future browser flow

Only an independently reviewed, already available dedicated Notebook gateway
and separately approved activation may mount `createNotebookOwnerControlPage`
with its verified `createNotebookOwnerSession(issuer)` callback. In the
first-party Waypoint owner browser, use exact HTTPS GET paths
`/auth/integrations/notebook` and `/auth/integrations/notebook/browser.js` with
one current verified cookie and no bearer; route remains 404 by default. The
future raw HTTP adapter integration needs its own review. The static page never
reads a provider or checks a grant on mount, visibility, or refresh.

- **Connect / reconnect** → existing same-origin JSON `connect` action;
  validate the returned exact Google HTTPS OAuth URL, readonly Notebook scope,
  approved callback, PKCE S256 and state. Only a deliberate human click can
  start normal top-level Google consent. Existing gateway completes and consumes
  one-time state in the same verified owner session. Return to this fixed page
  explicitly after the ordinary result page; do not auto-read any notebooks.
- **Browse notebooks** → existing explicit `listCandidates` action, bounded
  candidate page at most 50. Choose one to 12 checkboxes and deliberately
  **Replace selected notebooks** → existing `select` action. This deliberate
  action uses the existing adapter's read-only provider lookup for each chosen
  notebook to validate its ID before committing the selection. There is no
  automatic preselection, selection, or Show/source-summary request. This
  replaces choices and optional prior confirmed links; do not guess URLs.
  Only the existing owner gateway can authorize and save this local selected
  grant state.
- **Show selected notebooks** → existing explicit `readSelected` action;
  immutable detached display of nullable title, recorded creation date and
  bounded source-page count ("at least N" if truncated). The existing owner
  gateway response includes source *metadata* temporarily in the first-party
  private browser. The parked decoder checks exact source shape but never
  stores/renders any source row, raw notebook ID, source URL, optional link,
  contents, quiz, score, thumbnail or inferred progress. If policy requires no
  source metadata to cross even the dedicated owner-browser boundary, first
  approve a minimized server-side response; do not claim this page changes the
  existing API contract. This is not app-client sharing.
- **Disconnect** → existing explicit `disconnect` action; local display clears
  immediately, confirmed status only on exact gateway response. Normal Google
  connected-app revocation remains separate. Never auto-retry or recreate a
  grant after failure, nor infer an available account from a browser sign-in.

Every JSON POST uses a fixed same-origin action path, one exact action header,
credentials same-origin, no redirects/cache/caller identity. Bounded UTF-8 JSON
response, text-only DOM rendering, no iframe/storage/polling. Temporary candidate
selection and selected display use immutable local data, original wall +
monotonic budgets, private high-water rollback refusal, conservative 30-second
maximum selected display and wipe/in-flight invalidation on focus, resume,
visibility, pageshow/pagehide, new action or disconnect. Timers only erase; the
server remains the sole consent/owner/session authority.

## HOLD and independent acceptance

The active reviewed target Waypoint auth release previously lacked the Notebook activation
files, dedicated credential mounts and private Notebook database. Actual
configuration and provider consent are not inferred from this parked source.
Preserve current legacy/native routes; separately approve the genuine dedicated
personal Google web client (no reused Drive/backup credentials), fixed callback,
readonly scope, protected storage and source activation exactly as documented by
the existing gateway. Then independently review the same-origin page route and
mount only if the existing gateway is actually available and owner verification
passes; never enable the parked code flag by itself. On an authorized real Mac
browser, verify explicit Connect → normal personal Google consent → select one
owner-chosen notebook → explicit Show, metadata only/freshness/foreign-session
denial/disconnect. Physical iPhone/Web app and separate app-only NotebookLM
sharing remain independent gates; do not flip existing `NOTEBOOK_LEARNING_ENABLED`
or substitute an MCP bearer/client for this first-party owner-cookie flow.
