# Waypoint mcp-use v2 disconnected source preview
A separately parked private framework study; not a hosted replacement or an installable plugin. The owner-controlled shared template mcp-use-v2 tree is private-source-review-required at review-required/plugin-template commit private-source-review-required. Tab labels, order and disconnected semantics follow this private repository's existing UI at private-source-review-required (plugin/web/apps-sdk-ui/src/App.tsx, contracts.ts, nav-order.ts). The preview provides a minimal navigation panel, not parity with the full deployed app. It copies no native app, provider implementation, third-party asset, personal record, credential, private account mapping or public-fork source. Existing deployed HTML, registration, OAuth, authorization and desktop package are untouched.

The local tool has strictly empty input and literal disconnected-only output. It is app-only with a global opener and fullscreen resource. All seven tabs are local in-memory navigation, no networked provider or tool call, persistence or mutation. The server is exercised only in a disposable loopback process, no host tunnel or activation.

## Verify
Node 22.23.4, mcp-use 2.14.0 exact lock. Run in a disposable local environment:
```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run build
npm run typecheck
node --experimental-strip-types verify_contract.mjs
python3 -B verify_local.py
```
The private source-only CI uses a separate check from normal application deployment. Inventory explicitly excludes this entire slice from legacy assembly and deploy archives. The ordinary review ZIP still packages the existing constrained UI, not this candidate.

Even when explicit CSP arrays are empty, mcp-use emits linked same-origin JS/CSS and adds the origin to connect/resource CSP. This is **not** a compliant drop-in for the current self-contained 512 KiB zero-domain widget contract. Actual ChatGPT Web/iPhone/desktop rendering, current dedicated asset origin/CSP rules, UI size, and production OAuth/client consent must be reviewed before any migration. Existing opaque/reference token issuer needs independently reviewed custom verification if ever activated; no credential or issuer change accompanies this preview. No hosted deployment or new registration is authorized by a successful local test.

## Canonical read-only candidate (source only, default off)

`src/canonical.ts` is a separate protected handler, not the anonymous linked-asset preview above. It uses the shared template implemented at `review-required/plugin-template@private-source-review-required`: the opaque provider and inline widget policy are copied unchanged, while Waypoint maintains its own fixed origin, scope, domain checks, existing read-only UI and trusted provider adapter boundary.

| Path on waypoint.403.wtf | Canonical candidate behavior |
|---|---|
| `/` | Redirect an unauthenticated first-party visit directly to the maintained GitHub provider using its S256 state and callback. A verified owner session sees the disconnected dashboard; an MCP bearer cannot sign the browser in. |
| `/.well-known/oauth-protected-resource/mcp` | Advertise only the canonical resource, its maintained issuer, and the exact `waypoint.canonical.read` permission. |
| `/mcp` | Require an opaque bearer bound to the actual connector, owner, issuer, exact audience and only that scope. One app-visible, global opener: `life_os.open`. Revocation is rechecked even for resource reads. |
| `/api/auth`, `/life-os/mcp` | Not handled by this candidate, so the existing issuer and legacy service remain separate. No `*-mcp` host. |

Build the view on the **server**, not in a Web ZIP. A versioned, self-contained HTML resource, served over authorized MCP, loads all seven disconnected tabs with no outside widget domains. The HTML and its version may change on a server deployment without changing an installation shell. The source-only build exercises the actual framework with fictional injected introspection, owner-session and independently current-consent authorities, then with the real pinned Better Auth library and its actual consent/token APIs in a fictional in-memory instance:

```sh
npm run build:inline
npm run typecheck
MCP_USE_ANONYMIZED_TELEMETRY=false node verify_canonical.mjs
(cd ../../sync/auth && npm ci --ignore-scripts --no-audit --no-fund)
MCP_USE_ANONYMIZED_TELEMETRY=false node verify_issuer_composition.mjs
```

