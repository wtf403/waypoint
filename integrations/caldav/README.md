# Server-hosted Habits list

This integration uses a dedicated CalDAV account for Apple Reminders. It is not
an iCloud private API client and does not move or adopt existing iCloud lists.
Apple Reminders supports adding a CalDAV account with Reminders enabled.

The pinned Radicale server stores a VTODO collection named `Habits`. Configuration
binds only to loopback, uses a systemd-delivered password-hash file, and restricts
users to their own collection. The service state directory is private. HTTPS
ingress and account provisioning are required before phone setup; none is enabled
by merely adding these source files.

The account password must be generated and delivered privately, never committed
or logged. Its hash belongs in `/etc/waypoint-caldav/users`; the service receives
that file with `LoadCredential`. This password is separate from GitHub and the
Waypoint OAuth credentials.

## Verification

Create an isolated virtual environment and install `requirements.lock`, then run
`python integrations/caldav/fixture_check.py` from the repository root. It starts
a temporary authenticated server and tests collection creation, VTODO creation,
completion, ETag-based conflict rejection and cross-owner denial. It uses only
fictional records and removes all storage afterward.

## Synchronization and remaining work

The completion synchronizer persists a baseline per occurrence, derives stable
UIDs, and uses conditional ETag writes and Waypoint occurrence versions. The
fixture verifies creation, completion and titles in both directions, retries,
notes preservation, deletion and title conflicts. Reminders-created tasks are
imported by immutable UID and retain their server-assigned resource URL.
Undated tasks enter Waypoint on their first import date. Recurring tasks, timed
due dates, rescheduling and deletion propagation still require implementation;
unsupported tasks are counted rather than silently converted.

The service and one-minute sync timer are deployed on US2. The authenticated
public collection is `https://waypoint.403.wtf/caldav/waypoint/habits/`.
The user-authorized `Test habit` is scheduled for 2026-12-25 and left incomplete
after a verified public-HTTPS completion round trip. Phone account setup and
actual Reminders/widget verification remain pending.

`profile.py` creates a private Apple account profile from the protected account
JSON using exclusive creation and mode 0600. The profile contains an account
password and must be delivered privately, never committed or served publicly.

References:

- https://radicale.org/v3.html
- https://support.apple.com/en-ie/guide/iphone/iph8739025dd/27/ios/27

The progress runtime and sync worker read the shared owner timezone from
`/etc/waypoint-progress/environment` on US2 (currently `Asia/Riyadh`). This keeps
undated imports and daily widget progress on the same local calendar day.
