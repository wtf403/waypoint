# Private Waypoint plugin

The manifest references only the registered public OAuth client ID and its exact portless loopback callback. Client authentication is `none`, and the owner must complete GitHub sign-in and consent; Codex generates the ephemeral callback port and PKCE verifier. Resource discovery supplies the resource automatically: do not duplicate it via `oauth_resource`. No access token, client secret, or server configuration is packaged. Both MCP manifest spellings are provided for compatibility with the plugin schema and Codex CLI parser; keep them identical. The global `life_os.open` tool and dashboard resource are supplied by the authenticated hosted MCP service.

Install after the private GitHub repository and deployed server are verified using `codex plugin marketplace add <private-repository-checkout>` then `codex plugin add waypoint-hosted@waypoint-private`. Authenticate using the Plugin UI, or `codex mcp login waypoint-hosted` in CLI if required.

The local client alias `waypoint-hosted` avoids a conflict with the separately installed local `life-os-preview` server; it does not change the hosted server or resource identity.

The Codex-compatible plugin manifest deliberately uses its legacy versionless schema and default `.mcp.json` discovery; the modern schema declaration and explicit MCP manifest path caused this installed Codex version to skip the server.
