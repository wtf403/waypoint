"""Opt-in current-record binding for separately reviewed selected-list MCP composition.

Existing nested binding remains unchanged. New schema v2 is intentionally not
a v1 tasks/habits response. No public route, provider authentication or writes.
"""
from dataclasses import dataclass
import asyncio,json
from zoneinfo import ZoneInfo
from reminders_binding import (need,exact,alias,title,day,timestamp,stamp,clock,
    scope_valid,response,FRESH_MS,MAX_ITEMS,default_part)

@dataclass(frozen=True)
class CurrentItems:
    scope:tuple
    observed_at:object
    time_zone:str
    rows:tuple
    truncated:bool
    tree:dict|None=None

TOOLS={"reminders.list_lists","reminders.list_tasks","reminders.list_current_records"}
RECORD_KEYS=("id","list_id","title","due_date","completed","completed_at","parent_id",
             "recurrence","due_source","completion_source")
FREQUENCIES={"daily","weekly","monthly","yearly","hourly"}


class CurrentSelectedListReader:
    """Only explicitly authorized v2-capable, already initialized private session."""
    def __init__(self,session,selected_scope,zone,*,now=clock):
        need(scope_valid(selected_scope));ZoneInfo(zone)
        self._session=session;self._scope=selected_scope;self._zone=zone;self._now=now

    async def read(self):
        try:return await asyncio.wait_for(self._read(),timeout=12)
        except Exception:return None # no retry/response logging

    async def _read(self):
        start=self._now()
        catalog=(await self._session.list_tools()).tools
        need(len(catalog)==3 and {t.name for t in catalog}==TOOLS)
        need(all(t.annotations is not None and t.annotations.read_only_hint is True
                 and t.annotations.destructive_hint is False for t in catalog))
        lists=response(await self._session.call_tool("reminders.list_lists",{}))
        need(exact(lists,("source","status","schema_version","items")) and lists["status"]=="selected-binding"
             and type(lists["schema_version"]) is int and lists["schema_version"]==1)
        rows=lists["items"];need(type(rows) is list and len(rows)==len(self._scope))
        titles={}
        for row in rows:
            need(exact(row,("id","title")) and alias(row["id"],"list") and title(row["title"]) and row["id"] not in titles)
            titles[row["id"]]=row["title"]
        need(set(titles)==set(self._scope))
        owner_zone=ZoneInfo(self._zone);today=start.astimezone(owner_zone).date()
        found=[];ids=set();graph=[];tree_ok=len(self._scope)<=30;node_count=0
        for lid in self._scope:
            p=response(await self._session.call_tool("reminders.list_current_records",{"list_id":lid}))
            need(exact(p,("source","list_id","schema_version","status","observation","coverage","occurrence_coverage","items"))
                 and type(p["schema_version"]) is int and p["schema_version"]==2 and p["list_id"]==lid
                 and p["status"]=="ready" and p["observation"]=="current-provider-records"
                 and p["coverage"]=="unknown" and p["occurrence_coverage"]=="unknown")
            items=p["items"];need(type(items) is list and len(items)<=MAX_ITEMS)
            parents={};nodes=[]
            for row in items:
                need(exact(row,RECORD_KEYS) and alias(row["id"],"task") and row["id"] not in ids and row["list_id"]==lid
                     and title(row["title"]) and type(row["completed"]) is bool
                     and (row["completed_at"] is None or row["completed"])
                     and (row["parent_id"] is None or alias(row["parent_id"],"task"))
                     and row["completion_source"]=="provider-record-only"
                     and row["due_source"]==("unavailable" if row["due_date"] is None else "provider-record"))
                repeat=row["recurrence"]
                need(repeat is None or (exact(repeat,("kind","frequency","interval")) and repeat["kind"]=="linked-rule"
                    and type(repeat["frequency"]) is str and repeat["frequency"] in FREQUENCIES
                    and type(repeat["interval"]) is int and 1<=repeat["interval"]<=10000))
                due=day(row["due_date"]) if row["due_date"] is not None else None
                if row["completed_at"] is not None:timestamp(row["completed_at"])
                ids.add(row["id"]);parents[row["id"]]=row["parent_id"]
                # Groups refer only to record's observed civil date, NOT recurring schedule.
                group="undated" if due is None else ("overdue" if due<today else ("today" if due==today else "upcoming"))
                node={"key":row["id"],"parentKey":row["parent_id"],"title":row["title"],
                    "dueDate":row["due_date"],"dueSource":row["due_source"],"recordGroup":group,
                    "recordCompleted":row["completed"],"recordCompletedAt":row["completed_at"],
                    "completionSource":row["completion_source"],"recurrence":dict(repeat) if repeat is not None else None}
                node_count+=1
                if node_count>120:tree_ok=False
                if tree_ok:nodes.append(node)
                if not row["completed"]:
                    found.append({k:v for k,v in node.items() if k!="parentKey"}|{"listKey":lid,"listTitle":titles[lid]})
            for task,parent in parents.items():
                seen={task}
                while parent is not None:
                    need(parent in parents and parent not in seen);seen.add(parent);parent=parents[parent]
                    if len(seen)>9:tree_ok=False
            if tree_ok:graph.append({"key":lid,"title":titles[lid],"nodes":nodes})
        end=self._now()
        need(start<=end and end.astimezone(owner_zone).date()==today and (end-start).total_seconds()*1000<FRESH_MS)
        order={"overdue":0,"today":1,"upcoming":2,"undated":3}
        found.sort(key=lambda r:(order[r["recordGroup"]],r["dueDate"] or "",r["listTitle"],r["title"],r["key"]))
        tree={"schemaVersion":2,"kind":"verified-selected-list-current-record-graph",
              "observation":"current-provider-records","coverage":"unknown","occurrenceCoverage":"unknown","lists":graph} if tree_ok else None
        if tree is not None and len(json.dumps(tree,ensure_ascii=True).encode())>65_536:tree=None
        return CurrentItems(self._scope,start,self._zone,tuple(found[:30]),len(found)>30,tree)

def project_current_view(items,scope,zone,*,now=None):
    """Never feed v2 into legacy project_tasks or project_progress/coverage evidence."""
    result={"schemaVersion":2,"view":"reminders-current","items":default_part(),"aggregate":default_part()}
    now=now or clock()
    if type(items) is CurrentItems:
        try:
            need(scope_valid(scope) and items.scope==scope and items.time_zone==zone and items.observed_at<=now)
            ttl=FRESH_MS-int((now-items.observed_at).total_seconds()*1000)
            if ttl<=0 or items.observed_at.astimezone(ZoneInfo(zone)).date()!=now.astimezone(ZoneInfo(zone)).date():
                result["items"]=default_part("stale")
            else:
                result["items"]={"status":"ready","observedAt":stamp(items.observed_at),"timeZone":zone,
                    "expiresInMs":ttl,"observation":"current-provider-records","coverage":"unknown",
                    "occurrenceCoverage":"unknown","rows":[dict(r) for r in items.rows],"truncated":items.truncated}
                if items.tree is not None:result["items"]["tree"]=items.tree
        except Exception:pass
    return result
