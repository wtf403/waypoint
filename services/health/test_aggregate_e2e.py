"""Fictional Swift producer wire -> owner consent -> private store -> app-only projection.
No native device, real health data, network, token or provider use.
"""
import inspect,json,sqlite3,sys,tempfile,types,unittest
from pathlib import Path
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from .aggregate_store import AggregateStore,VerifiedAggregateOwner,VerifiedAggregateReader,AggregateStoreError,MANAGE,OWNER,READER
from .daily_aggregate_contract import VerifiedAggregatePublisher,METRICS,PUBLISHER
from .aggregate_binding import AggregateBinding,UPLOAD_PATH,READ_TOOLS

REV='c'*64
WIRE=json.loads((Path(__file__).parent/'fixtures'/'noop-daily-fictional.json').read_text())

def sec(day):return int(datetime.fromisoformat(day+'T12:00:00+00:00').timestamp())
def compact(x):return json.dumps(x,separators=(',',':')).encode()
class FictionalFlow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.db=Path(self.tmp.name).resolve()/'aggregate.sqlite';self.now=sec('2042-05-01');self.store=AggregateStore(self.db,approved_revisions=frozenset((REV,)),clock=lambda:self.now);self.binding=AggregateBinding(self.store)
    def ctx(self,metric,owner='fictional-owner',read=True):
        consent='fictional-consent-'+metric
        control=VerifiedAggregateOwner(owner,consent,'fictional-owner-session',frozenset((MANAGE,)),OWNER,True,True,True)
        publisher=VerifiedAggregatePublisher(owner,consent,'fictional-native',REV,'fixture-native-session',frozenset((METRICS[metric][4],)),PUBLISHER,True,True)
        reader=VerifiedAggregateReader(owner,consent,'fictional-app-session',frozenset((METRICS[metric][5],)),READER,True,True)
        self.store.consent(control,metric=metric,producer_ref=publisher.producer_ref,producer_revision=REV,time_zone='UTC',expires_at=self.now+10*86400,allow_plugin_read=read)
        return control,publisher,reader
    def send(self,ctx,record):return self.binding.native_request('POST',UPLOAD_PATH,'application/json',compact(record),verified_context=ctx)
    def read(self,ctx,metric):return self.binding.read_tool(READ_TOOLS[metric],verified_context=ctx)
    def test_exact_native_swift_generated_wire_through_full_store_and_reader(self):
        self.assertEqual(len(WIRE),3)
        grants={p['metric']:self.ctx(p['metric']) for p in WIRE};self.now=sec('2042-05-03')
        for p in WIRE:
            c,w,r=grants[p['metric']];code,receipt,h=self.send(w,p);self.assertEqual((code,receipt,h['cache-control']),(200,{'status':'saved','version':1,'replay':False},'private, no-store'))
            retry=replace(w,session_ref='fixture-renewed');self.assertEqual(self.send(retry,p)[1],{'status':'saved','version':1,'replay':True})
            got=self.read(r,p['metric']);self.assertEqual(got['rows'],[{'day':p['day'],'valueTenths':p['valueTenths']}]);self.assertEqual(got['source'],'noop-computed');self.assertEqual(got['method'],METRICS[p['metric']][0]);self.assertEqual(got['metric'],p['metric']);self.assertEqual(got['expiresInMs'],60000)
            self.assertFalse(any(k in got for k in ('owner','consent','producer_ref','samples','raw')))
    def test_frozen_ui_fixture_matches_fresh_native_to_real_store_projection(self):
        from .fixture_aggregate_wire import build
        fixture=json.loads((Path(__file__).parent/'fixtures'/'aggregate-read-fictional.json').read_text())
        self.assertEqual(build(),fixture)
    def test_default_unregistered_missing_scope_and_no_permission_reuse(self):
        p=WIRE[0];metric=p['metric'];c,w,r=self.ctx(metric,read=False);self.now=sec('2042-05-03')
        self.assertEqual(AggregateBinding().native_request('POST',UPLOAD_PATH,'application/json',compact(p),verified_context=w)[0],404)
        self.assertFalse(AggregateBinding().register_plugin_reads(None,None));self.assertEqual(self.send(replace(w,scopes=frozenset(('widget.stats.read',))),p)[0],401);self.assertEqual(self.send(None,p)[0],401)
        self.assertEqual(self.send(replace(w,authenticated=False),p)[0],401);self.assertEqual(self.send(w,p)[0],200);self.assertEqual(self.read(r,metric)['status'],'unavailable')
        self.assertEqual(self.read(w,metric)['status'],'unavailable')
    def test_partitioned_identity_and_exact_selected_metric(self):
        p=WIRE[0];m=p['metric'];c,w,r=self.ctx(m);other_c,other_w,other_r=self.ctx(m,owner='fictional-other');self.now=sec('2042-05-03')
        self.assertEqual(self.send(w,p)[0],200);self.assertEqual(self.read(other_r,m)['rows'],[])
        self.assertEqual(self.read(replace(r,owner_ref='fictional-unknown'),m)['status'],'unavailable');self.assertEqual(self.read(replace(r,scopes=frozenset((METRICS[WIRE[1]['metric']][5],))),m)['status'],'unavailable')
        self.assertEqual(self.send(w,WIRE[1])[0],401);self.assertEqual(self.send(replace(w,producer_revision='d'*64),p)[0],401)
    def test_exact_request_bounded_body_and_version_correction(self):
        p=WIRE[1];m=p['metric'];c,w,r=self.ctx(m);self.now=sec('2042-05-03');self.assertEqual(self.send(w,p)[0],200)
        bad={**p,'valueTenths':p['valueTenths']+1};self.assertEqual(self.send(w,bad)[0],409)
        corrected={**bad,'requestId':'aaaaaaaa-1111-2222-3333-444444444444','expectedVersion':1};self.assertEqual(self.send(w,corrected)[1]['version'],2)
        self.assertEqual(self.read(r,m)['rows'][0]['valueTenths'],corrected['valueTenths'])
        self.assertEqual(self.send(w,{**corrected,'rawHR':[1,2]})[0],401)
        self.assertEqual(self.binding.native_request('POST',UPLOAD_PATH,'application/json',b'{"metric":"x","metric":"y"}',verified_context=w)[0],401)
        self.assertEqual(self.binding.native_request('GET',UPLOAD_PATH,'application/json',compact(p),verified_context=w)[0],405)
        self.assertEqual(self.binding.native_request('POST',UPLOAD_PATH,'application/json',b'x'*513,verified_context=w)[0],400)
    def test_no_backfill_open_day_and_unknown_is_not_zero(self):
        p=WIRE[1];m=p['metric'];c,w,r=self.ctx(m);self.now=sec('2042-05-03')
        for day in ['2042-04-30','2042-05-01','2042-05-03','2042-05-04']:self.assertEqual(self.send(w,{**p,'day':day})[0],401)
        self.assertEqual(self.read(r,m)['rows'],[]);self.assertEqual(self.send(w,{**p,'valueTenths':0})[0],200);self.assertEqual(self.read(r,m)['rows'][0]['valueTenths'],0)
    def test_deletion_replay_tombstone_and_revocation(self):
        p=WIRE[2];m=p['metric'];c,w,r=self.ctx(m);self.now=sec('2042-05-03');self.assertEqual(self.send(w,p)[0],200)
        with self.assertRaises(AggregateStoreError):self.store.delete_day(replace(c,explicit_owner_submit=False),day=p['day'],request_id='bbbbbbbb-1111-2222-3333-444444444444',expected_version=1)
        req='bbbbbbbb-1111-2222-3333-444444444444';res=self.store.delete_day(c,day=p['day'],request_id=req,expected_version=1);self.assertEqual(res,{'status':'deleted','version':2,'replay':False});self.assertTrue(self.store.delete_day(c,day=p['day'],request_id=req,expected_version=1)['replay']);self.assertEqual(self.read(r,m)['rows'],[]);self.assertEqual(self.send(w,{**p,'expectedVersion':2,'requestId':'cccccccc-1111-2222-3333-444444444444'})[0],409)
        self.assertEqual(self.store.revoke(c),{'status':'revoked'});self.assertEqual(self.store.revoke(c),{'status':'revoked'});self.assertEqual(self.read(r,m)['status'],'unavailable');self.assertEqual(self.send(w,p)[0],401)
        with self.store.db() as db:
            for name in ('aggregate_days','aggregate_receipts','aggregate_grants'):self.assertEqual(db.execute('SELECT COUNT(*) FROM '+name).fetchone()[0],0)
        with self.assertRaises(AggregateStoreError):self.store.consent(c,metric=m,producer_ref=w.producer_ref,producer_revision=REV,time_zone='UTC',expires_at=self.now+1000,allow_plugin_read=True)
    def test_expiry_and_storage_guards(self):
        p=WIRE[0];m=p['metric'];c,w,r=self.ctx(m);self.now=sec('2042-05-03');self.assertEqual(self.send(w,p)[0],200);self.now=sec('2042-05-12');self.assertEqual(self.read(r,m)['status'],'unavailable');self.store.purge_expired()
        with self.store.db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM aggregate_days').fetchone()[0],0)
        self.db.chmod(0o644);self.assertEqual(self.read(r,m)['status'],'unavailable');self.db.chmod(0o600)
    def test_only_explicit_app_read_registration_no_tools_with_write(self):
        p=WIRE[0];m=p['metric'];_,w,r=self.ctx(m);self.now=sec('2042-05-03');self.assertEqual(self.send(w,p)[0],200)
        class Server:
            tools={}
            def tool(self,**kw):
                def decorate(fn):self.tools[kw['name']]=(kw,fn);return fn
                return decorate
        old_mcp=sys.modules.get('mcp');old_types=sys.modules.get('mcp.types');mod=types.ModuleType('mcp');ty=types.ModuleType('mcp.types');ty.ToolAnnotations=lambda **kw:kw;sys.modules['mcp']=mod;sys.modules['mcp.types']=ty
        try:
            s=Server();self.assertTrue(self.binding.register_plugin_reads(s,{m:lambda:r}));self.assertEqual(set(s.tools),{READ_TOOLS[m]});kw,fn=s.tools[READ_TOOLS[m]];self.assertEqual(list(inspect.signature(fn).parameters),[]);self.assertEqual(kw['meta']['ui']['visibility'],['app']);self.assertEqual(kw['meta']['securitySchemes'][0]['scopes'],[METRICS[m][5]]);self.assertTrue(kw['annotations']['readOnlyHint']);self.assertEqual(fn()['rows'][0]['valueTenths'],p['valueTenths']);self.assertNotIn(UPLOAD_PATH,s.tools)
        finally:
            if old_mcp is None:sys.modules.pop('mcp',None)
            else:sys.modules['mcp']=old_mcp
            if old_types is None:sys.modules.pop('mcp.types',None)
            else:sys.modules['mcp.types']=old_types

if __name__=='__main__':unittest.main()
