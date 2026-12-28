"""Narrow IPC schema, no secrets, provider discovery, or arbitrary RPC."""
import json,re
V=1
MAX_FRAME=280000
MAX_LISTS=64
MAX_TASKS=200
KEYS={"id","list_id","title","due_date","completed","completed_at","parent_id"}
ALIAS=re.compile(r"(?:list|task)-[a-f0-9]{64}")
class Unavailable(ValueError):pass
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
def valid_catalog(c):
    need(len(c.tools)==2 and {t.name for t in c.tools}=={"reminders.list_lists","reminders.list_tasks"} and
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
