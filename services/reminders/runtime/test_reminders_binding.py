"""Fictional fixtures only; no files/accounts/network/session state."""
import copy,json,unittest
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace as NS
from reminders_binding import (CoverageEvidence,OpenItems,SelectedListMcpReader,
    project_progress,project_tasks,stamp)

SCOPE=("list-"+"a"*64,)
OTHER=("list-"+"b"*64,)
NOW=datetime(2026,12,25,12,0,tzinfo=timezone.utc)
DAY="2026-12-25";PREV="2026-12-24"
OBS=stamp(NOW-timedelta(seconds=10))
def result(body):return NS(is_error=False,content=[NS(type="text",text=json.dumps(body))])
def task(n,due,done=False):
    return {"id":"task-"+str(n)*64,"list_id":SCOPE[0],"title":"Fictional "+str(n),"due_date":due,"completed":done,"completed_at":OBS if done else None,"parent_id":None}
class Fake:
    def __init__(self,list_scope=SCOPE):
        self.scope=list_scope;self.calls=[];self.rows=[task(1,PREV),task(2,DAY),task(3,None),task(4,DAY,True)]
        self.invalid=False
    async def list_tools(self):
        return NS(tools=[NS(name=n,annotations=NS(read_only_hint=True,destructive_hint=False))
                        for n in ("reminders.list_lists","reminders.list_tasks")])
    async def call_tool(self,tool,args):
        self.calls.append((tool,args))
        if tool=="reminders.list_lists":
            return result({"source":"pyicloud-owner-selected","status":"selected-binding","schema_version":1,"items":[{"id":s,"title":"Fictional list"} for s in self.scope]})
        if self.invalid:return result({"source":"pyicloud-owner-selected","status":"unavailable"})
        return result({"source":"pyicloud-owner-selected","schema_version":1,"list_id":SCOPE[0],"hierarchy":"verified-bounded-snapshot","items":self.rows})

def progress():
    return {"stats":{"date":DAY,"timezone":"UTC","scheduled_total":2,"done":1,"streak_days":0},
            "habits":[{"id":"h1","title":"A","day":DAY,"done":True},{"id":"h2","title":"B","day":DAY,"done":False}]}
def evidence(*,history=True,complete=True):
    aggregate={"schemaVersion":1,"timeZone":"UTC","lastSyncedAt":OBS,"streak":0,"days":[
        {"date":PREV,"state":"covered","done":1,"total":2},{"date":DAY,"state":"covered","done":1,"total":2}]}
    h={"schemaVersion":1,"coverage":"verified-selected-lists","timeZone":"UTC","lastSyncedAt":OBS,"expiresInMs":60000,
       "firstDate":PREV,"lastDate":DAY,"rows":[
         {"key":"h1","title":"A","days":[{"date":PREV,"state":"completed"},{"date":DAY,"state":"completed"}]},
         {"key":"h2","title":"B","days":[{"date":PREV,"state":"missed"},{"date":DAY,"state":"pending"}]}]}
    return CoverageEvidence(SCOPE,aggregate,h if history else None,("h1","h2") if complete else None)
class BindingTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_read_boundary_and_unknown_aggregate(self):
        f=Fake();items=await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read()
        self.assertEqual(f.calls,[("reminders.list_lists",{}),("reminders.list_tasks",{"list_id":SCOPE[0]})])
        y=project_tasks(items,None,SCOPE,"UTC",now=NOW)
        self.assertEqual(y["items"]["coverage"],"unknown")
        self.assertEqual([r["group"] for r in y["items"]["rows"]],["overdue","today","undated"])
        self.assertEqual(y["aggregate"],{"status":"unavailable"})
        self.assertTrue(all(set(x)=={"title","listTitle","dueDate","group"} for x in y["items"]["rows"]))
    async def test_nested_graph_contains_only_verified_aliases_and_parents(self):
        f=Fake();f.rows[1]["parent_id"]=f.rows[0]["id"];f.rows[3]["parent_id"]=f.rows[1]["id"]
        items=await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read()
        y=project_tasks(items,None,SCOPE,"UTC",now=NOW)["items"]
        graph=y["tree"];self.assertEqual(graph["kind"],"verified-selected-list-graph")
        group=graph["lists"][0];self.assertEqual(group["key"],SCOPE[0])
        self.assertEqual(group["nodes"][1]["parentKey"],group["nodes"][0]["key"])
        self.assertTrue(group["nodes"][3]["done"]);self.assertEqual(group["nodes"][3]["parentKey"],group["nodes"][1]["key"])
        self.assertEqual(y["coverage"],"unknown")
        self.assertTrue(all(set(row)=={"key","parentKey","title","dueDate","group","done"} for row in group["nodes"]))
    async def test_too_large_graph_keeps_verified_flat_items(self):
        f=Fake();f.rows=[{**task(1,DAY),"id":"task-"+format(i,"064x")} for i in range(121)]
        items=await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read()
        y=project_tasks(items,None,SCOPE,"UTC",now=NOW)["items"]
        self.assertEqual(len(y["rows"]),30);self.assertTrue(y["truncated"]);self.assertNotIn("tree",y)
    async def test_deeper_than_bound_omits_graph_without_flattening(self):
        f=Fake();f.rows=[{**task(1,DAY),"id":"task-"+format(i,"064x"),"parent_id":None if i==0 else "task-"+format(i-1,"064x")} for i in range(10)]
        items=await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read()
        y=project_tasks(items,None,SCOPE,"UTC",now=NOW)["items"]
        self.assertEqual(len(y["rows"]),10);self.assertNotIn("tree",y)
    async def test_wrong_scope_rejected_before_data_calls(self):
        f=Fake(OTHER);self.assertIsNone(await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read())
        self.assertEqual(f.calls,[("reminders.list_lists",{})])
    async def test_unavailable_provider_independent_aggregate(self):
        f=Fake();f.invalid=True
        items=await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read()
        y=project_tasks(items,evidence(history=False),SCOPE,"UTC",now=NOW)
        self.assertEqual(y["items"],{"status":"unavailable"});self.assertEqual(y["aggregate"]["done"],1)
    async def test_cross_list_task_and_graph_denied(self):
        f=Fake();f.rows[0]["list_id"]=OTHER[0]
        self.assertIsNone(await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read())
        f=Fake();f.rows[0]["parent_id"]=f.rows[0]["id"]
        self.assertIsNone(await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read())
    async def test_truncation_not_coverage_claim(self):
        f=Fake();f.rows=[{**task(1,DAY),"id":"task-"+format(i,"064x")} for i in range(31)]
        items=await SelectedListMcpReader(f,SCOPE,"UTC",now=lambda:NOW).read()
        y=project_tasks(items,None,SCOPE,"UTC",now=NOW)
        self.assertEqual(len(y["items"]["rows"]),30);self.assertTrue(y["items"]["truncated"])
        self.assertEqual(y["aggregate"],{"status":"unavailable"})
    def test_absent_coverage_preserves_legacy(self):
        self.assertEqual(project_progress(progress(),None,SCOPE,"UTC",now=NOW),{"status":"ready",**progress()})
        self.assertEqual(project_progress(None,None,SCOPE,"UTC",now=NOW),{"status":"disconnected"})
    def test_aggregate_without_complete_history(self):
        for p in (evidence(history=False),evidence(complete=False)):
            y=project_progress(progress(),p,SCOPE,"UTC",now=NOW)
            self.assertIn("reminders",y);self.assertNotIn("habitHistory",y)
    def test_complete_grid_proof(self):
        y=project_progress(progress(),evidence(),SCOPE,"UTC",now=NOW)
        self.assertEqual(y["habitHistory"]["coverage"],"verified-selected-lists")
        self.assertEqual(y["habitHistory"]["rows"][1]["days"][1]["state"],"pending")
    def test_invalid_history_omitted_independently(self):
        for edit in (lambda h:h["rows"][0]["days"].pop(),lambda h:h["rows"][1].update(title="unverified title"),
                     lambda h:h["rows"][0]["days"][0].update(state="pending"),lambda h:h["rows"][1]["days"][1].update(state="missed"),
                     lambda h:h["rows"][1]["days"][0].update(state="completed"),lambda h:h.update(lastSyncedAt=stamp(NOW)),
                     lambda h:h["rows"].pop(),lambda h:h["rows"][1].update(key="h1"),
                     lambda h:h["rows"][1]["days"][1].update(date=PREV)):
            p=evidence();edit(p.history)
            y=project_progress(progress(),p,SCOPE,"UTC",now=NOW)
            self.assertIn("reminders",y);self.assertNotIn("habitHistory",y)
    def test_unknown_is_explicit_no_invented_zero(self):
        p=evidence(history=False);p.aggregate["days"]=[{"date":PREV,"state":"unknown"}];p.aggregate["streak"]=None
        y=project_progress(progress(),p,SCOPE,"UTC",now=NOW)
        self.assertEqual(y["reminders"]["days"][-1],{"date":DAY,"state":"unknown"});self.assertIsNone(y["reminders"]["streak"])
        self.assertEqual(project_tasks(None,p,SCOPE,"UTC",now=NOW)["aggregate"],{"status":"unavailable"})
    def test_unknown_history_only_unknown_rows(self):
        p=evidence();p.aggregate["days"][0]={"date":PREV,"state":"unknown"}
        y=project_progress(progress(),p,SCOPE,"UTC",now=NOW)
        self.assertNotIn("habitHistory",y)
        for r in p.history["rows"]:r["days"][0]["state"]="unknown"
        self.assertIn("habitHistory",project_progress(progress(),p,SCOPE,"UTC",now=NOW))
    def test_stale_wrong_scope_and_count_mismatch_fail_closed(self):
        for p,scope,now in [(evidence(),OTHER,NOW),(evidence(),SCOPE,NOW+timedelta(minutes=16))]:
            self.assertNotIn("reminders",project_progress(progress(),p,scope,"UTC",now=now))
        p=evidence();p.aggregate["days"][1]["done"]=2
        self.assertNotIn("reminders",project_progress(progress(),p,SCOPE,"UTC",now=NOW))
    def test_stale_items_never_leak(self):
        x=OpenItems(SCOPE,NOW-timedelta(minutes=2),"UTC",({"title":"fictional"},),False)
        y=project_tasks(x,None,SCOPE,"UTC",now=NOW)
        self.assertEqual(y["items"],{"status":"stale"})
