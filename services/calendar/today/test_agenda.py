"""Fictional contract and actual existing adapter composition tests only."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import copy
import json
from types import SimpleNamespace as NS
import unittest

from agenda import (project_today, VerifiedCalendarObservation, ReminderSelection,
                    VerifiedReminderObservation)
from calendar_binding import CalendarGrant, CONSENT, project_calendar, SelectedCalendarReader, AuthorizedCalendarSearch, PROVIDER
from reminders_binding import OpenItems, SelectedListMcpReader
from current_records_binding import CurrentItems, CurrentSelectedListReader

ZONE = "America/New_York"
DAY = "2026-03-08"
NOW = datetime(2026, 3, 9, 2, 30, tzinfo=timezone.utc) # Still Mar 8 at home, DST.
OBS = NOW - timedelta(seconds=8)
GRANT = CalendarGrant(CONSENT, "1" * 32, ("fictional-calendar",), ZONE)
BINDING = "2" * 32
HABITS = "list-" + "a" * 64
OTHER = "list-" + "b" * 64
THIRD = "list-" + "c" * 64
SCOPE = (HABITS, OTHER)
SELECTION = ReminderSelection(BINDING, SCOPE, HABITS)

def tk(n): return "task-" + format(n, "064x")

def event(n, start, end, *, title=None, status="CONFIRMED"):
    civil = "date" if len(start) == 10 else "date_time"
    return {"calendar_id": GRANT.calendar_ids[0], "event_id": f"fictional-event-{n}", "uid": f"fictional-uid-{n}",
            "recurring": False, "instance_id": None, "title": title or f"Fictional event {n}", "status": status,
            "start": {civil: start}, "end": {civil: end}, "location": "fictional-hidden-location"}

def calendar(*rows, grant=GRANT, observed=OBS):
    wire=project_calendar({"events": list(rows), "has_more": False}, grant, date.fromisoformat(DAY))
    return VerifiedCalendarObservation(grant, observed, wire)

def node(n, due=DAY, *, title=None, parent=None, done=False, v2=False, repeat=None):
    group="undated" if due is None else ("overdue" if due < DAY else ("today" if due == DAY else "upcoming"))
    item={"key":tk(n),"parentKey": None if parent is None else tk(parent),"title":title or f"Fictional reminder {n}","dueDate":due}
    if not v2:return {**item,"group":group,"done":done}
    return {**item,"dueSource":"unavailable" if due is None else "provider-record","recordGroup":group,
            "recordCompleted":done,"recordCompletedAt":None,"completionSource":"provider-record-only","recurrence":repeat}

def tree(*, v2=False, habits=None, other=None, scope=SCOPE, observed=OBS):
    lists=[{"key":lid,"title":"Habits","nodes":(habits or []) if lid==HABITS else (other or [])} for lid in scope]
    graph=({"schemaVersion":2,"kind":"verified-selected-list-current-record-graph","observation":"current-provider-records",
           "coverage":"unknown","occurrenceCoverage":"unknown","lists":lists} if v2 else
           {"schemaVersion":1,"kind":"verified-selected-list-graph","lists":lists})
    cls=CurrentItems if v2 else OpenItems
    rows=[]
    for group in lists:
        for item in group["nodes"]:
            if item["recordCompleted" if v2 else "done"]:continue
            if v2:
                rows.append({**{k:v for k,v in item.items() if k!="parentKey"},"listKey":group["key"],"listTitle":group["title"]})
            else:
                rows.append({"title":item["title"],"listTitle":group["title"],"dueDate":item["dueDate"],"group":item["group"]})
    order={"overdue":0,"today":1,"upcoming":2,"undated":3}
    rows.sort(key=lambda x:(order[x["recordGroup" if v2 else "group"]],x["dueDate"] or "",x["listTitle"],x["title"],x.get("key","")))
    return VerifiedReminderObservation(BINDING,cls(scope,observed,ZONE,tuple(rows[:30]),len(rows)>30,graph))

def flat(nodes, *, v2=True, truncated=False):
    if v2:
        rows=tuple({**{k:v for k,v in n.items() if k!="parentKey"},"listKey":lid,"listTitle":"Habits"} for lid,n in nodes)
        return VerifiedReminderObservation(BINDING,CurrentItems(SCOPE,OBS,ZONE,rows,truncated,None))
    return VerifiedReminderObservation(BINDING,OpenItems(SCOPE,OBS,ZONE,(
        {"title":"Fictional","listTitle":"Habits","dueDate":DAY,"group":"today"},),False,None))

def render(*, c=None,r=None,grant=GRANT,selection=SELECTION,now=NOW,zone=ZONE):
    return project_today(time_zone=zone,now=now,calendar_grant=grant,calendar=c,reminder_selection=selection,reminders=r)

class TodayTests(unittest.TestCase):
    def test_today_is_home_civil_day_not_utc_and_independent_available_parts(self):
        c=calendar(event(1,"2026-03-08","2026-03-09"))
        v=render(c=c)
        self.assertEqual((v["day"],v["timeZone"]),(DAY,ZONE))
        self.assertEqual(v["events"]["status"],"ready")
        self.assertEqual(v["events"]["expiresInMs"],292000)
        self.assertEqual(v["reminders"],{"status":"unavailable","reason":"snapshot-unavailable"})
        v=render(r=tree(other=[node(2)]),grant=None)
        self.assertEqual(v["events"],{"status":"unavailable","reason":"not-authorized"})
        self.assertEqual(v["reminders"]["items"][0]["dueDate"],DAY)
        self.assertEqual(v["reminders"]["expiresInMs"],52000)

    def test_calendar_all_day_exclusive_midnight_dst_and_zero_duration(self):
        c=calendar(event(1,"2026-03-07","2026-03-09",title="All day ongoing"),
                   event(2,"2026-03-08T23:00:00-04:00","2026-03-09T00:00:00-04:00",title="Ends at midnight"),
                   event(3,"2026-03-09T00:00:00-04:00","2026-03-09T00:00:00-04:00",title="Tomorrow pulse"),
                   event(4,"2026-03-08T03:30:00-04:00","2026-03-08T03:30:00-04:00",title="Today's pulse"),
                   event(5,"2026-03-09","2026-03-10",title="Tomorrow all day"),
                   event(6,"2026-03-08T12:00:00-04:00","2026-03-08T13:00:00-04:00",status="CANCELLED"))
        events=render(c=c)["events"]
        self.assertEqual([x["title"] for x in events["items"]],["All day ongoing","Today's pulse","Ends at midnight"])
        last=events["items"][-1]
        self.assertEqual(last["lastDay"],DAY)
        self.assertEqual(last["end"],"2026-03-09T04:00:00Z")
        raw=json.dumps(events)
        for text in ("fictional-calendar","fictional-event-","fictional-uid-","fictional-hidden-location"):
            self.assertNotIn(text,raw)

    def test_calendar_truncated_keeps_partial_not_complete(self):
        c=calendar(*(event(i,"2026-03-09","2026-03-10") for i in range(35)))
        part=render(c=c)["events"]
        self.assertEqual(part["items"],[])
        self.assertTrue(part["truncated"])
        self.assertEqual(part["coverage"],"selected-calendar-window")
        self.assertEqual(part["status"],"ready")

    def test_wrong_grant_bad_scope_or_timed_home_data_denied(self):
        c=calendar(event(1,"2026-03-08T03:30:00-04:00","2026-03-08T04:00:00-04:00"))
        v=render(c=c,grant=replace(GRANT,binding_id="3"*32))
        self.assertEqual(v["events"]["status"],"unavailable")
        wire=copy.deepcopy(c.snapshot);wire["data"]["items"][0]["startHome"]="2026-03-08T08:30:00+01:00"
        v=render(c=replace(c,snapshot=wire),r=tree(other=[node(2)]))
        self.assertEqual(v["events"]["status"],"unavailable")
        self.assertEqual(v["reminders"]["status"],"ready")
        wire=copy.deepcopy(c.snapshot);wire["data"]["items"][0]["kind"]="task"
        self.assertEqual(render(c=replace(c,snapshot=wire))["events"]["status"],"unavailable")

    def test_exact_designated_habits_id_not_title_or_due_heuristic_v1(self):
        r=tree(habits=[node(1,title="Actual excluded habit")],other=[
            node(2,"2026-03-07",title="Overdue"),node(3,title="Due child",parent=2),
            node(4,None,title="No date"),node(5,"2026-03-09",title="Future"),
            node(6,done=True,title="Completed"),node(7,title="Due item")])
        part=render(r=r)["reminders"]
        self.assertEqual(part["status"],"ready")
        self.assertEqual(part["coverage"],"unknown")
        self.assertTrue(part["habitsExcluded"])
        self.assertEqual([(x["title"],x["listTitle"],x["dueDate"]) for x in part["items"]],
            [("Due child","Habits",DAY),("Due item","Habits",DAY)])
        raw=json.dumps(part)
        self.assertNotIn(HABITS,raw);self.assertNotIn(OTHER,raw);self.assertNotIn("Actual excluded habit",raw)
        self.assertEqual(set(part["items"][0]),{"key","title","listTitle","dueDate"})

    def test_current_record_v2_recurrence_does_not_create_due_date_or_occurrence(self):
        repeat={"kind":"linked-rule","frequency":"daily","interval":1}
        r=tree(v2=True,habits=[node(1,v2=True)],other=[
            node(2,None,v2=True,repeat=repeat),node(3,DAY,v2=True,repeat=repeat),
            node(4,DAY,done=True,v2=True),node(5,"2026-03-07",v2=True,repeat=repeat)])
        part=render(r=r)["reminders"]
        self.assertEqual([x["key"] for x in part["items"]],[tk(3)])
        self.assertNotIn("recurrence",json.dumps(part))
        self.assertEqual(part["coverage"],"unknown")

    def test_v2_flat_partial_uses_exact_list_alias_v1_flat_unavailable(self):
        r=flat([(HABITS,node(1,v2=True)),(OTHER,node(2,v2=True)),(OTHER,node(3,"2026-03-07",v2=True))],truncated=True)
        part=render(r=r)["reminders"]
        self.assertEqual([x["key"] for x in part["items"]],[tk(2)])
        self.assertTrue(part["truncated"])
        self.assertEqual(render(r=flat([],v2=False))["reminders"],
                         {"status":"unavailable","reason":"exact-list-identity-unavailable"})

    def test_unknown_habits_or_alias_namespace_denied_independently(self):
        r=tree(other=[node(1)])
        c=calendar(event(1,"2026-03-08","2026-03-09"))
        v=render(r=r,c=c,selection=replace(SELECTION,habits_list_key=None))
        self.assertEqual(v["reminders"],{"status":"unavailable","reason":"habits-designation-required"})
        self.assertEqual(v["events"]["status"],"ready")
        self.assertEqual(render(r=replace(r,binding_id="3"*32))["reminders"]["status"],"unavailable")
        self.assertEqual(render(r=r,selection=replace(SELECTION,selected_scope=(OTHER,)))["reminders"]["status"],"unavailable")

    def test_known_habits_outside_exact_selected_scope_still_safe(self):
        # Same trusted alias namespace, explicit Habits designation, distinct
        # selected lists. Existing selected provider has no Habits list read.
        selected=ReminderSelection(BINDING,(OTHER,),HABITS)
        r=tree(scope=(OTHER,),other=[node(2)])
        self.assertEqual(render(r=r,selection=selected)["reminders"]["items"][0]["key"],tk(2))

    def test_all_selected_today_graph_cap_and_no_false_empty(self):
        r=tree(other=[node(i,title=f"Due {i:02d}") for i in range(1,32)])
        part=render(r=r)["reminders"];self.assertEqual(len(part["items"]),30)
        self.assertTrue(part["truncated"])
        # Full bounded graph is available even when legacy flat rows truncated;
        # unresolved provider coverage still remains unknown.
        part=render(r=tree(habits=[node(i,title=f"Habit {i}") for i in range(10,41)],other=[node(1)]))["reminders"]
        self.assertFalse(part["truncated"]);self.assertEqual(part["coverage"],"unknown")
        part=render(r=tree())["reminders"];self.assertEqual(part["items"],[])
        self.assertEqual(part["coverage"],"unknown")

    def test_stale_future_and_midnight_or_bad_zone(self):
        c=calendar(event(1,"2026-03-08","2026-03-09"))
        r=tree(other=[node(1)])
        stale=render(c=replace(c,observed_at=NOW-timedelta(minutes=6)),r=r)
        self.assertEqual(stale["events"],{"status":"stale"})
        self.assertEqual(stale["reminders"]["status"],"ready")
        self.assertEqual(render(c=c,r=tree(observed=NOW-timedelta(seconds=61)))["reminders"],{"status":"stale"})
        self.assertEqual(render(c=replace(c,observed_at=NOW+timedelta(seconds=1)))["events"]["status"],"unavailable")
        next_day=render(c=c,r=r,now=NOW+timedelta(hours=2))
        self.assertEqual(next_day["day"],"2026-03-09")
        self.assertEqual(next_day["events"],{"status":"stale"})
        self.assertEqual(next_day["reminders"],{"status":"stale"})
        self.assertEqual(render(c=c,r=r,zone="Fiction/NotAZone"),{"schemaVersion":1,"view":"today-agenda","status":"unavailable"})

    def test_unknown_scope_malformed_tree_and_inconsistent_due_fail_closed(self):
        r=tree(other=[node(1,parent=2),node(2,parent=1)])
        self.assertEqual(render(r=r)["reminders"]["status"],"unavailable")
        r=tree(other=[node(1),node(1)])
        self.assertEqual(render(r=r)["reminders"]["status"],"unavailable")
        r=tree(other=[{**node(1),"group":"upcoming"}])
        self.assertEqual(render(r=r)["reminders"]["status"],"unavailable")
        r=tree(other=[node(1)])
        self.assertEqual(render(r=r,selection=replace(SELECTION,selected_scope=([],)))["reminders"]["status"],"unavailable")
        broken=copy.deepcopy(r.observed.tree);broken["lists"][1]["nodes"]=[]
        self.assertEqual(render(r=replace(r,observed=replace(r.observed,tree=broken)))["reminders"]["status"],"unavailable")


def result(body):return NS(is_error=False,content=[NS(type="text",text=json.dumps(body))])

class FakeReminders:
    def __init__(self,v2):
        self.v2=v2;self.calls=[]
    async def list_tools(self):
        names=["reminders.list_lists","reminders.list_tasks"]+["reminders.list_current_records"]*self.v2
        return NS(tools=[NS(name=n,annotations=NS(read_only_hint=True,destructive_hint=False)) for n in names])
    async def call_tool(self,tool,args):
        self.calls.append((tool,args))
        if tool=="reminders.list_lists":
            return result({"source":"pyicloud-owner-selected","status":"selected-binding","schema_version":1,
                           "items":[{"id":lid,"title":"Habits"} for lid in SCOPE]})
        lid=args["list_id"];n=1 if lid==HABITS else 2
        row={"id":tk(n),"list_id":lid,"title":"Fictional habit" if n==1 else "Fictional due",
             "due_date":DAY,"completed":False,"completed_at":None,"parent_id":None}
        if self.v2:
            assert tool=="reminders.list_current_records"
            row.update({"recurrence":None,"due_source":"provider-record","completion_source":"provider-record-only"})
            return result({"source":"pyicloud-owner-selected","schema_version":2,"list_id":lid,"status":"ready",
                           "observation":"current-provider-records","coverage":"unknown","occurrence_coverage":"unknown","items":[row]})
        assert tool=="reminders.list_tasks"
        return result({"source":"pyicloud-owner-selected","schema_version":1,"list_id":lid,
                       "hierarchy":"verified-bounded-snapshot","items":[row]})

class ActualAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_authorized_readers_fixture_then_today_pure_no_extra_calls(self):
        calls=[]
        async def search(args):
            calls.append(args)
            return {"events":[event(1,"2026-03-08","2026-03-09")],"has_more":False}
        reader=SelectedCalendarReader(AuthorizedCalendarSearch(PROVIDER,GRANT.binding_id,search),GRANT,clock=lambda:OBS)
        snapshot=await reader.read()
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]["calendar_ids"],list(GRANT.calendar_ids))
        c=VerifiedCalendarObservation(GRANT,OBS,snapshot)
        for v2,cls in ((False,SelectedListMcpReader),(True,CurrentSelectedListReader)):
            f=FakeReminders(v2);observed=await cls(f,SCOPE,ZONE,now=lambda:OBS).read()
            self.assertIsNotNone(observed)
            self.assertEqual(len(f.calls),3)
            before=list(f.calls)
            y=render(c=c,r=VerifiedReminderObservation(BINDING,observed))
            self.assertEqual(len(y["events"]["items"]),1)
            self.assertEqual([x["title"] for x in y["reminders"]["items"]],["Fictional due"])
            self.assertEqual(f.calls,before)
            self.assertEqual(len(calls),1)

if __name__=="__main__":unittest.main()
