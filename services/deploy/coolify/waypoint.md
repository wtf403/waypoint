# US1 Waypoint source release

Configure one Git-backed Docker Compose application from the public
`wtf403/waypoint` repository on `main`. Set Base Directory to
`/services/deploy/coolify` and Docker Compose Location to
`/waypoint.compose.yaml`. The Compose build context is
`services/plugin/mcp-use-v2` from repository root. Build on
US1 with the tracked Dockerfile. Disable automatic deployments and preview
deployments. The service uses internal HTTP port 8080 and GET `/healthz`.
Do not publish a host port.

The container serves only `/mcp` and
`/.well-known/oauth-protected-resource/mcp` for the canonical production Host
header, plus its health probe. Central ingress must route those exact MCP
paths with the original Host. The maintained issuer owns the site root,
browser dashboard, OAuth discovery, sign-in, consent and callbacks. The
container does not replace those handlers. Release requires valid HTTPS for
the production hostname and a separate verified issuer on the same host.

The issuer owner supplies the existing read-only canonical configuration
file, the protected Unix socket directory and its dedicated group ID. The
runtime validates the registered client, owner and issuer binding and will
exit without a ready socket. Supply the numeric `WAYPOINT_AUTHORITY_GID` in
Coolify. Set `WAYPOINT_CANONICAL_ENABLED=1` only after the issuer owner
qualifies that binding. Keep issuer/session/provider state outside this app.
The current MCP resource renders a disconnected React dashboard. Observer and
provider services are separate prerequisites for provider-backed data and are
not dependencies of this sidecar. Keep their grants and deployment reviews
independent.

Before approving the manual Waypoint production source release workflow,
pin the app's Git commit in Coolify to the full reviewed main SHA and check
the installed Coolify version honors that pin for this Compose resource.
Never use a floating HEAD for this trigger. Configure a protected `coolify`
environment with independent required reviewers, main only and no bypass.
Supply the dashboard HTTPS origin, canonical dashboard hostname, single
resource UUID and deploy-only token through `COOLIFY_URL`,
`COOLIFY_HOSTNAME`, `COOLIFY_APP_UUID` and `COOLIFY_API_TOKEN` environment
secrets. Scope the token to the selected resource inspection and deployment
permissions. Set `COOLIFY_RECOVERY_RECEIPT` to the approved recovery reference
and keep its evidence private. Set `COOLIFY_DEPLOY_ENABLED=true` only for the
reviewed release. The repository owner dispatches with the full reviewed SHA.
The job compares it with the commit and the selected Coolify application's
Git pin before requesting one deployment. It also verifies the repository,
branch, source build pack, health check and disabled auto-deploy. Prevent
concurrent resource changes between approval and deployment. The job makes
no changes to Coolify application settings.

Record the prior ingress and issuer release, state restore rehearsal and
approved rollback procedure before first exposure. For subsequent releases,
also retain the previous known-good source revision and built image identity.
Verify Coolify's running source commit, actual image and health before
checking public TLS, anonymous MCP denial and discovery, the real browser
dashboard, owner OAuth consent and authenticated MCP resource rendering.
Preserve existing issuer sessions and provider grants during rollback.


## Owner browser habit totals

The public Compose resource builds the canonical MCP sidecar. The owner
browser route belongs to the separately reviewed issuer service and requires
its real private stats producer. Qualify that issuer, the owner dashboard
bundle, and the producer before exposing the route.

In the issuer service manager's protected settings, enable
`ownerAggregateEnabled` only for the approved release. Atomically install
`/etc/waypoint-owner-aggregate/approval.json` in a root-owned directory
(mode 0750), with a root-owned regular file (mode 0640) readable by the
issuer's dedicated service group. The exact fields are `schemaVersion` (1),
`ownerGithubId` (the same stable GitHub ID as in protected issuer settings),
`scope` (`waypoint.browser.home.aggregate.read`), and `expiresAt` (Unix
milliseconds, at most 24 hours ahead).

