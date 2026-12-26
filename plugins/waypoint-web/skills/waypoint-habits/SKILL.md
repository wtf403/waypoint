---
name: waypoint-habits
description: Review daily habits, streaks, and confirmed habit progress in Waypoint; plan or record an explicit habit change only with authorization and confirmation. Use for habits, not calendar meetings or general reminders.
---

# Habits

1. Identify the requested habit and day or date range. Use the user's timezone; ask only if an ambiguity changes the result.
2. Check the existing authorized Waypoint app's available tools. The Habits tab uses the `today` view; its read-only client contract is UI-only and returns confirmed scheduled habits or an explicit disconnected state. Do not call it through the model, an arbitrary HTTP endpoint, shell, or another integration if it is not an allowed model-visible tool. If no suitable read tool is exposed here, direct the user to the Waypoint Habits tab or summarize only records they explicitly provided.
3. Read only the requested habit/day and minimal necessary progress fields. Separate scheduled, complete, missed, and unknown; missing data is not zero or incomplete.
4. For a requested change, prepare the exact habit, day and operation. If scheduling or setting completion is actually available in an authorized interface, ask for explicit confirmation of those details before making the change. Require the actual write grant and current version for a completion update; canonical read-only access is not write authorization. Do not silently repeat a change on a stale version or guess the result.
5. Report the provider, date, verified completion and any unknown/disconnected status. Only report saved after a successful verified response. Never claim conversation text changed dashboard data.
