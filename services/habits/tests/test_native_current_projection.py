import asyncio,dataclasses,json,unittest
from datetime import datetime,timezone,timedelta
from habits.runtime.native_current_projection import *
NOW=datetime(2026,12,26,9,0,tzinfo=timezone.utc)
OWNER="o"*32;INSTALL="i"*32;REV="r"*32
B=ConsentedNativeListBinding(OWNER,INSTALL,REV,"Europe/Moscow",int(NOW.timestamp())+600,True,True)
def grant(scope=PUBLISH_SCOPE,seq=1,req="q"*32,**kw):
    d=dict(owner_ref=OWNER,installation_ref=INSTALL,mapping_revision=REV,audience=AUDIENCE,scopes=frozenset((scope,)),
           expires_at=int(NOW.timestamp())+90,request_ref=req,sequence=seq,authenticated=True,request_bound=True)
    d.update(kw);return VerifiedNativeCurrentGrant(**d)
def body(**kw):
    d=dict(schemaVersion=1,kind=KIND,status="observed",observedAt=stamp(NOW),day="2026-12-26",timeZone="Europe/Moscow",
           coverage="unknown",occurrenceCoverage="unknown",observedRecords=3,observedCompletedRecords=1)
    d.update(kw);return json.dumps(d).encode()
class FakeLatest:
    def __init__(self):self.used=set();self.latest=None;self.calls=[]
    async def commit(self,b,c,value):
        self.calls.append((b,c,value))
        if c.request_ref in self.used or (self.latest and self.latest.sequence>=c.sequence):return False
        self.used.add(c.request_ref);self.latest=value;return True
