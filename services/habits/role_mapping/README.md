# Parked owner-selected Good/Bad habit roles

Source-only, default off. The Home habits matrix is already distinct from
Reminders: its source is `waypoint.progress`, historical rows have no write
control and gray markers, and its checked current day is editable only with
an explicit independently supplied writer (currently fictional demo only).
The canonical MCP UI currently hides saved local progress without certified
Reminders coverage; retain the existing reviewed `saved-progress.patch` for
an eventual separately accepted UI release instead of copying it here. The
standalone owner recipe uses that patch but its transport remains disconnected.

## Concrete role mismatch

`DesignatedHabitsMapping` in the optional native reader currently accepts
one exact selected alias; `ReminderSelection` in the optional Calendar/Today
projector excludes one exact alias in the same provider namespace. They
cannot faithfully represent Good and Bad as two distinct habits lists. If
one list were selected as Habits and the other treated as a task list, the
latter could be wrongly shown in Calendar. The live or parked single-alias
contracts, existing service and actual owner configuration stay unchanged.
There is no title matching (`Good`, `Bad`, `Habit`), guessed alias, list
discovery, broad account-wide fallback or conversion of the old choice to Good.

`role_selection.py` is a pure, optional internal classification contract. A
future, independently reviewed owner-selection authority must supply the
existing verified owner, binding namespace, exact authorized Habits alias
set and current choice revision, along with the genuine owner-selected
mapping and expiry. No request JSON, display title, generic login or token,
caller Boolean, old manifest or this Python type is proof of that authority.
No default selection exists. The old one-alias choice can only be represented
as `legacy`; it does not silently acquire a second role or new meaning. New
dual mode requires an explicit choice of both distinct already-authorized
aliases, one Good and one Bad, in the current exact selected list set. A
missing/malformed, changed revision/account/namespace/scope or expired choice
is unavailable, rather than guessed. Role mappings and the returned partition
are immutable; a future caller must obtain fresh authorized context on every
read, including after resume. This helper is not a grant or read lease.

- **Habits display:** classify only the explicitly designated role aliases;
  any other selected reminder stays outside Home habits. A future private
  display may label the rows Good, Bad or Legacy; no raw alias, provider ID,
  consent reference or account identity is sent to the app. Current record
  completion is a record check-in only, not an occurrence completion. V2
  record/occurrence coverage remains unknown. Absent dates are Unknown, not
  missed or completed; no generated recurrence, history, streak or aggregate.
  Positive Good progress still requires separately certified scheduled Good
  occurrences and completion evidence. No Bad row enters that numerator.
- **Calendar exclusion:** use the already authorized exact selected Calendar
  Reminders subset, matching owner, alias namespace and current habit
  designation revision. Exclude the intersection with the verified role
  aliases (legacy one, or both Good and Bad). A valid empty intersection is
  meaningful; `None` means unavailable and the future projector must not
  claim `habitsExcluded`. V1 flat records with titles but no exact aliases
  remain unsuitable; do not infer a role from names or reread a provider to
  filter Calendar. No other Calendar event/projection semantics change.

## Confirmed product meaning: checked Bad = happened

Max explicitly chose **CHECKED BAD = HAPPENED (not avoided)**. A verified
observed Bad check-in records that the behavior occurred. Track observed Bad
events separately; never count them as positive Good progress, and never
interpret an unchecked, absent, unknown or unanswered Bad entry as successful
avoidance. Preserve those unknown/unanswered historical states distinctly. No
invented recurrence or retrospective reattribution. A current provider
record's completion bit alone is still not certified occurrence/day evidence.

`BAD_CHECKED_MEANING` records this product meaning only. It does not admit
actual records, choose a list, approve access or emit a Bad score/denominator
or overall score. A future Bad event count must use genuinely observed,
verified occurrences only. Good scheduled completion evidence and actual
read/write/role selection remain independently gated. A current-day edit
requires a separately verified owner writer, exact role, actual home civil
day, current record/version and explicit user interaction. This patch
provides no writer, API, authorization scope, host, UI import, provider
connection, live grant, data, fixture, build or deployment. Existing legacy
owner/mapping references retain the same lexical contract including dot and
colon; a new dual choice requires a genuinely current reviewed mapping
revision, never inferred from a legacy alias or renamed display title.
The original legacy assembly, desktop/MCP/owner/demo artifacts and existing
coverage/Calendar semantics are untouched. Actual role choice and read
acceptance remain independently gated; no package install or actual provider
read was performed for this source review.
