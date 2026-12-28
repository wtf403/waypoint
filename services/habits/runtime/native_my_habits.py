"""Source-only My Habits reader. No account grant, route registration or listener.

A reviewed native issuer must supply an authenticated, request-bound, dedicated
capability; never parse owner/list/scope from the request. The selected mapping
is trusted server configuration accepted separately by its owner. The current
widget.stats.read grant is deliberately insufficient.
"""
from __future__ import annotations
import asyncio,json,re
from dataclasses import dataclass
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from reminders.runtime.reminders_binding import (
    alias,day,exact,need,response,scope_valid,stamp,timestamp,title,
)

PATH="/api/native/habits/v1/snapshot"
AUDIENCE="waypoint-native-habits"
SCOPE="habits.selected.read"
KIND="waypoint.my-habits"
MAX_ROWS=80
MAX_TITLE_BYTES=256
FRESH_MS=60_000
KEY=re.compile(r"[A-Za-z0-9_.:-]{1,128}")
HEADERS={"cache-control":"private, no-store","content-type":"application/json","x-content-type-options":"nosniff"}
def opaque(value):return type(value) is str and KEY.fullmatch(value) is not None
def status(value):return {"schemaVersion":1,"kind":KIND,"status":value}
def clock():return datetime.now(timezone.utc)

@dataclass(frozen=True)
class NativeHabitsContext:
    owner_ref:str
    mapping_ref:str
    scopes:frozenset[str]
    audience:str
    expires_at:int
    authenticated:bool=False
    request_bound:bool=False

@dataclass(frozen=True)
class DesignatedHabitsMapping:
    """Trusted owner-selected list alias, NOT an inferred display title or index."""
    owner_ref:str
    mapping_ref:str
    selected_scope:tuple
    designated_alias:str
    time_zone:str
    expires_at:int
    explicitly_confirmed:bool=False

def verify_context(c,now):
    return type(c) is NativeHabitsContext and c.authenticated is True and c.request_bound is True and \
        opaque(c.owner_ref) and opaque(c.mapping_ref) and type(c.scopes) is frozenset and c.scopes==frozenset((SCOPE,)) and \
        c.audience==AUDIENCE and type(c.expires_at) is int and 0<c.expires_at-now.timestamp()<=300

def verify_mapping(m,c,now):
    if type(m) is not DesignatedHabitsMapping or m.explicitly_confirmed is not True or not verify_context(c,now):return False
    try:ZoneInfo(m.time_zone)
    except Exception:return False
    return m.owner_ref==c.owner_ref and m.mapping_ref==c.mapping_ref and scope_valid(m.selected_scope) and \
        alias(m.designated_alias,"list") and m.designated_alias in m.selected_scope and \
        type(m.expires_at) is int and m.expires_at>now.timestamp()

