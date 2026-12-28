"""Owner-manifest alias-only projection, explicit root deployment pipe.
Do not run in chat-facing terminal output; no account, names, tokens, or rows.
"""
import json,os,pwd
from reminders_mcp.owner_scope import STATE,load_selection
from pyicloud.services.reminders.models import RemindersList
from reminders_socket_wire import scope,V,need
need(os.geteuid()==pwd.getpwnam("reminders-mcp").pw_uid and os.geteuid()!=0)
_,selected=load_selection(STATE,RemindersList)
aliases=tuple(s.alias for s in selected);need(scope(aliases))
print(json.dumps({"schemaVersion":V,"selected":aliases},separators=(",",":")))
