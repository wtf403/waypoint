"""Optional owner-scoped Reminders read projection, no account or transport creation.

The selected-list aliases and an already authorized private MCP session come
only from reviewed server composition, never a tool argument. No PyiCloud
session files, credential, generic command, or network listener is accessed.
Current PyiCloud list/task snapshots do NOT certify habit/day coverage.
"""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import asyncio
import json
import re
from zoneinfo import ZoneInfo

MAX_LISTS=64
MAX_ITEMS=200
MAX_DAY_TOTAL=4096
DAY=re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
STAMP=re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z")
ALIAS=re.compile(r"(?:list|task)-[0-9a-f]{64}")
KEY=re.compile(r"[A-Za-z0-9_.:-]{1,128}")
FRESH_MS=60_000

def need(ok):
    if not ok:raise ValueError("unverified selected-list projection")

def exact(x,keys):return type(x) is dict and set(x)==set(keys)
def count(v,limit):return type(v) is int and 0<=v<=limit
def title(v):return type(v) is str and 0<len(v)<=256 and all(ord(c)>=32 and ord(c)!=127 for c in v)
def alias(v,prefix):
    return type(v) is str and ALIAS.fullmatch(v) is not None and v.startswith(prefix+"-")
def day(v):
    need(type(v) is str and DAY.fullmatch(v))
    d=date.fromisoformat(v);need(d.isoformat()==v);return d
def timestamp(v):
    need(type(v) is str and STAMP.fullmatch(v))
    return datetime.fromisoformat(v[:-1]+"+00:00")
def stamp(v):return v.astimezone(timezone.utc).isoformat().replace("+00:00","Z")
def clock():return datetime.now(timezone.utc)
def scope_valid(scope):
    return type(scope) is tuple and 0<len(scope)<=MAX_LISTS and len(set(scope))==len(scope) and all(alias(i,"list") for i in scope)
def default_part(status="unavailable"):return {"status":status}
def unavailable_tasks():return {"schemaVersion":1,"view":"tasks","items":default_part(),"aggregate":default_part()}

def _pairs(items):
    result={}
    for k,v in items:need(k not in result);result[k]=v
    return result

def response(result):
    """Exact single SDK JSON text result from the existing private MCP tools."""
    need(not result.is_error and len(result.content)==1)
    item=result.content[0];need(item.type=="text" and type(item.text) is str and len(item.text.encode("utf-8"))<=262144)
    def bad(_):raise ValueError("invalid constant")
    x=json.loads(item.text,object_pairs_hook=_pairs,parse_constant=bad)
    need(type(x) is dict and x.get("source")=="pyicloud-owner-selected")
    return x

@dataclass(frozen=True)
class OpenItems:
    scope:tuple
    observed_at:datetime
    time_zone:str
    rows:tuple
    truncated:bool
    tree:dict|None=None  # optional locally validated selected-list graph

