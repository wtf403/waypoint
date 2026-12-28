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
secrets. Record the verified resource pin through the
`COOLIFY_PINNED_COMMIT` environment secret and enable that reviewed request
with `COOLIFY_DEPLOY_ENABLED=true`. Reviewers verify the resource pin and
prevent concurrent config changes through the deployment. The trigger cannot
read or change Coolify application settings.

Record the prior ingress and issuer release, state restore rehearsal and
approved rollback procedure before first exposure. For subsequent releases,
also retain the previous known-good source revision and built image identity.
Verify Coolify's running source commit, actual image and health before
checking public TLS, anonymous MCP denial and discovery, the real browser
dashboard, owner OAuth consent and authenticated MCP resource rendering.
Preserve existing issuer sessions and provider grants during rollback.
