# Waypoint independent runtime

## Waypoint-owned progress

`WAYPOINT_PROGRESS_FILE` selects a persistent SQLite database at startup;
`WAYPOINT_TIMEZONE` selects its IANA timezone (default UTC). When configured,
`waypoint.progress` returns today's stored occurrences and aggregate statistics,
and `waypoint.widget_stats` uses that same projection. Without a configured
database the previous disconnected/snapshot behavior remains in place.
The Today UI reads this tool. The database needs a dedicated private writable
directory; it must not be placed in the app source or supplied by a tool caller.

`progress_store.py` implements scheduling and versioned completion updates.
Authenticated MCP writes require the explicit `waypoint.progress.write` grant;
the internal runtime independently checks the gateway write marker. The live
widget HTTP projection uses this store. See `DEPLOYED-PROGRESS.md` and
`../integrations/caldav/README.md` for the US2 services and Reminders bridge.
The current Compose fixture does not configure a persistent database volume.

The following standalone fixture notes describe its disconnected configuration.
Production OAuth and progress deployment are documented above.

This single-app runtime is independent of the former sidebar-apps repository. It preserves the exact app descriptor, global tool, app-only disconnected read tools and resource metadata. It does not implement OAuth, connect a real owner data source, or expose any other service. The additional app-only read tool waypoint.widget_stats returns the bounded aggregate snapshot contract; without an explicitly configured safe local snapshot it returns unavailable. Existing app identity, dashboard and Memory tools stay unchanged.

The image uses the previously verified platform-specific dependency lock for Linux x86_64 / CPython 3.12. An independently verified immutable base image is required (no default mutable tag). Build and execute only on a separately authorized isolated fixture; the Compose profile has no host ports and no network, a loopback internal listener, nonroot UID 10001, 384 MiB cap, read-only filesystem. The required synthetic-only token file is not supplied: it must be an explicitly scoped private regular file owned by the runtime UID mode 0400. Do not supply existing owner, GitHub, OAuth, or shared platform tokens. The readiness check tests only private listener auth rejection. A complete authenticated MCP tool/resource check remains a separate runnable fixture gate.

Production migration is **not authorized by this source package**. Before deploying, independently review the real Docker base/image build, actual compatible dependency install, owner-only GitHub OAuth issuer and canonical resource binding, separately credentialed private proxy/runtime transport, ingress mapping, isolation, anonymous denial, exact app-tool discovery and rollback. The synthetic network-none configuration is not a production ingress solution, and its fixed internal credential is not mobile OAuth. No DNS, server, credential, service, store or external endpoint changes were made. No persistent personal state is needed while disconnected.

## Widget statistics boundary

The runtime receives no path from tool callers. An optional absolute local snapshot
path may be provided only by startup configuration (WAYPOINT_WIDGET_STATS_FILE);
the default is unset. The snapshot adapter validates file ownership, privacy and
freshness and leaves missing/stale stats unknown, never fabricating values. The
synthetic isolated Compose profile does not mount or configure any snapshot.
See runtime/widget_stats.README.md for the exact adapter contract.

A native widget would require a separate owner-authenticated, read-only HTTPS
JSON interface returning the same aggregate contract. No such route or public
listener is enabled here; the existing internal MCP route and credentials must
not be forwarded to a native client. Before that interface is designed/activated,
review dedicated owner authorization, resource audience, strict response projection,
freshness/unknown semantics, revocation, no cache of personal data and anonymous
denial. No reminder titles, IDs, credentials, remote actions or arbitrary paths.