class SelectedListMcpReader:
    """Read-only adapter for an already initialized, independently authorized C2C session."""
    def __init__(self, session, selected_scope, zone, *, now=clock):
        need(scope_valid(selected_scope))
        ZoneInfo(zone);self._session=session;self._scope=selected_scope;self._zone=zone;self._now=now

    async def read(self):
        try:return await asyncio.wait_for(self._read(),timeout=12)
        except Exception:return None # no retry, no account data or error detail logging

    async def _read(self):
        start=self._now()
        catalog=(await self._session.list_tools()).tools
        need(len(catalog)==2 and {t.name for t in catalog}=={"reminders.list_lists","reminders.list_tasks"})
        need(all(t.annotations is not None and t.annotations.read_only_hint is True and
                 t.annotations.destructive_hint is False for t in catalog))
        lists=response(await self._session.call_tool("reminders.list_lists",{}))
        need(exact(lists,("source","status","schema_version","items")) and lists["status"]=="selected-binding" and type(lists["schema_version"]) is int and lists["schema_version"]==1)
        rows=lists["items"];need(type(rows) is list and len(rows)==len(self._scope))
        titles={}
        for row in rows:
            need(exact(row,("id","title")) and alias(row["id"],"list") and title(row["title"]) and row["id"] not in titles)
            titles[row["id"]]=row["title"]
        need(set(titles)==set(self._scope)) # refuse BEFORE any list task calls
        owner_zone=ZoneInfo(self._zone);today=start.astimezone(owner_zone).date()
        found=[];ids=set();graph=[];tree_ok=len(self._scope)<=30;node_count=0
        for lid in self._scope:
            payload=response(await self._session.call_tool("reminders.list_tasks",{"list_id":lid}))
            need(exact(payload,("source","schema_version","list_id","hierarchy","items")) and
                 type(payload["schema_version"]) is int and payload["schema_version"]==1 and payload["list_id"]==lid and
                 payload["hierarchy"]=="verified-bounded-snapshot")
            tasks=payload["items"];need(type(tasks) is list and len(tasks)<=MAX_ITEMS)
            parents={};nodes=[]
            for row in tasks:
                need(exact(row,("id","list_id","title","due_date","completed","completed_at","parent_id")) and
                     alias(row["id"],"task") and row["id"] not in ids and row["list_id"]==lid and title(row["title"]) and
                     type(row["completed"]) is bool and (row["completed_at"] is None or row["completed"]) and
                     (row["parent_id"] is None or alias(row["parent_id"],"task")))
                due=day(row["due_date"]) if row["due_date"] is not None else None
                if row["completed_at"] is not None:timestamp(row["completed_at"])
                ids.add(row["id"]);parents[row["id"]]=row["parent_id"]
                group="undated" if due is None else ("overdue" if due<today else ("today" if due==today else "upcoming"))
                node_count+=1
                if node_count>120:tree_ok=False
                if tree_ok:
                    nodes.append({"key":row["id"],"parentKey":row["parent_id"],"title":row["title"],"dueDate":row["due_date"],"group":group,"done":row["completed"]})
                if not row["completed"]:
                    found.append({"title":row["title"],"listTitle":titles[lid],"dueDate":row["due_date"],"group":group})
            for task,parent in parents.items():
                seen={task}
                while parent is not None:
                    need(parent in parents and parent not in seen);seen.add(parent);parent=parents[parent]
                    if len(seen)>9:tree_ok=False
            if tree_ok:graph.append({"key":lid,"title":titles[lid],"nodes":nodes})
        end=self._now()
        need(start<=end and end.astimezone(owner_zone).date()==today and (end-start).total_seconds()*1000<FRESH_MS)
        order={"overdue":0,"today":1,"upcoming":2,"undated":3}
        found.sort(key=lambda r:(order[r["group"]],r["dueDate"] or "",r["listTitle"],r["title"]))
        # Observation begins with the first selected read. Do not claim more
        # coverage than the provider or extend freshness by the round trip.
        # Graph means the whole bounded returned node set passed local same-list
        # parent validation. It does NOT prove account/list or recurrence/day
        # coverage. Do not emit incomplete/partial trees on graph-size limits.
        tree={"schemaVersion":1,"kind":"verified-selected-list-graph","lists":graph} if tree_ok else None
        if tree is not None and len(json.dumps(tree,ensure_ascii=True).encode())>65_536:tree=None
        return OpenItems(self._scope,start,self._zone,tuple(found[:30]),len(found)>30,tree)

@dataclass(frozen=True)
class CoverageEvidence:
    """TRUSTED server-injected evidence from a reviewed coverage producer.

    Not a type deserialized from reminder tool responses. PyiCloud's current
    selected-list snapshots cannot construct this evidence. The producer must
    verify exact selected-list membership, complete schedule/day universe,
    stable habit keys, explicit no-schedule facts, and freshness independently.
    complete_habit_keys is None when that per-habit universe is not proven.
    """
    selected_scope:tuple
    aggregate:dict
    history:dict|None=None
    complete_habit_keys:tuple|None=None

def _age(observed,now,zone):
    need(observed<=now and observed.astimezone(ZoneInfo(zone)).date()==now.astimezone(ZoneInfo(zone)).date())
    remaining=900_000-int((now-observed).total_seconds()*1000)
    need(remaining>0);return remaining

def _aggregate(proof,scope,zone,progress,now):
    need(type(proof) is CoverageEvidence and scope_valid(scope) and proof.selected_scope==scope)
    a=proof.aggregate
    need(exact(a,("schemaVersion","timeZone","lastSyncedAt","streak","days")) and type(a["schemaVersion"]) is int and a["schemaVersion"]==1 and a["timeZone"]==zone and
         (a["streak"] is None or count(a["streak"],36500)))
    observed=timestamp(a["lastSyncedAt"]);ttl=_age(observed,now,zone)
    today=now.astimezone(ZoneInfo(zone)).date()
    ds=a["days"];need(type(ds) is list and len(ds)<=365)
    mapped={}
    for entry in ds:
        need(type(entry) is dict)
        d=day(entry.get("date"));s=entry.get("state")
        need(0<=(today-d).days<=364 and d not in mapped)
        if s in ("unknown","unscheduled"):need(exact(entry,("date","state")))
        else:
            need(s=="covered" and exact(entry,("date","state","done","total")) and count(entry["done"],MAX_DAY_TOTAL) and count(entry["total"],MAX_DAY_TOTAL) and 0<entry["total"] and entry["done"]<=entry["total"])
        mapped[d]=dict(entry)
    # Missing days stay unknown; no invented counts or schedule. Current
    # independently verified aggregate must agree with existing progress if
    # provided, otherwise not mix incomparable calendars/schedules.
    current=mapped.get(today,{"date":today.isoformat(),"state":"unknown"})
    if progress is not None:
        stats=progress["stats"];habits=progress["habits"]
        need(stats["date"]==today.isoformat() and stats["timezone"]==zone and type(habits) is list)
        if current["state"]!="unknown":
            n=current.get("total",0);done=current.get("done",0)
            need(stats["scheduled_total"]==n and stats["done"]==done and len(habits)==n and
                 all(type(h["done"]) is bool and h["day"]==stats["date"] for h in habits) and
                 sum(h["done"] for h in habits)==done and len({h["id"] for h in habits})==n)
        if a["streak"] is not None and stats["streak_days"] is not None:need(a["streak"]==stats["streak_days"])
    mapped[today]=current
    safe={"schemaVersion":1,"timeZone":zone,"lastSyncedAt":a["lastSyncedAt"],"streak":a["streak"],
          "days":[mapped[k] for k in sorted(mapped)]}
    return safe,mapped,today,ttl

