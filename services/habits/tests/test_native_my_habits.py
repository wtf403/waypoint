"""Synthetic designated-list fixture; never imports account/session state."""
import asyncio,json,unittest
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace as Obj
from habits.runtime.native_my_habits import *

A,B,C,D=("list-"+ch*64 for ch in "abcd")
TASK1,TASK2,TASK3=("task-"+ch*64 for ch in "123")
NOW=datetime(2042,5,4,10,tzinfo=timezone.utc)
def record(task=TASK1,*,lid=B,name="Fictional habit",due="2042-05-04",done=False,parent=None):
    return {"id":task,"list_id":lid,"title":name,"due_date":due,"completed":done,"completed_at":"2042-05-04T09:00:00Z" if done else None,"parent_id":parent}
def reply(value):
    return Obj(is_error=False,content=[Obj(type="text",text=json.dumps(value))])
class FixtureSession:
    def __init__(self,fixture):
        self.f=fixture
    async def list_tools(self):
        self.f.calls.append(("catalog",{}))
        names=["reminders.list_lists","reminders.list_tasks"]
        if self.f.bad_catalog:names.append("reminders.write")
        return Obj(tools=[Obj(name=n,annotations=Obj(read_only_hint=True,destructive_hint=False)) for n in names])
    async def call_tool(self,name,args):
        self.f.calls.append((name,args))
        if name=="reminders.list_lists":
            return reply({"source":"pyicloud-owner-selected","status":"selected-binding","schema_version":1,
                "items":[{"id":l,"title":"Fictional duplicate list title"} for l in self.f.lists]})
        assert name=="reminders.list_tasks" and args=={"list_id":B},"wrong/broad task call"
        if self.f.fail_read:raise RuntimeError("fictional failure")
        if self.f.change_mapping:self.f.mapping=replace(self.f.mapping,explicitly_confirmed=False)
        if self.f.expire_during:self.f.now=NOW+timedelta(seconds=301)
        return reply({"source":"pyicloud-owner-selected","schema_version":1,"list_id":self.f.output_list,
                      "hierarchy":"verified-bounded-snapshot","items":self.f.rows})
