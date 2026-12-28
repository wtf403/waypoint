"""Narrow IPC schema, no secrets, provider discovery, or arbitrary RPC."""
import json,re
from datetime import date,datetime
V=1
CURRENT_V=2
MAX_FRAME=280000
MAX_LISTS=64
MAX_TASKS=200
KEYS={"id","list_id","title","due_date","completed","completed_at","parent_id"}
ALIAS=re.compile(r"(?:list|task)-[a-f0-9]{64}")
class Unavailable(ValueError):pass
# Closed vocabulary, never provider exceptions or content. Only a peer that
# matched the current selected consent set may receive a stage code.
SAFE_FAILURE_STAGES=frozenset(("provider_start","consent_changed","provider_catalog","provider_binding","request_invalid","provider_task","provider_task_result","response"))
class BridgeUnavailable(Unavailable):
    def __init__(self,stage):
        self.stage=stage if stage in SAFE_FAILURE_STAGES else None
        super().__init__("selected Reminders unavailable")
def raise_unavailable_reply(d,*,version=V):
    if exact(d,("schemaVersion","status","stage")) and type(d["schemaVersion"]) is int and d["schemaVersion"]==version and d["status"]=="unavailable" and type(d["stage"]) is str and d["stage"] in SAFE_FAILURE_STAGES:
        raise BridgeUnavailable(d["stage"])
    if exact(d,("schemaVersion","status")) and type(d["schemaVersion"]) is int and d["schemaVersion"]==version and d["status"]=="unavailable":
        raise BridgeUnavailable(None)
def need(ok):
    if not ok:raise Unavailable("selected Reminders unavailable")
def exact(x,fields):return type(x) is dict and set(x)==set(fields)
def alias(x,prefix):return type(x) is str and ALIAS.fullmatch(x) is not None and x.startswith(prefix+"-")
def scope(x):
    return type(x) in (tuple,list) and 1<=len(x)<=MAX_LISTS and all(alias(a,"list") for a in x) and len(set(x))==len(x)
def title(x):return type(x) is str and 0<len(x)<=256 and all(ord(c)>=32 and ord(c)!=127 for c in x)
def pairs(items):
    out={}
    for k,v in items:need(k not in out);out[k]=v
    return out
def bad(_):raise Unavailable()
def decode(b):
    need(type(b) is bytes and 0<len(b)<=MAX_FRAME)
    return json.loads(b.decode("utf-8"),object_pairs_hook=pairs,parse_constant=bad)
async def read_frame(reader):
    data=await reader.readline()
    need(data.endswith(b"\n"))
    return decode(data[:-1])
async def write_frame(writer,value):
    b=json.dumps(value,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
    need(len(b)<=MAX_FRAME)
    writer.write(b+b"\n");await writer.drain()
def result_payload(result):
    need(not result.is_error and len(result.content)==1 and result.content[0].type=="text")
    text=result.content[0].text
    need(type(text) is str)
    payload=decode(text.encode("utf-8"))
    need(type(payload) is dict and payload.get("source")=="pyicloud-owner-selected")
    return payload
def valid_catalog(c,*,current=False):
    names={"reminders.list_lists","reminders.list_tasks"}
    if current:names.add("reminders.list_current_records")
    need(len(c.tools)==len(names) and {t.name for t in c.tools}==names and
         all(t.annotations and t.annotations.read_only_hint is True and t.annotations.destructive_hint is False for t in c.tools))
    return c
def valid_lists(d,selected):
    need(scope(selected) and exact(d,("source","status","schema_version","items")) and d["source"]=="pyicloud-owner-selected" and d["status"]=="selected-binding" and type(d["schema_version"]) is int and d["schema_version"]==1)
    rows=d["items"];need(type(rows) is list and len(rows)==len(selected))
    need(all(exact(r,("id","title")) and alias(r["id"],"list") and title(r["title"]) for r in rows))
    need({r["id"] for r in rows}==set(selected))
    return d
def valid_tasks(d,lid):
    need(alias(lid,"list") and exact(d,("source","schema_version","list_id","hierarchy","items")) and d["source"]=="pyicloud-owner-selected" and type(d["schema_version"]) is int and d["schema_version"]==1 and d["list_id"]==lid and d["hierarchy"]=="verified-bounded-snapshot")
    rows=d["items"];need(type(rows) is list and len(rows)<=MAX_TASKS)
    need(all(exact(r,KEYS) and alias(r["id"],"task") and r["list_id"]==lid and title(r["title"]) and
      type(r["completed"]) is bool and (r["parent_id"] is None or alias(r["parent_id"],"task")) and
      (r["due_date"] is None or type(r["due_date"]) is str and len(r["due_date"])<=10) and
      (r["completed_at"] is None or r["completed"] and type(r["completed_at"]) is str and len(r["completed_at"])<=32) for r in rows))
    need(len({r["id"] for r in rows})==len(rows))
    return d

CURRENT_KEYS=KEYS|{"recurrence","due_source","completion_source"}
FREQUENCIES={"daily","weekly","monthly","yearly","hourly"}
def current_day(x):
    if x is None:return True
    if type(x) is not str or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",x) is None:return False
    try:return date.fromisoformat(x).isoformat()==x
    except ValueError:return False
def current_stamp(x):
    if x is None:return True
    if type(x) is not str or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z",x) is None:return False
    try:datetime.fromisoformat(x[:-1]+"+00:00");return True
    except ValueError:return False

def valid_current_records(d,lid):
    # Distinct v2 current records. Never adapt to the v1 completion/history API.
    need(alias(lid,"list") and exact(d,("source","list_id","schema_version","status","observation","coverage","occurrence_coverage","items"))
      and d["source"]=="pyicloud-owner-selected" and d["list_id"]==lid and type(d["schema_version"]) is int and d["schema_version"]==CURRENT_V
      and d["status"]=="ready" and d["observation"]=="current-provider-records"
      and d["coverage"]=="unknown" and d["occurrence_coverage"]=="unknown")
    rows=d["items"];need(type(rows) is list and len(rows)<=MAX_TASKS)
    parents={}
    for r in rows:
        need(exact(r,CURRENT_KEYS) and alias(r["id"],"task") and r["id"] not in parents and r["list_id"]==lid and title(r["title"])
             and type(r["completed"]) is bool and current_day(r["due_date"]) and current_stamp(r["completed_at"])
             and (r["completed_at"] is None or r["completed"])
             and (r["parent_id"] is None or alias(r["parent_id"],"task"))
             and r["completion_source"]=="provider-record-only"
             and r["due_source"]==("unavailable" if r["due_date"] is None else "provider-record"))
        rule=r["recurrence"]
        need(rule is None or (exact(rule,("kind","frequency","interval")) and rule["kind"]=="linked-rule"
             and type(rule["frequency"]) is str and rule["frequency"] in FREQUENCIES and type(rule["interval"]) is int and 1<=rule["interval"]<=10000))
        parents[r["id"]]=r["parent_id"]
    for task,parent in parents.items():
        seen={task}
        while parent is not None:
            need(parent in parents and parent not in seen);seen.add(parent);parent=parents[parent]
    return d
