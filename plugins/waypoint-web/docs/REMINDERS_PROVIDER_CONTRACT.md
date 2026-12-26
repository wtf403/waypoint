# Reminders client contract

This standalone client defaults to disconnected. It does not configure a reminder provider, enroll an account, or provide a write action. The UI shows only a verified, separately authorized selected-list projection supplied by its host after an explicit user action. Directory discovery is not authorization.

## Read-only display states

- A disconnected response contains no records. Unavailable or stale data is unknown, not an empty or zero list.
- Selected-list item and aggregate snapshots are independently fresh. Ready snapshots carry a UTC observation, provider civil timezone, bounded remaining freshness, and exact data fields.
- Flat rows contain title, list title, civil due date or null, and group (overdue, today, upcoming or undated) as of the provider's observed day, not the browser timezone. The displayed observation date and limited coverage are explicit. A truncated flat projection is capped at 30 returned rows; a malformed projection is withheld.
- The optional selected-list hierarchy uses opaque local aliases, explicit parent relationships, and recorded completion. Duplicate/cyclic/orphan/cross-list links and invalid due date/groups are rejected; an invalid graph does not replace independently validated flat rows. Raw provider identifiers are never display aliases.
- A separately fresh aggregate is selected-list, snapshot-day only, not account-wide data. A zero aggregate does not prove that no other reminders exist. No pending or missing value is inferred as completed.
- Data expires on a monotonic deadline, and transitions to disconnected, loading, hidden, or closed do not display prior records. List expansion is local; no native write button is configured.

A future host integration must verify the actual registered provider and individual account/list scope, supported read capability, data minimization, current consent and disconnect behavior before returning a real snapshot. The frontend schema does not confer provider access. Any later real write requires a separate authorized action and explicit user confirmation. Test using fictional selected-list data; a successful client build is not a web or mobile provider authorization.