class MyHabitsBinding:
    """No default entry point. Future composition injects the existing protected
    socket connection (not a user-selectable transport) and verified mapping source.

    The bridge opens the *existing exact selected manifest* and validates its
    catalog/list metadata. It then reads ONE designated alias, not every list and
    not a generic Reminders view. The response never contains provider aliases,
    list titles, notes, account IDs, completion timestamp or other records.
    """
    def __init__(self,mapping_provider=None,open_selected_session=None,*,now=clock):
        if (mapping_provider is None)!=(open_selected_session is None):raise ValueError("incomplete My Habits composition")
        if mapping_provider is not None and (not callable(mapping_provider) or not callable(open_selected_session)):raise ValueError("invalid My Habits composition")
        self._mapping=mapping_provider;self._open=open_selected_session;self._now=now

    async def native_get(self,method,path,*,context=None,body_present=False):
        # Actual deployment must use the existing first-party HTTPS gateway;
        # no query arguments or body may choose the provider/list/scope.
        if self._mapping is None or path!=PATH:return 404,status("disconnected"),HEADERS.copy()
        if method!="GET":return 405,status("unavailable"),{**HEADERS,"allow":"GET"}
        if body_present is not False:return 400,status("unavailable"),HEADERS.copy()
        if not verify_context(context,self._now()):return 401,status("unauthorized"),HEADERS.copy()
        try:
            m=self._mapping()
            if m is None:return 200,status("unmapped"),HEADERS.copy()
            if not verify_mapping(m,context,self._now()):return 401,status("unauthorized"),HEADERS.copy()
            payload=await asyncio.wait_for(self._read_one(m,context),timeout=10)
            return 200,payload,HEADERS.copy()
        except Exception:
            # No provider retries, exception details, account or record data in logs.
            return 200,status("unavailable"),HEADERS.copy()

    async def _read_one(self,m,c):
        start=self._now()
        need(verify_mapping(m,c,start))
        zone=ZoneInfo(m.time_zone);today=start.astimezone(zone).date()
        async with self._open(m.selected_scope) as session:
            catalog=(await session.list_tools()).tools
            need(len(catalog)==2 and {t.name for t in catalog}=={"reminders.list_lists","reminders.list_tasks"})
            need(all(t.annotations is not None and t.annotations.read_only_hint is True and
                t.annotations.destructive_hint is False for t in catalog))
            # On the existing bridge this is the cached, validated open reply.
            lists=response(await session.call_tool("reminders.list_lists",{}))
            need(exact(lists,("source","status","schema_version","items")) and lists["status"]=="selected-binding" and
                 type(lists["schema_version"]) is int and lists["schema_version"]==1)
            rows=lists["items"];need(type(rows) is list and len(rows)==len(m.selected_scope))
            need(all(exact(r,("id","title")) and alias(r["id"],"list") and title(r["title"]) for r in rows))
            need({r["id"] for r in rows}==set(m.selected_scope))
            # No heuristic name matching, no position or list discovery.
            need(self._mapping()==m and verify_mapping(m,c,self._now()))
            payload=response(await session.call_tool("reminders.list_tasks",{"list_id":m.designated_alias}))
            need(exact(payload,("source","schema_version","list_id","hierarchy","items")) and
                 type(payload["schema_version"]) is int and payload["schema_version"]==1 and
                 payload["list_id"]==m.designated_alias and payload["hierarchy"]=="verified-bounded-snapshot")
            items=payload["items"];need(type(items) is list and len(items)<=MAX_ROWS)
            parents={};parents_and_titles=[]
            for row in items:
                need(exact(row,("id","list_id","title","due_date","completed","completed_at","parent_id")) and
                     row["list_id"]==m.designated_alias and alias(row["id"],"task") and row["id"] not in parents and
                     title(row["title"]) and len(row["title"].encode("utf-8"))<=MAX_TITLE_BYTES and
                     type(row["completed"]) is bool and (row["completed_at"] is None or row["completed"]) and
                     (row["parent_id"] is None or alias(row["parent_id"],"task")))
                due=row["due_date"];day(due) if due is not None else None
                if row["completed_at"] is not None:timestamp(row["completed_at"])
                parents[row["id"]]=row["parent_id"]
                parents_and_titles.append((row["id"],row["title"],due,row["completed"]))
            # Fail closed for missing parent, self-loop, cycles and deep trees.
            for task,parent in parents.items():
                seen={task}
                while parent is not None:
                    need(parent in parents and parent not in seen);seen.add(parent)
                    need(len(seen)<=9);parent=parents[parent]
            # Response-scoped integer keys, no persistent provider identity outside this view.
            indices={task:i for i,(task,_,_,_) in enumerate(parents_and_titles)}
            projected=[{"key":indices[task],"parentKey":indices[parents[task]] if parents[task] is not None else None,
                        "title":label,"dueDate":due,"recordCompleted":done} for task,label,due,done in parents_and_titles]
        end=self._now()
        need(self._mapping()==m and verify_mapping(m,c,end) and start<=end and end.astimezone(zone).date()==today)
        age=int((end-start).total_seconds()*1000)
        ttl=min(FRESH_MS-age,int((min(c.expires_at,m.expires_at)-end.timestamp())*1000))
        need(ttl>0)
        result={**status("ready"),"source":"selected-apple-reminders","coverage":"current-records-only",
                "occurrenceCoverage":"unknown","observedAt":stamp(start),"timeZone":m.time_zone,
                "day":today.isoformat(),"expiresInMs":ttl,"rows":projected}
        # Deliberately no scheduled/done/streak, no recurrence expansion/history.
        need(len(json.dumps(result,separators=(",",":"),ensure_ascii=False).encode("utf-8"))<=65536)
        return result