class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled(self):
        self.assertEqual((await NativeCurrentProjection(now=lambda:NOW).publish("POST",PATH,body(),grant()))[0],404)
    async def test_one_current_observation_only(self):
        store=FakeLatest();g=NativeCurrentProjection(lambda:B,store.commit,now=lambda:NOW)
        status,result=await g.publish("POST",PATH,body(),grant())
        self.assertEqual(status,202)
        self.assertNotIn("observedRecords",result)
        self.assertEqual(len(store.calls),1)
        out=current_summary(store.latest,B,grant(READ_SCOPE),now=NOW)
        self.assertEqual((out["observedRecords"],out["observedCompletedRecords"]),(3,1))
        self.assertEqual(out["coverage"],"unknown")
        for field in ("scheduled_total","done","streak_days","history","title","owner_ref","mapping_revision"):self.assertNotIn(field,out)
    async def test_wrong_scope_owner_mapping_installation_rejected_before_commit(self):
        store=FakeLatest();g=NativeCurrentProjection(lambda:B,store.commit,now=lambda:NOW)
        for c in (grant(WIDGET_SCOPE),grant(READ_SCOPE),grant(owner_ref="x"*32),grant(installation_ref="x"*32),grant(mapping_revision="x"*32),grant(authenticated=False),grant(request_bound=False),grant(audience=WIDGET_AUDIENCE)):
            self.assertEqual((await g.publish("POST",PATH,body(),c))[0],401)
        self.assertFalse(store.calls)
    async def test_read_consumer_permission_distinct(self):
        record=admitted(body(),B,grant(),NOW)
        self.assertEqual(current_summary(record,B,grant(),now=NOW),empty())
        self.assertEqual(current_summary(record,B,grant(READ_SCOPE,owner_ref="x"*32),now=NOW),empty())
        self.assertEqual(current_summary(record,dataclasses.replace(B,mapping_revision="x"*32),grant(READ_SCOPE),now=NOW),empty())
    async def test_revoked_not_bound(self):
        store=FakeLatest()
        g=NativeCurrentProjection(lambda:dataclasses.replace(B,share_current_counts=False),store.commit,now=lambda:NOW)
        self.assertEqual((await g.publish("POST",PATH,body(),grant()))[0],401);self.assertFalse(store.calls)
    async def test_payload_not_raw_identifiers_or_fabricated_counts(self):
        store=FakeLatest();g=NativeCurrentProjection(lambda:B,store.commit,now=lambda:NOW)
        malformed=[body(title="fictional"),body(owner_ref=OWNER),body(raw_id="private"),body(scheduled_total=3),body(streak_days=0),body(coverage="complete"),body(occurrenceCoverage="verified"),body(observedRecords=True),body(observedRecords=81),body(observedCompletedRecords=4),body(timeZone="UTC"),
                   body(day="2026-12-25"),body(observedAt=stamp(NOW+timedelta(seconds=1))),body(observedAt=stamp(NOW-timedelta(seconds=60))),
                   b'{"status":"observed","status":"unavailable"}']
        for data in malformed:self.assertEqual((await g.publish("POST",PATH,data,grant()))[0],400)
        self.assertFalse(store.calls)
    async def test_one_use_and_newer_sequence(self):
        store=FakeLatest();g=NativeCurrentProjection(lambda:B,store.commit,now=lambda:NOW)
        self.assertEqual((await g.publish("POST",PATH,body(),grant()))[0],202)
        self.assertEqual((await g.publish("POST",PATH,body(),grant()))[0],409)
        self.assertEqual((await g.publish("POST",PATH,body(),grant(seq=2,req="z"*32)))[0],202)
        self.assertEqual((await g.publish("POST",PATH,body(),grant(seq=1,req="x"*32)))[0],409)
        self.assertEqual(store.latest.sequence,2)
    async def test_binding_change_before_commit(self):
        store=FakeLatest();sequence=iter([B,dataclasses.replace(B,mapping_revision="z"*32)])
        g=NativeCurrentProjection(lambda:next(sequence),store.commit,now=lambda:NOW)
        self.assertEqual((await g.publish("POST",PATH,body(),grant()))[0],400);self.assertFalse(store.calls)
    async def test_unavailable_clears_latest_via_trusted_replace_contract(self):
        store=FakeLatest();g=NativeCurrentProjection(lambda:B,store.commit,now=lambda:NOW)
        await g.publish("POST",PATH,body(),grant())
        un=json.dumps(dict(schemaVersion=1,kind=KIND,status="unavailable")).encode()
        self.assertEqual((await g.publish("POST",PATH,un,grant(seq=2,req="z"*32)))[0],202)
        self.assertEqual(current_summary(store.latest,B,grant(READ_SCOPE),now=NOW),empty())
    async def test_empty_observation_is_not_rest_or_streak(self):
        record=admitted(body(observedRecords=0,observedCompletedRecords=0),B,grant(),NOW)
        self.assertEqual(current_summary(record,B,grant(READ_SCOPE),now=NOW)["observedRecords"],0)
        self.assertNotIn("streak_days",current_summary(record,B,grant(READ_SCOPE),now=NOW))
    async def test_expired_and_stale_summary(self):
        record=admitted(body(),B,grant(),NOW)
        self.assertEqual(current_summary(record,B,grant(READ_SCOPE),now=NOW+timedelta(seconds=60)),empty())
    async def test_unknown_native_projection_never_uses_legacy(self):
        def legacy():raise AssertionError("legacy must not be read")
        choice=TrustedWidgetSourceChoice(OWNER,"native-eventkit-selected-current","c"*32,True)
        widget_grant={"subject":OWNER,"audience":WIDGET_AUDIENCE,"scopes":[WIDGET_SCOPE],
                      "expires_at":stamp(clock()+timedelta(seconds=30))}
        result=selected_widget_stats(choice,verified_widget_grant=widget_grant,legacy_read=legacy)
        self.assertEqual(result,widget_unavailable())
        self.assertIsNone(result["streak_days"]);self.assertIsNone(result["scheduled_total"])
    async def test_existing_source_requires_explicit_choice_and_owner(self):
        calls=[]
        def legacy():calls.append(True);return {"fictional":True}
        c=TrustedWidgetSourceChoice(OWNER,"explicit-existing-waypoint-progress","c"*32,True)
        g={"subject":OWNER,"audience":WIDGET_AUDIENCE,"scopes":[WIDGET_SCOPE],"expires_at":stamp(clock()+timedelta(seconds=30))}
        self.assertEqual(selected_widget_stats(c,verified_widget_grant={**g,"subject":"x"*32},legacy_read=legacy),widget_unavailable())
        self.assertEqual(selected_widget_stats(dataclasses.replace(c,explicitly_selected=False),verified_widget_grant=g,legacy_read=legacy),widget_unavailable())
        self.assertEqual(selected_widget_stats(c,verified_widget_grant=g,legacy_read=legacy),{"fictional":True});self.assertEqual(calls,[True])
if __name__=="__main__":unittest.main(verbosity=2)
