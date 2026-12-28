# Parked server current-day check-in gate

Source-only, default off; no existing route, tool, store, scope, consent,
authorization or app artifact is modified. The existing React Home matrix
renders past days as disabled non-button gray markers and only exposes a
current-day toggle when a separate writer is supplied (currently demo only).
The existing native `WaypointNativeHabitCompletion` confirms an exact current
selected record, owner/source/list, current home civil day and version-like
record identity before mutation, with a one-use 60-second confirmation.

The actual server `sync/runtime/server.py::habit_complete` checks the existing
`PROGRESS_WRITE` context but `ProgressStore.complete` validates only a civil
date and CAS version, not that the date is today. An eventual web writer must
not rely on the disabled UI alone to protect prior/future days. This optional
pure guard is a review prerequisite before any separate web/native service
write release. It narrows, does not replace, the existing authorized operation.

`current_checkin_allowed` accepts only a request whose exact target, version,
raw requested check-in boolean and actor/session/request references match a
fresh independently verified owner and one-use explicit confirmation, with
existing exact progress read/write scopes, current owner-selected role and
mapping revision and an independently verified existing scheduled occurrence.
The exact approved storage identity, source binding, opaque list alias
namespace, selected list alias, stable occurrence reference and role must
match across all three trusted records (current owner context, explicit
confirmation, and current scheduled occurrence). The existing local store's
`habit_id + day` key (and row version) cannot establish those identities, nor
can display titles, current role tags or provider record IDs alone. An actual
independent storage/selector/occurrence authority and complete scheduling
evidence are prerequisites, not constructed here. No path, provider value or
raw account/list identity may be supplied by the caller.
The approved IANA home zone must match all trusted contexts. Both the actual
current day and the confirmation day in that zone must equal the request and
occurrence day; DST uses the zone calendar, never fixed offsets, UTC fallback,
sleep onset or a client-selected date. Missing, malformed, expired, mismatched,
no-op and prior/future days fail closed. The proposed confirmation lifetime is
no more than 60 seconds, matching the existing native bound; expiry cannot
exceed that of the verified current context. The confirmation's original
trusted clock epoch, wall and suspend-accounting monotonic clock sample must
match the current clock epoch, and the current trusted wall/monotonic samples
must be at or after the last independently recorded per-request high-water
samples and the original confirmation. Monotonic elapsed time must be less
than the original approved confirmation lifetime (itself at most 60 seconds),
also if wall time changed. Clock rollback, missing
watermark or process/boot restart invalidates the confirmation; never renew
old epochs, anchors or deadlines. The caller must independently interpret
confirmation and authenticated actor identity. A Python dataclass,
caller role value, generic `PROGRESS_WRITE`, bare version, widget grant, or
unverified provider snapshot is not a trusted authority or schedule record.

Legacy, Good and Bad are exact role tags only. Max’s confirmed product
meaning is **checked Bad = happened, not avoided**. Track genuinely observed
Bad events separately; unknown/unanswered remain distinct, unchecked or
absent never proves avoidance, and Bad never counts as positive Good progress.
No retrospective reattribution or score is computed in this gate; it never
interprets raw current provider completion as an occurrence or assigns a role.
Current provider records have unknown occurrence coverage and
cannot implement `CurrentScheduledOccurrence`. The actual trusted selected
role mapping, complete scheduled-day evidence, existing current occurrence
identity and version read and explicit owner write decision remain HOLD.

Before activation: verify the genuine existing current scope/owner/session,
request-bound explicit confirmation and same currently approved mapping;
read the exact authorized scheduled occurrence/version, then revalidate the
fresh authorization, source/store/list/occurrence binding, role, current
civil day, wall and suspend-accounting monotonic clocks, same original clock
epoch, previous private clock watermark and exact target under the same
transaction that consumes the one-use request and applies existing CAS. The
future authority must atomically retain/advance the per-request clock
watermark without extending its original deadline, and fail closed on any
clock rollback, epoch loss/restart or invalidation. No blind retry/reopen or
automatic cross-day action. An uncertain outcome needs
separate read-only reconciliation. This pure predicate reserves no action,
creates no schema/authority, grants no writer, computes no score and imports
no provider or runtime. Retain the existing local native and server behavior
unchanged until the full narrowly reviewed gate is independently accepted.
Legacy source, prior-day UI, pending role contract, existing coverage and all
hosted/desktop/demo artifacts remain byte-exact. No deployment or data read.