def _history(proof,aggregate,mapped,today,ttl,progress):
    h=proof.history;keys=proof.complete_habit_keys
    need(progress is not None and type(keys) is tuple and 1<=len(keys)<=30 and len(set(keys))==len(keys) and
         all(type(k) is str and KEY.fullmatch(k) is not None for k in keys))
    need(exact(h,("schemaVersion","coverage","timeZone","lastSyncedAt","expiresInMs","firstDate","lastDate","rows")) and
         type(h["schemaVersion"]) is int and h["schemaVersion"]==1 and h["coverage"]=="verified-selected-lists" and
         h["timeZone"]==aggregate["timeZone"] and h["lastSyncedAt"]==aggregate["lastSyncedAt"] and
         count(h["expiresInMs"],900_000) and h["expiresInMs"]>0)
    first=day(h["firstDate"]);last=day(h["lastDate"]);need(last==today and 0<=(last-first).days<=364)
    dates=[first+timedelta(days=i) for i in range((last-first).days+1)]
    rows=h["rows"];need(type(rows) is list and len(rows)==len(keys))
    safe=[];seen=set();day_states={d:[] for d in dates};current=Counter()
    for row in rows:
        need(exact(row,("key","title","days")) and row["key"] in keys and row["key"] not in seen and title(row["title"]))
        seen.add(row["key"])
        entries=row["days"];need(type(entries) is list and len(entries)==len(dates))
        copy=[]
        for d,entry in zip(dates,entries):
            need(exact(entry,("date","state")) and entry["date"]==d.isoformat())
            s=entry["state"];need(s in ("unknown","unscheduled","completed","missed","pending"))
            need(s!="pending" or d==today);need(s!="missed" or d<today)
            day_states[d].append(s);copy.append(dict(entry))
            if d==today and s in ("completed","pending"):current[(row["title"],s=="completed")]+=1
        safe.append({"key":row["key"],"title":row["title"],"days":copy})
    need(seen==set(keys))
    for d,states in day_states.items():
        row=mapped.get(d,{"state":"unknown"})
        if row["state"]=="unknown":need(all(s=="unknown" for s in states))
        elif row["state"]=="unscheduled":need(all(s=="unscheduled" for s in states))
        else:need("unknown" not in states and states.count("completed")==row["done"] and len(states)-states.count("unscheduled")==row["total"])
    need(current==Counter((r["title"],r["done"]) for r in progress["habits"]))
    return {**h,"expiresInMs":min(h["expiresInMs"],ttl),"rows":safe}

def project_progress(progress,proof,scope,zone,*,now=None):
    """Independent aggregate fallback; invalid/missing row proof does not poison it."""
    if progress is None:return {"status":"disconnected"}
    result={"status":"ready",**progress}
    try:aggregate,mapped,today,ttl=_aggregate(proof,scope,zone,progress,now or clock())
    except Exception:return result # preserve original valid legacy response; no claimed coverage
    result["reminders"]=aggregate
    try:result["habitHistory"]=_history(proof,aggregate,mapped,today,ttl,progress)
    except Exception:pass # OMIT entirely, never emit invalid/null optional extension
    return result

def project_tasks(items,proof,scope,zone,*,now=None):
    """Open items and aggregate have independent availability and freshness."""
    result=unavailable_tasks();now=now or clock()
    if type(items) is OpenItems:
        try:
            need(scope_valid(scope) and items.scope==scope and items.time_zone==zone and items.observed_at<=now)
            ttl=FRESH_MS-int((now-items.observed_at).total_seconds()*1000)
            if ttl<=0 or items.observed_at.astimezone(ZoneInfo(zone)).date()!=now.astimezone(ZoneInfo(zone)).date():
                result["items"]=default_part("stale")
            else:
                result["items"]={"status":"ready","observedAt":stamp(items.observed_at),"timeZone":zone,"expiresInMs":ttl,
                                 "coverage":"unknown","rows":[dict(r) for r in items.rows],"truncated":items.truncated}
                if items.tree is not None:result["items"]["tree"]=items.tree
        except Exception:pass
    try:
        aggregate,mapped,today,ttl=_aggregate(proof,scope,zone,None,now)
        current=mapped[today]
        if current["state"]!="unknown":
            result["aggregate"]={"status":"ready","observedAt":aggregate["lastSyncedAt"],"timeZone":zone,"expiresInMs":ttl,
                                 "done":current.get("done",0),"total":current.get("total",0),"streakDays":aggregate["streak"]}
    except Exception:pass
    return result
