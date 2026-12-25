# Waypoint habits and Apple Reminders sync

## Product contract

Waypoint owns persistent habit definitions, daily occurrences, completion history,
and widget progress. Apple Reminders provides a synchronized `Habits` list.
The dashboard and widget must read the same server-side progress projection.
Preview examples are never imported as real habits or completions.

The server implementation, deployment configuration, and bridge source belong
in this repository. US2 runs storage, authenticated sync, and the progress API.
The server hosts a dedicated CalDAV `Habits` collection. Apple Reminders connects
to this account; Linux does not run EventKit. Existing iCloud lists are separate.

## Identity and updates

Each habit has an immutable Waypoint ID. Each scheduled occurrence has a stable
habit ID plus local date and schedule version. Persist the Reminders identifier
mapping separately; never match or merge by title alone. Creating the `Habits`
list is idempotent and records its identifier, without adopting unrelated lists.

Completion changes made in either Waypoint or the selected Reminders list sync
through versioned, idempotent mutations. Concurrent edits must return a conflict
for reconciliation rather than silently overwriting a newer change. Deleting a
reminder must not erase historical progress. Schedule changes apply prospectively.

## Progress

Today's total counts scheduled occurrences in the owner's configured timezone;
done counts their confirmed completions. Streak uses persisted daily history,
not the current Reminders list. Empty schedules, missing history, and unavailable
sync must remain distinct. The API reports observation and synchronization time.

## Deployed foundation

US2 runs the persistent progress API, authenticated dashboard tools, the private
CalDAV server, and a one-minute completion synchronization timer. Public collection
discovery succeeds with authentication and rejects anonymous access. The production
list contains the user-authorized test habit. Dashboard and widget API read the same progress projection.

## Remaining implementation and verification

- Habit recurrence, timed due dates, rescheduling and deletion propagation.
- Reminders-created task import and title synchronization have isolated fixture coverage; live deployment checks are recorded in the CalDAV README.
- Phone account setup and native widget authentication/refresh verification.
- Reconsent existing MCP clients to the explicit progress write scope.
- Tests for recurrence and offline replay.
- Live completion in Reminders reflected in Waypoint and the iPhone widget,
  followed by the reverse-direction check and persistence after restart.