**What is not established:** this is not a live connection, public dashboard deployment, real GitHub consent, new marketplace entry or uploadable Web ZIP. The previously configured client allows offline access, targets the legacy resource, and is **not** valid here. Do not map a legacy claim into the new scope or synthesize its consent reference. The pre-registration contract accepts only an exact independently reviewed ChatGPT callback, public-client S256 authorization code flow, explicit consent, no refresh and no writes. No registration endpoint is created.

To promote, the owner must approve the concrete existing issuer change to support the canonical resource, dedicated client ID and exact redirect, short-lived token bound to the canonical grant reference, and independently revocable current consent. Connect the real server-only introspection and immutable GitHub owner-session authority; supply trustworthy raw target and header cardinality at ingress. Keep the legacy clients and route unchanged. The HTTP fixture uses no real personal/provider data or secrets. Verify deployment via GitHub Actions, live auth from ChatGPT, real sidebar rendering and the independently uploaded ZIP before reporting it installable.

### Maintained issuer composition and deployment qualification

`src/auth/issuer-binding.mjs` is the reviewed-by-source integration boundary for the existing pinned Better Auth issuer. Its default-off options adapter adds one exact resource and scope, preserving the existing arrays and settings. The maintained provider's own `postLogin.consentReferenceId` stores the already approved generation reference against the explicit owner consent. The introspection custom claim carries only the token row's original provider reference. `currentEnrollment` checks the live GitHub owner relation and the provider's actual singleton matching consent row independently of introspection, then rechecks the current generation. The canonical confidential introspection client must be separately authorized for this one resource; the current legacy introspection credential is not reused or widened.

For a validated new Connect request, the adapter takes only the maintained provider's signed continuation, lets Better Auth validate the signature, and starts GitHub's actual OAuth flow directly; no intermediate sign-in click. For ordinary browser visits the same provider generates S256/state and fixes the post-login destination to `https://waypoint.403.wtf/`. The GitHub callback remains `https://waypoint.403.wtf/auth/callback`. No browser-login action grants an MCP permission; explicit owner OAuth consent remains distinct. Neither caller-supplied callback URLs nor user-supplied forwarding authority are accepted.

The private production issuer must still mount this source adapter with exact approved credentials and a durable independently maintained consent-generation registry; it is not automatically composed into the legacy runtime. The registry has to mark each retired generation inactive before consent revocation/reapproval and issue a new never-reused reference. It must not reconstruct current consent from introspection or revive an old generation after a revoked token or replaced approval. The provider hooks and current-consent checks were proven using Better Auth 1.7.32 from the existing lockfile, real authorization-code consent/exchange/introspection/revocation APIs, an actual S256 GitHub authorization URL (never followed), and a disposable SQLite in-memory DB. No user session, real account, real token, GitHub provider call, listener, or privileged filesystem access belongs in this proof.

**Delivery boundary:** reviewed target's existing Waypoint OAuth systemd service manages the owner session, client/consent store and private providers. The currently approved GitHub deployment workflow stages only an old four-member UI archive; it cannot install or activate this issuer integration. Its staging and production environments are not provisioned. A separate Coolify image composed with fictional authorities, a copy of the production DB, or shared legacy secrets would not be a valid runtime. Do not publish such an image. The following is the smallest qualified deployment plan, not an activated route:

