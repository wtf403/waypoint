# Native widget statistics contract (v1)

This local, read-only adapter is disconnected by default. It does not read
Apple Reminders directly, require a login, start a timer, upload data, or
define a public endpoint. The owner must authorize an independent producer
to read a selected reminder list and atomically publish an aggregate into
a dedicated directory accessible only to the Waypoint runtime identity.

## Input and response

The configured, canonical absolute path is selected once by trusted server
startup, **never** passed by a caller. The parent directory must be owned by
the runtime UID with mode 0700, and the snapshot must be a regular single-link
file with the same UID, mode 0600, at most 4 KiB, without symlinks. This is a
trusted local producer boundary, not cryptographic verification of the
underlying Apple data.

The minimal exact object keys, shown as a **synthetic, non-ingestible**
example (no actual user statistics):

```json
{
  "schemaVersion": 1,
  "kind": "waypoint.widget-stats",
  "source": "selected-reminders",
  "availability": "ready",
  "observed_at": "2027-01-01T10:00:00Z",
  "date": "2027-01-01",
  "timezone": "Europe/Moscow",
  "scheduled_total": 16,
  "done": 8,
  "streak_days": null,
  "state": "in_progress",
  "synthetic": true
}
```

Only an authorized source may produce a real snapshot with `synthetic:false`.
The reader rejects synthetic input even when everything else is valid.
No title, personal identifier, reminder ID, notes, access token, arbitrary
command or SQL is accepted. No inference of streak from today's count.

- `availability`: ready, unavailable, stale.
- Ready: observed_at is UTC ISO-8601 (Z, optional ≤6-digit fractional seconds);
  timezone is IANA zone; date must match the observed local day and the
  current local day. Observations from the future are invalid. Maximum
  age is 900 seconds.
- Counts: integer 0–4096, done ≤ scheduled_total. Confirmed streak is an
  integer 0–36500 or null if not known. A zero streak is only from the
  authorized source, never inferred. Zero scheduled is valid but
  does **not** imply a completed day; state is unknown.
- State: complete (positive total and done equals total), in_progress
  (0 < done < total), not_started (positive total and done is zero), unknown
  (empty schedule or nonready).
- Nonready: all six date/time/count fields must be null, state unknown.
  Stale data is hidden rather than shown as a real zero.

The response omits `source`, otherwise uses these same typed keys, with
`synthetic:false` always. Invalid/missing data returns unavailable with nulls,
not a fabricated score. Valid expired data returns stale with nulls.
A consumer must display unknown counts and nullable streak as unavailable,
not zero. The adapter does not retain a prior snapshot or a user's records.

## Integration

`get_widget_stats(snapshot_path=None)` returns an unavailable default;
an explicit deployment-approved snapshot path may later be injected at
server construction. The MCP/HTTP/native widget transport and separate
read authorization are separate work. The producer must be opt-in,
scope-selected and independently authorized; data freshness/provenance
and cross-device write authentication are not established by this module.
Do not enable a public data route or use the synthetic example as a real
snapshot. No real Apple connection, transport, service rollout, or native
widget installation has been verified here.