class TestMyHabits(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now=NOW
        self.context=NativeHabitsContext("fixture-owner","fixture-mapping",frozenset((SCOPE,)),AUDIENCE,int(NOW.timestamp())+300,True,True)
        self.mapping=DesignatedHabitsMapping("fixture-owner","fixture-mapping",(A,B,C,D),B,"UTC",int(NOW.timestamp())+1000,True)
        self.rows=[record(TASK2,parent=TASK1,done=True),record(TASK1),record(TASK3,due=None)]
        self.lists=(A,B,C,D);self.calls=[];self.bad_catalog=False;self.fail_read=False;self.change_mapping=False;self.output_list=B;self.expire_during=False
        self.binding=MyHabitsBinding(lambda:self.mapping,self.open,now=lambda:self.now)
    @asynccontextmanager
    async def open(self,scope):
        self.calls.append(("open",scope))
        yield FixtureSession(self)
    async def get(self,context=None,**kw):
        return await self.binding.native_get(kw.get("method","GET"),kw.get("path",PATH),context=context or self.context,body_present=kw.get("body_present",False))
    async def test_default_disabled_no_reader(self):
        code,p,_=await MyHabitsBinding().native_get("GET",PATH,context=self.context)
        self.assertEqual((code,p["status"]),(404,"disconnected"));self.assertEqual(self.calls,[])
    async def test_widget_scope_and_wrong_context_denied_before_read(self):
        for context in [replace(self.context,scopes=frozenset(("widget.stats.read",))),replace(self.context,scopes=frozenset((SCOPE,"widget.stats.read"))),
          replace(self.context,audience="widget"),replace(self.context,authenticated=False),replace(self.context,request_bound=False),
          replace(self.context,owner_ref="different"),replace(self.context,mapping_ref="different"),replace(self.context,expires_at=int(NOW.timestamp())),
          replace(self.context,expires_at=int(NOW.timestamp())+301)]:
            code,_,_=await self.get(context);self.assertEqual(code,401)
        self.assertEqual(self.calls,[])
    async def test_mapping_missing_or_unconfirmed_no_read(self):
        self.mapping=None
        code,p,_=await self.get();self.assertEqual((code,p["status"]),(200,"unmapped"))
        self.mapping=DesignatedHabitsMapping("fixture-owner","fixture-mapping",(A,B,C,D),B,"UTC",int(NOW.timestamp())+1000,False)
        self.assertEqual((await self.get())[0],401)
        self.mapping=replace(self.mapping,explicitly_confirmed=True,designated_alias="list-"+"e"*64)
        self.assertEqual((await self.get())[0],401);self.assertEqual(self.calls,[])
    async def test_exact_selected_manifest_one_designated_list_only(self):
        code,p,h=await self.get()
        self.assertEqual((code,p["status"],h["cache-control"]),(200,"ready","private, no-store"))
        self.assertEqual(self.calls,[("open",(A,B,C,D)),("catalog",{}),("reminders.list_lists",{}),("reminders.list_tasks",{"list_id":B})])
        self.assertEqual((p["source"],p["coverage"],p["occurrenceCoverage"]),("selected-apple-reminders","current-records-only","unknown"))
        self.assertEqual(p["rows"][0],{"key":0,"parentKey":1,"title":"Fictional habit","dueDate":"2042-05-04","recordCompleted":True})
        self.assertEqual(p["rows"][2]["dueDate"],None)
        text=json.dumps(p)
        for forbidden in (A,B,C,D,TASK1,TASK2,TASK3,"fixture-owner","fixture-mapping","completed_at","listTitle","streak","scheduled_total"):
            self.assertNotIn(forbidden,text)
    async def test_foreign_or_stale_selection_rejected_before_task_call(self):
        self.lists=(A,B,C,"list-"+"e"*64)
        self.assertEqual((await self.get())[1]["status"],"unavailable")
        self.assertFalse(any(c[0]=="reminders.list_tasks" for c in self.calls))
    async def test_bad_catalog_rejected_before_task_read(self):
        self.bad_catalog=True
        self.assertEqual((await self.get())[1]["status"],"unavailable")
        self.assertFalse(any(c[0]=="reminders.list_tasks" for c in self.calls))
    async def test_other_list_response_and_record_denied(self):
        self.output_list=C
        self.assertEqual((await self.get())[1]["status"],"unavailable")
        self.output_list=B;self.rows=[record(lid=C)]
        self.assertEqual((await self.get())[1]["status"],"unavailable")
    async def test_bad_hierarchy_and_extra_fields_fail_closed(self):
        for rows in ([record(parent=TASK1)],[record(parent=TASK2)],[record(TASK1,parent=TASK2),record(TASK2,parent=TASK1)],
                     [record(),record()],[dict(record(),notes="fictional")],[record(due="2042-02-30")],[record(name="long"*100)]):
            self.rows=rows;self.assertEqual((await self.get())[1]["status"],"unavailable")
    async def test_zero_rows_current_snapshot_not_fabricated_zero_habits(self):
        self.rows=[];code,p,_=await self.get()
        self.assertEqual((code,p["status"],p["rows"],p["occurrenceCoverage"]),(200,"ready",[],"unknown"))
        self.assertNotIn("scheduled_total",p)
    async def test_no_retries_on_failure_or_permissions_change(self):
        self.fail_read=True;self.assertEqual((await self.get())[1]["status"],"unavailable")
        self.assertEqual(sum(c[0]=="reminders.list_tasks" for c in self.calls),1)
        self.fail_read=False;self.change_mapping=True;self.assertEqual((await self.get())[1]["status"],"unavailable")
    async def test_expiry_during_read_discards_payload(self):
        self.expire_during=True;p=(await self.get())[1];self.assertEqual(p["status"],"unavailable");self.assertNotIn("rows",p)
    async def test_no_list_query_or_write(self):
        for kwargs,expected in [({"path":PATH+"?list="+C},404),({"method":"POST"},405),({"body_present":True},400)]:
            self.assertEqual((await self.get(**kwargs))[0],expected)
        self.assertEqual(self.calls,[])
if __name__=="__main__":unittest.main()