1. Review and approve a source release of the existing issuer adding only the canonical hooks and fixed-path authorization/code/revoke dispatch, under its existing state-preservation operator. Enroll exactly the selected S256 ChatGPT public client and canonical-only confidential introspection client and bind a separately maintained revocable consent generation; no other client/resource changes. Preserve existing state and callback.
2. Choose a Waypoint-only private Coolify application (e.g. `waypoint-canonical-mcp`) from an exact reviewed private immutable image digest and dedicated deployment binding. Keep Nginx and the existing service's listeners. Route only HTTPS `/mcp` and `/.well-known/oauth-protected-resource/mcp` to the canonical handler; route the root dashboard and signed OAuth continuation through the existing trusted issuer composition. Keep `/life-os/mcp`, native app and providers on their existing handlers.
3. The new source-only container candidate uses a narrowly authorized local Unix-domain sidecar transport (canonical introspection and current consent only; no browser cookies or OAuth issuance over the socket, no arbitrary method calls). The owner/browser dashboard and GitHub callback remain in the existing issuer. Do not share the issuer SQLite volume, GitHub credentials, provider tokens, Docker socket or broad host credentials. Build-only qualification is independent of live deployment.
4. Promotion gates: target route's proof of canonical metadata and exact unauthorized challenge; real first-party browser login redirects directly to approved GitHub OAuth; owner completes explicit Connect consent on the intended ChatGPT host; verify real canonical token, global sidebar opener and returned server-side view; refuse legacy scopes/clients, revoked consent and provider outage. Then produce the supported install-once shell only from the actual verified app registration/service endpoint and verify its Web upload independently.
5. Rollback removes only the new canonical route/image pointer and restores previous verified root/issuer routes if changed, using the reviewed state-preserving operator. Never roll back issuer databases, native sessions, legacy clients or unrelated apps. No automatic deployment or renewal.

**Image qualification contract:** exact private build artifact `ghcr.io/review-required/waypoint-canonical-mcp:<full reviewed commit>`, pinned official Node base, lockfile, nonroot runtime, server-side UI resource. GitHub Actions builds and checks the exact OCI runtime in an isolated no-network/read-only container backed by the actual maintained pinned provider's fictional in-memory OAuth fixture, including token revocation. The image is disabled unless `WAYPOINT_CANONICAL_ENABLED=1`, exact read-only nonsecret binding `/run/waypoint-config/canonical.json`, and operator-owned authority socket `/run/waypoint-authority/authority.sock` are available. It cannot run a simulated provider or sign a real owner in by itself. Configure an exclusive approved dedicated group, secure non-world-access parent directory with group traversal but no group writes, issuer umask 007 and socket mode 0660; keep the group restricted to this sidecar. Mount only the socket directory and config read-only, no host DB/secret volumes, no Docker socket, no publicly published port. The internal port is 8080 and `GET /healthz` checks the transport is ready. Root and OAuth remain in the maintained issuer, and the sidecar only answers exact MCP/discovery paths. The issuer socket must be started explicitly from the reviewed issuer composition, with real dedicated introspector/current consent, and closed on rollback. Use an immutable image digest and an approved Waypoint-only deployment binding; health, real consent and Web install remain independent release gates. No deploy step exists in the build-only workflow.

## CIMD readiness: install without a pre-created ChatGPT App (HOLD)

This is the next **source-review plan**, not an implemented mode, deployment,
client registration, permission change or live acceptance. The stable shell
still uses the withheld provided-client review; do not change that contract
merely to display Connect. ChatGPT's Web importer can select automatic client
discovery only if the real issuer advertises DCR or CIMD. Prefer CIMD here:
the client's HTTPS metadata-document URL is its identifier, not the ID of a
pre-created ChatGPT App. The already maintained server-side GitHub OAuth app
and the owner's explicit GitHub/Waypoint consent remain separate. No user
needs a new GitHub app merely for importing a verified shell.

**Established live boundary (reviewed target, read-only, 2026-12-27/28 UTC review):** the active
Waypoint TLS ingress forwards its normal routes to the legacy issuer; the
exact canonical `/mcp` and `/.well-known/oauth-protected-resource/mcp` are
404, while the legacy resource challenges without credentials. Issuer
discovery advertises S256 and public-client authentication, but neither
CIMD nor DCR nor the canonical read scope. The running authorization release
and the maintained private-main source are different revisions. No active
canonical service, authority socket or configured sidecar was found. Do not
re-enable a previous maintenance window, flip older canonical/CIMD alias
flags, or route canonical MCP to the legacy MCP server. The shared
authorization owner must establish the running release's approved source
provenance and reconciliation first.

