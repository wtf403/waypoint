"""All cases are fabricated. No production credentials, identities or rows."""
import json,os,tempfile,unittest,uuid,sys,types
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from pathlib import Path
from .sleep_store import *
from .binding import HealthSyncBinding,UPLOAD_PATH,READ_TOOL

REVISION="a"*64
NOW=int(datetime(2042,5,1,10,tzinfo=timezone.utc).timestamp())
class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="fictional-noop-health-")
        self.path=Path(self.tmp.name).resolve()/"health.sqlite"
        self.clock=NOW
        self.store=HealthSleepStore(self.path,approved_revisions=frozenset((REVISION,)),clock=lambda:self.clock)
        self.binding=HealthSyncBinding(self.store)
        self.manage=VerifiedContext("fake-owner-a","fake-consent-a","fake-session-m",frozenset((MANAGE,)),OWNER_CONTROL,True,True,True)
        self.publisher=VerifiedContext("fake-owner-a","fake-consent-a","fake-session-p",frozenset((UPLOAD,)),PUBLISHER,True,True,False,"fake-producer",REVISION)
        self.read=VerifiedContext("fake-owner-a","fake-consent-a","fake-session-r",frozenset((READ,)),PLUGIN,True,True,False)
    def tearDown(self):self.tmp.cleanup()
    def consent(self,allow=True,context=None,zone="UTC",duration=10*86400):
        return self.store.consent(context or self.manage,producer_ref="fake-producer",producer_revision=REVISION,
            time_zone=zone,expires_at=self.clock+duration,allow_plugin_read=allow)
    def payload(self,day="2042-05-02",minutes=420,version=0,request_id=None):
        return {"schemaVersion":1,"requestId":request_id or str(uuid.uuid4()),"day":day,"expectedVersion":version,"totalSleepMinutes":minutes}
    def prepare(self,allow=True):
        self.assertEqual(self.consent(allow)["firstDay"],"2042-05-02");self.clock+=3*86400
    def post(self,p,ctx=None,**kw):
        return self.binding.native_request(kw.get("method","POST"),kw.get("path",UPLOAD_PATH),kw.get("content_type","application/json"),
            p if type(p) is bytes else json.dumps(p).encode(),verified_context=ctx if ctx is not None else self.publisher)
    def test_default_off(self):
        d=HealthSyncBinding();self.assertEqual(d.native_request("POST",UPLOAD_PATH,"application/json",b"{}",verified_context=self.publisher)[0],404)
        self.assertEqual(d.plugin_read(self.read)["status"],"disconnected")
        self.assertFalse(d.register_plugin_read(None,None))
    def test_grant_requires_explicit_owner_control(self):
        with self.assertRaises(SyncError): self.consent(context=replace(self.manage,explicit_owner_submit=False))
        with self.assertRaises(SyncError): self.consent(context=replace(self.manage,channel=PUBLISHER))
        self.consent()
        with self.assertRaises(SyncError):self.consent()
    def test_read_empty_then_report(self):
        self.prepare()
        empty=self.binding.plugin_read(self.read)
        self.assertEqual((empty["status"],empty["rows"]),("ready",[]))
        code,reply,headers=self.post(self.payload());self.assertEqual(code,200);self.assertEqual(reply,{"status":"saved","version":1,"replay":False})
        self.assertEqual(headers["cache-control"],"private, no-store")
        result=self.binding.plugin_read(self.read)
        self.assertEqual(result["rows"],[{"day":"2042-05-02","totalSleepMinutes":420}])
        self.assertEqual((result["method"],result["metric"],result["source"]),(METHOD,"main_sleep_minutes",SOURCE))
        self.assertFalse(any(k in json.dumps(result) for k in ("fake-owner","fake-consent","fake-session","fake-producer","requestId","expectedVersion")))
        self.assertLessEqual(result["expiresInMs"],60000)
    def test_read_is_separate_opt_in(self):
        self.prepare(False);self.assertEqual(self.post(self.payload())[0],200)
        self.assertEqual(self.binding.plugin_read(self.read)["status"],"unavailable")
    def test_legacy_and_wrong_audience_denied(self):
        self.prepare()
        wrong=[replace(self.publisher,scopes=frozenset(("widget.stats.read",))),replace(self.publisher,channel=PLUGIN),
               replace(self.publisher,scopes=frozenset((UPLOAD,READ))),replace(self.publisher,authenticated=False),
               replace(self.publisher,request_bound=False),self.read,self.manage]
        for context in wrong:self.assertEqual(self.post(self.payload(),context)[0],401)
        for context in [c for c in wrong if c!=self.read]+[self.publisher]:self.assertEqual(self.binding.plugin_read(context)["status"],"unavailable")
    def test_producer_revision_and_consent_binding(self):
        self.prepare()
        for context in (replace(self.publisher,producer_ref="other"),replace(self.publisher,producer_revision="b"*64),
                        replace(self.publisher,owner_ref="fake-owner-b"),replace(self.publisher,consent_ref="fake-consent-b")):
            self.assertEqual(self.post(self.payload(),context)[0],401)
        self.assertEqual(self.binding.plugin_read(replace(self.read,consent_ref="fake-consent-b"))["status"],"unavailable")
    def test_owner_isolation(self):
        self.prepare();self.post(self.payload(minutes=420))
        m=replace(self.manage,owner_ref="fake-owner-b",consent_ref="fake-consent-b")
        self.consent(context=m);self.clock+=3*86400
        b=replace(self.publisher,owner_ref="fake-owner-b",consent_ref="fake-consent-b")
        self.assertEqual(self.post(self.payload(day="2042-05-05",minutes=310),b)[0],200)
        b_read=replace(self.read,owner_ref=b.owner_ref,consent_ref=b.consent_ref)
        self.assertEqual(self.store.read(self.read)["rows"],[{"day":"2042-05-02","totalSleepMinutes":420}])
        self.assertEqual(self.store.read(b_read)["rows"],[{"day":"2042-05-05","totalSleepMinutes":310}])
    def test_invalid_payload_rejected(self):
        self.prepare();p=self.payload()
        tests=[dict(p,rawSamples=[]),dict(p,scope=UPLOAD),dict(p,owner="fake"),dict(p,totalSleepMinutes=0),dict(p,totalSleepMinutes=1441),
               dict(p,totalSleepMinutes=True),dict(p,totalSleepMinutes=420.1),dict(p,totalSleepMinutes=float("nan")),dict(p,day="2042-02-30"),
               dict(p,requestId="other"),dict(p,expectedVersion=-1),dict(p,schemaVersion=True),dict(p,expectedVersion=True)]
        for bad in tests:self.assertEqual(self.post(bad)[0],400,bad)
        self.assertEqual(self.post(b'{"day":"2042-05-02","day":"2042-05-03"}')[0],400)
        self.assertEqual(self.post(b"x"*513)[0],400)
        self.assertEqual(self.post(p,content_type="text/plain")[0],400)
        self.assertEqual(self.post(p,path=UPLOAD_PATH+"?owner=wrong")[0],404)
        self.assertEqual(self.post(p,method="GET")[0],405)
        self.assertEqual(self.store.read(self.read)["rows"],[])
    def test_no_backfill_today_future(self):
        self.prepare()
        for day in ("2042-05-01","2042-05-04","2042-05-05"):
            self.assertEqual(self.post(self.payload(day=day))[0],422)
        self.assertEqual(self.post(self.payload(day="2042-05-03"))[0],200)
    def test_one_closed_day_CAS_idempotent_across_renewal(self):
        self.prepare();p=self.payload()
        self.assertEqual(self.post(p)[1]["version"],1)
        again=self.post(p,replace(self.publisher,session_ref="fake-renewed-session"));self.assertEqual(again[1],{"status":"saved","version":1,"replay":True})
        self.assertEqual(self.post(dict(p,totalSleepMinutes=419))[0],409)
        self.assertEqual(self.post(self.payload(minutes=430))[0],409)
        self.assertEqual(self.post(self.payload(minutes=430,version=1))[1]["version"],2)
        self.assertEqual(self.store.read(self.read)["rows"][0]["totalSleepMinutes"],430)
    def test_delete_explicit_tombstone(self):
        self.prepare();self.post(self.payload())
        p=self.payload(version=1);p.pop("totalSleepMinutes")
        with self.assertRaises(SyncError):self.store.mutate(replace(self.manage,explicit_owner_submit=False),p,delete=True)
        self.assertEqual(self.store.mutate(self.manage,p,delete=True)["status"],"deleted")
        self.assertEqual(self.store.read(self.read)["rows"],[])
        self.assertEqual(self.post(self.payload(version=2))[0],409)
        self.assertEqual(self.store.mutate(self.manage,p,delete=True)["replay"],True)
    def test_revocation_and_new_consent(self):
        self.prepare();self.post(self.payload())
        with self.assertRaises(SyncError):self.store.revoke(self.read)
        self.assertEqual(self.store.revoke(self.manage),{"status":"revoked"})
        self.assertEqual(self.binding.plugin_read(self.read)["status"],"unavailable")
        self.assertEqual(self.post(self.payload())[0],401)
        with self.assertRaises(SyncError):self.consent()
        self.consent(context=replace(self.manage,consent_ref="fresh-consent"))
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sleep_days").fetchone()[0],0)
    def test_expiry_and_explicit_new_grant(self):
        self.consent(duration=4*86400);self.clock+=3*86400;self.post(self.payload())
        self.clock+=2*86400
        self.assertEqual(self.post(self.payload())[0],401)
        self.assertEqual(self.binding.plugin_read(self.read)["status"],"unavailable")
        self.consent(context=replace(self.manage,consent_ref="fresh-consent"))
        with self.store.db() as db:self.assertEqual(db.execute("SELECT COUNT(*) FROM sleep_days").fetchone()[0],0)
    def test_private_file_and_symlink(self):
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        link=self.path.parent/"link";link.symlink_to(self.path)
        with self.assertRaises(SyncError):HealthSleepStore(link,approved_revisions=frozenset((REVISION,)),clock=lambda:self.clock)
    def test_fixture_tool_registration_no_arguments(self):
        self.prepare()
        fixtures={}
        class FixtureServer:
            def tool(self,**kwargs):
                def make(f):fixtures.update(kwargs);fixtures["f"]=f;return f
                return make
        # Avoid any external/live SDK or provider. Verify decorator arguments and
        # exact framework seam against a fictional registry.
        old_mcp=sys.modules.get("mcp");old_types=sys.modules.get("mcp.types")
        m=types.ModuleType("mcp");ty=types.ModuleType("mcp.types")
        ty.ToolAnnotations=lambda **kw:kw;m.types=ty
        sys.modules["mcp"]=m;sys.modules["mcp.types"]=ty
        try:
            self.assertTrue(self.binding.register_plugin_read(FixtureServer(),lambda:self.read))
            self.assertEqual(fixtures["name"],READ_TOOL)
            self.assertEqual(fixtures["meta"]["securitySchemes"],[{"type":"oauth2","scopes":[READ]}])
            self.assertEqual(fixtures["meta"]["ui"],{"visibility":["app"]})
            self.assertEqual(fixtures["f"]()["status"],"ready")
            with self.assertRaises(TypeError):fixtures["f"](owner="fake")
        finally:
            if old_mcp is None:sys.modules.pop("mcp",None)
            else:sys.modules["mcp"]=old_mcp
            if old_types is None:sys.modules.pop("mcp.types",None)
            else:sys.modules["mcp.types"]=old_types

if __name__=="__main__":unittest.main()