The owner signs in through the normal browser flow. The issuer resolves the
configured GitHub account to its maintained owner subject and binds each
request to the verified current session. The approval file contains no
session identifiers, cookies, OAuth tokens, provider credentials or receipts.
Remove the file to revoke all browser aggregate access. Replace it
atomically to apply a new approval. Replacement invalidates an in-flight
read, and sign-out or session revocation denies that session. The issuer
rereads the approval before and after the private count-only provider read. Enrollment
and canonical maintenance modes leave the route unavailable.


## Review the first-party dashboard artifact

Use a dedicated clean checkout of the exact reviewed public commit on the
approved build host. Verify every committed service hash with
`python3 -B local-dev/verify_public_source.py`. Export only the committed
`services/plugin/web/apps-sdk-ui` tree and the three standalone inputs
`browser-host.ts`, `vite.browser.config.mjs`, and `inline_browser_bundle.py`
into a fresh private scratch directory. In the exported UI tree, copy
`browser-host.ts` to `src/browser-host.ts` and place the other two inputs at
the UI root. Use Node 26.7.0 and npm 11.19.0 and the committed lockfile.
Install with `npm ci --offline --ignore-scripts --no-audit --no-fund` using a
prepopulated package cache and no user npm configuration. Run
`node_modules/.bin/tsc --noEmit`, then
`node_modules/.bin/vite build --config vite.browser.config.mjs`, then
`python3 -B inline_browser_bundle.py`. Retain only
`Waypoint-Browser-Dashboard.html` and its SHA-256 for independent review.
Use no private overlays, demo fixtures, or historical approval receipts.
Compare the lockfile before and after the build. Treat output as source
review evidence with `releaseQualified=false`.

Only after approval, install the exact HTML as
`/etc/waypoint-owner-dashboard/dashboard.html` under root control (directory
0750, file 0640, dedicated issuer group). Put its reviewed digest in the
protected issuer setting `ownerDashboardSha256`. The issuer hashes the
served bytes and sets a CSP using the inline script and stylesheet hashes.
The first-party login uses the existing GitHub provider and callback. The
signed-in dashboard requires both the verified owner session and current
count-only policy. Test initial navigation, callback and retry behavior,
CSP, real counts, sign-out and policy removal before exposure.

The full runtime additionally requires the private issuer service
(`auth/service.mjs`, its assembled imports, pinned auth lock and protected
service-manager credentials) and the private Python runtime
(`runtime/serve_systemd.py`, `runtime/server.py`, their assembled imports,
reviewed Python dependencies and actual owner stats source). The issuer and
private runtime currently use loopback ports 31124 and 31121 respectively.
The canonical MCP sidecar still requires its separately reviewed issuer
socket and binding. Provision these through the reviewed US1 operator
process with fresh, isolated owner enrollment and state. Verify the private
listeners and service-manager paths before selecting a container networking
and mount arrangement. This artifact does not qualify the sidecar Compose
resource as a full Waypoint deployment.


## Count-only browser provider

The issuer reads browser totals on demand from
`/run/waypoint-owner-aggregate-provider/aggregate.sock`. Provision the
bridge separately. Give the root-owned directory mode 0750 and the
root-owned socket mode 0660, with the same dedicated supplemental issuer
group. Set its numeric ID in the original protected service-manager
settings as `ownerAggregateProviderGid`. Mount the directory read-only
where applicable. The existing explicit browser enable setting and current
owner approval remain required.

The issuer sends the fixed ASCII line `WAYPOINT_AGGREGATE_V1` plus LF
and half-closes the write side. It accepts one compact JSON line and EOF
within five seconds. A missing bridge or invalid response leaves counts
unavailable. This path never uses the legacy widget reader. Keep canonical
MCP on the maintained issuer's gateway. This public source interface does
not qualify an installed runtime, private provider, or deployment.
