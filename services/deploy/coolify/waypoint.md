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
rereads the approval before and after the private stats read. Enrollment
and canonical maintenance modes leave the route unavailable.
