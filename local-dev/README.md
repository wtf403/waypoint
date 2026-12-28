# Waypoint Local on US2

Run `npm run dev` in the registered checkout. The shared supervisor owns
the lifecycle. The app must listen on `/run/local-plugin-dev/waypoint.sock`
as its foreground child. When ready, it must answer private
`HEAD /__local-dev/ready` with 204, an empty body, and the
`X-Local-Dev-Supervisor` header set to the supervisor PID and start ticks
joined by a colon. The supervisor verifies the listener belongs to its
child before enabling Local owner auth.

The development composition needs these three pieces:

- **Browser dashboard.** Build the React app from
  `services/plugin/web/apps-sdk-ui` and serve it on the Local origin behind
  the supervisor's Waypoint GitHub owner session. The standalone browser
  host in `services/plugin/web/standalone-host/browser-host.ts` is
  disconnected. A reviewed owner host must bind the React app's operations
  to authorized development adapters. Browser requests must use the server's
  verified owner session and same-origin routes.
- **MCP issuer and resource.** The existing consent, grant verification and
  forwarding interfaces are in `services/sync/auth/issuer.mjs`,
  `http-adapter.mjs` and `mcp-gateway.mjs` in the same directory. Their
  production composition pins the production origin and a production
  SQLite path. A reviewed Local composition must bind the issuer and resource
  metadata to the Local origin, use fresh isolated state and an independently
  enrolled ChatGPT client with its exact callback, and check the Local grant
  on every MCP request. The browser owner session does not grant MCP access.
  Keep the existing Waypoint OAuth registration and session handling with
  the supervisor. The application must receive no GitHub client secret or
  browser session signing secret from the checkout.
- **Development data.** The dispatch and selected-data interfaces in
  `services/sync/runtime/serve_systemd.py` are internal. Compose reviewed
  Local adapters against an expressly authorized development account or
  store. Bind reads and any approved writes to the verified owner and
  selected scope. Keep provider grants separate from both GitHub login and
  ChatGPT consent. No production stores or provider tokens are inputs.

There is no approved composition for these pieces in this checkout.
`npm run test:dev:entrypoint` verifies that the Node entrypoint exits
unavailable. Acceptance requires the real React dashboard in a supported
browser, a real operation through an authorized development adapter,
and a separately consented ChatGPT connection opening the dashboard via
Local MCP. After stopping the foreground command, check the root, MCP,
and OAuth callback routes are unavailable without an OAuth redirect,
then repeat with a fresh foreground invocation.
