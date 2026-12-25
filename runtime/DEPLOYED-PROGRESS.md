# US2 progress rollout

The Waypoint-only runtime is staged at
`/opt/sidebar-apps/waypoint-progress-candidate`, using the existing pinned Python
environment. `runtime/serve_systemd.py` preserves the former service's exact
systemd credential validation. The `zz-progress.conf` service override selects
the candidate and supplies a private `waypoint-progress` StateDirectory.

The gateway candidate is `/opt/waypoint-auth/progress-candidate`; its own
`zz-progress.conf` override selects it. Existing issuer state and credentials
remain in their original service-managed locations.

Verified after activation:

- Authenticated internal MCP initialization and stored progress read.
- Matching internal widget HTTP totals.
- Exact dashboard HTML digest, including the previously deployed embedded font.
- Public discovery 200 and anonymous widget request 401.
- Waypoint, its gateway, WTFactory and Remote services active.

The user-authorized `Test habit` was later added to the live database and left
incomplete after a public CalDAV completion round trip. No preview habits were
imported. The fixture uses a
temporary database and a separate loopback listener. The live progress database
is mode 0600 inside the systemd-managed private state directory.

Rollback: remove only the two `zz-progress.conf` overrides, daemon-reload,
restart the Waypoint runtime, then restart its gateway. Preserve the progress
StateDirectory and all pre-existing service overrides and credentials.

Still required: upgrade the enrolled MCP client's permitted scopes and obtain
explicit consent for progress writes, register the hosted app in ChatGPT,
finish Reminders synchronization, and test actual ChatGPT/Codex/iPhone flows.
The previous account-uploaded package is desktop-only and does not prove hosted
app registration or mobile installation.

CalDAV and the completion sync timer are active on US2; the public Habits
collection requires authentication. Authenticated collection discovery and a
completion round trip passed over public HTTPS. A dedicated CalDAV account must
still be added to Apple Reminders on the phone. See `../integrations/caldav/README.md`.