### Exact dependency and why it is not activated

The existing issuer lock pins `better-auth`, `@better-auth/oauth-provider`
and `@better-auth/core` at 1.7.32, with `better-call` 1.4.9. The matching
official [CIMD package 1.7.32](https://registry.npmjs.org/@better-auth%2Fcimd/1.7.32)
declares compatible peer versions (^1.7.32, and ~1.4.5 for better-call);
its registry tarball integrity is
`sha512-qM2aMk7L/m6J7y41sfePJkeFkh5iJvjLEPYekeUR4ex6DMp4Nf+4SMGopv6Ws9jUTZOKVFgjqHLuLa/OUFKZcQ==`.
The exact official tarballs for CIMD and the already locked OAuth Provider
were read and hash-checked without installing, executing or adding dependencies.
Use the library's supported `cimd()` extension and Node metadata fetch
transport, not a new OAuth client-discovery or assertion implementation.
[Tagged CIMD source](https://github.com/better-auth/better-auth/tree/v1.7.32/packages/cimd)
and [maintained documentation](https://better-auth.com/docs/plugins/cimd)
confirm exact URL identity, public-key client authentication, bounded
public-HTTPS metadata retrieval and issuer discovery support.

In the exact package, creation/refresh notifications run **after** client
persistence and their errors do not undo the registration. Never use those
notifications as an authorization decision. The provider's omitted
client-registration-scope options default to its scopes; its registration
resource defaults are also applied to newly managed clients. Therefore
**do not** enable CIMD in the shared legacy provider or globally change
its defaults. The separately reviewed canonical composition must be exclusive
of legacy/native managed-client provisioning; existing managed rows,
scope policy, endpoints, Apple sessions and enrollment operations must
remain unchanged. If this isolation cannot be shown on the exact current
authorization source, stop rather than adding the plugin to production.
Keep DCR and anonymous registration disabled, and retain the existing
opaque short-lived resource tokens unless the pinned composition explicitly
proves the required behavior without altering legacy token semantics.

### Owned implementation decisions, after provenance and owner approval

| Owner | Source boundary | Required outcome |
| --- | --- | --- |
| Shared authorization owner | Maintained issuer composition and exact ChatGPT client metadata | Confirm the actual importer-provided public metadata URL, exact callback and supported token authentication method, without borrowing a legacy app/client. Add the matching pinned CIMD library at the separately approved composition seam, **default off**, with no public DCR/management route. Use the library's node transport and strict allowlist of the reviewed metadata document. Only an explicitly reviewed matching client/key endpoint may use a cross-origin public JWKS; no wildcard origins or alternate URLs. Choose the MCP metadata profile only after confirming the actual protocol revision. Verify bounded metadata freshness and reviewed key rotation; do not treat a client metadata refresh as a consent or permission change. |
| Shared authorization owner | Issuer/client registration and consent policy | Only the server's canonical read scope `waypoint.canonical.read` and resource `https://waypoint.403.wtf/mcp` belong to this discovered client. Set the dedicated registration capability defaults explicitly to these exact values; no additional allowed scopes/resources and no legacy registration while these defaults apply. Retain per-client resource enforcement and S256. Existing managed registrations and provider grants are not modified. The discovered public metadata document may identify a client but cannot grant the owner access. |
| Shared authorization owner | `src/auth/issuer-binding.mjs` in the reconciled source | Preserve exact client, resource, callback, grant, scope and origin checks. Current source permits only the provided public-client code exchange and cannot accept CIMD signed client assertions. The canonical CIMD branch must let the pinned provider verify the real advertised client-auth method (verify `private_key_jwt` against the observed metadata and supported importer contract); no ad-hoc signature verification, weaker auth fallback or shared client secret. Prevent the canonical branch from requesting refresh/offline or write grants, exposing extra resource links, bypassing explicit consent or entering native/legacy paths. Issuer advertisement reflects only the reviewed active capabilities; don't claim CIMD by manually injecting metadata. |
| Shared authorization owner | Current consent generation and local authority | Keep the existing owner-link, signed GitHub continuation and real consent screen. The authoritative generation must be provisioned/rotated by an explicit reviewed owner-consent lifecycle, independently of the discovered client's row and token claims; a metadata refresh or client discovery alone is never a grant. Preserve the actual singleton provider consent check, exact owner/client/scope/resource/reference binding, expiry and revocation. Canonical introspection credentials remain separate and server-only. |
| Todd | `runtime.ts`, `src/canonical.ts`, `src/auth/authority-socket.ts`, existing Contabo profile | Canonical mcp-use surface remains default-off, one read-only scope and disconnected dashboard. Use the issuer's actual discovery/client identity and the narrowly scoped colocated authority socket; no provider data, token storage, issuer DB or shared secrets in the workload. Build an immutable private image only after the issuer composition has been qualified. reviewed target planning does not mount reviewed target's socket across hosts. |
| Todd | `plugin/web-shell/contract.json`, `build.py`, first-connect and distribution review | Do not mutate the withheld provided-mode shell in this plan. After the live issuer and actual importer path qualify, make a separate versioned CIMD shell review: the generated three-member installer has `client.mode=cimd`, no provided client ID/registration URL/client secret/App ID, no default or offline grant, and the exact canonical read resource/scope. Reuse the common supported portable-shell builder contract, with an independent first-import review and genuine Web/physical-iPhone acceptance gate. Hosted implementation-only updates retain the stable installed shell. |

No root/callback/legacy resource rewrite is part of this plan. In the approved
maintenance window only, route the two exact canonical MCP/discovery paths
to the independently reviewed sidecar on the same authority host; existing
root, issuer, native Apple, CalDAV and legacy MCP remain on their current
handlers. A dedicated private port/socket, immutable image and exact prior
ingress/issuer rollback receipt are prerequisites. Never copy a live
authorization database, account mapping, token or provider credential into
a build or deploy the Contabo setup preparation automatically.

### Release/acceptance gates (all still OPEN)

1. Shared authorization owner matches the running release to reviewed
   source/receipt and confirms the exact provider capability, actual
   metadata profile/client and callback. Independent review proves the
   confined registration defaults do not affect legacy or native clients.
   No broad DCR, client-credentials, refresh/offline or write grant.
2. Qualify the pinned dependency lock and default-off issuer/sidecar
   composition. Preserve the old issuer/session/consent store; prove the
   canonical-only client and generation checks reject invalid or revoked
   grants without reading personal records. Narrow mandatory security
   checks are distinct from real UI acceptance.
3. Independently approve exact immutable image, socket, authority and ingress
   changes (separate from source review). Real HTTPS canonical MCP responds
   with the protected-resource challenge when unauthenticated; discovery
   reports the exact resource, issuer and singleton canonical read scope.
   The active issuer actually advertises CIMD and the correct client-auth
   capability. Root, legacy and native remain intact. If still 404 or scope
   mismatched, stop; do not publish an installer or fake an enrollment.
4. Real authorized ChatGPT Web import invokes its automatic discovery,
   opens the maintained GitHub sign-in path, and the user explicitly
   consents. Verify a real short-lived, canonical-only grant and
   the sidebar/homepage with the authorized disconnected view; no
   personal/provider records are needed for this test. Revocation removes
   the canonical grant without disturbing existing clients. Complete the
   actual physical iPhone Open check independently. Only then approve the
   exact immutable shell bytes for private distribution.
5. Record release evidence and rollback boundaries. Keep prior desktop
   artifact and current live legacy service; a blocked Web shell is not an
   installable artifact. Source-only shell retention can continue unchanged.

The current code, actions, manifests, locks and production flags remain
unchanged by this readiness note.
