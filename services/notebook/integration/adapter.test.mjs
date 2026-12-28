import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { CALLBACK, createNotebookAdapter, READ_SCOPE } from './adapter.mjs';

const A = '550e8400-e29b-41d4-a716-446655440000';
const B = '550e8400-e29b-41d4-a716-446655440001';
const S = '770e8400-e29b-41d4-a716-446655440111';
const owner = { ownerId: 'fictional-owner', sessionId: 'fixture-session' };
const second = { ownerId: 'other-fictional-owner', sessionId: 'other-session' };
const unavailable = { schemaVersion: 1, status: 'unavailable' };
const disconnected = {schemaVersion:1,status:'disconnected'};
const hash = str => createHash('sha256').update(str).digest('base64url');
const json = (v, status = 200) => Response.json(v, {status});
const notebook = x => ({ name:'notebooks/'+x,displayName:'Fictional notebook',createTime:'2026-11-20T09:00:00Z' });
const source = x => ({name:'notebooks/'+x+'/sources/'+S,displayName:'Fictional reading',mimeType:'text/html',
  state:'ACTIVE',originalUrl:'https://example.invalid/reference',error:{message:'private detail'},textContent:{content:'must not project'}});
function fixture(opts = {}) {
  const pending = new Map(), vaults = new Map(), calls = [], reads = [], gates = [];
  let now = Date.parse('2026-12-26T00:00:00Z'), responseHook = null;
  const adapter = createNotebookAdapter({
    enabled: opts.enabled ?? true,
    clock: () => now,
    authorizeOwner: async (c,a) => { gates.push(a); return c?.authorized ? c.identity : null; },
    pendingStore: {
      cancelOwner: async o => { for (const [k,p] of pending) if(p.ownerId===o) pending.delete(k); },
      put: async (key,data) => { assert(!pending.has(key)); pending.set(key, data); },
      consume: async (key,o,s,t) => {
        const p = pending.get(key);
        if (!p || p.ownerId!==o || p.sessionId!==s || p.expiresAt<=t) return null;
        pending.delete(key); return p;
      },
    },
    vault: {
      get: async o => structuredClone(vaults.get(o) ?? null),
      replaceGrant: async(o,expected,g) => {
        if ((vaults.get(o)?.grantId ?? null)!==expected) return false;
        vaults.set(o, structuredClone(g)); return true;
      },
      rotateRefresh: async(o,g,previous,next) => {
        const record = vaults.get(o);
        if (record?.grantId!==g || record.refreshToken!==previous) return false;
        record.refreshToken=next; return true;
      },
      replaceSelection: async(o,g,r,selected) => {
        const record = vaults.get(o);
        if (record?.grantId!==g || record.revision!==r) return false;
        record.selected=structuredClone(selected); record.revision++; return true;
      },
      remove: async(o,g) => {
        if (vaults.get(o)?.grantId!==g) return false;
        vaults.delete(o); return true;
      }
    },
    readProtected: async name => { reads.push(name); return name.endsWith('_ID')?'fixture-client':'fixture-secret';},
    transport: async (url, init) => {
      calls.push({url,method:init.method});
      assert.equal(init.credentials,'omit'); assert.equal(init.redirect,'error');
      assert.equal(init.cache, 'no-store'); assert.equal(init.referrerPolicy,'no-referrer');
      const custom = await responseHook?.(url,init); if (custom) return custom;
      if (url==='https://oauth2.googleapis.com/token') {
        assert.equal(init.method,'POST'); assert.equal(init.body.get('client_secret'),'fixture-secret');
        const base={token_type:'Bearer',access_token:'fixture-access',expires_in:3600};
        return json(init.body.get('grant_type')==='authorization_code'?
          {...base,scope:READ_SCOPE,refresh_token:'fixture-refresh'}:base);
      }
      assert.equal(init.headers.authorization,'Bearer fixture-access'); assert.equal(init.method,'GET');
      const path=new URL(url).pathname.replace('/v1','');
      if(path==='/notebooks') return json({notebooks:[notebook(A),notebook(B)],nextPageToken:'private cursor'});
      if(path.endsWith('/sources')) return json({sources:[source(path.split('/')[2])],nextPageToken:'not a count'});
      return json(notebook(path.split('/')[2]));
    }
  });
  const ctx={authorized:true,identity:owner};
  return {adapter,ctx, pending,vaults,calls,reads,gates,advance:t=>now+=t,hook:h=>{responseHook=h;}};
}
async function connect(f,c=f.ctx) {
  const start=await f.adapter.connect(c);
  assert.equal(start.status,'consent-required');
  const u=new URL(start.authorizationUrl);
  const result=await f.adapter.complete(c,{state:u.searchParams.get('state'),code:'fixture-code'});
  assert.equal(result.status,'connected'); return u;
}
test('default disabled has no gate, storage, protected or network work', async()=>{
  assert.deepEqual(await createNotebookAdapter().readSelected({}),disconnected);
  const f=fixture({enabled:false});
  for(const method of Object.keys(f.adapter)) assert.deepEqual(await f.adapter[method](f.ctx,{}),disconnected);
  assert.deepEqual([f.gates.length,f.reads.length,f.calls.length,f.pending.size,f.vaults.size],[0,0,0,0,0]);
});
test('disconnected and unauthorized do not call Google or read credentials', async()=>{
  const f=fixture();
  assert.deepEqual(await f.adapter.readSelected(f.ctx),disconnected);
  assert.deepEqual(await f.adapter.connect({authorized:false}),unavailable);
  assert.deepEqual([f.calls.length,f.reads.length],[0,0]);
});
test('dedicated readonly grant, PKCE, one-use state, no secrets in authorization URL',async()=>{
  const f=fixture();
  const start=await f.adapter.connect(f.ctx);
  const u=new URL(start.authorizationUrl),state=u.searchParams.get('state'), p=f.pending.get(hash(state));
  assert.equal(u.origin,'https://accounts.google.com'); assert.equal(u.pathname,'/o/oauth2/v2/auth');
  assert.equal(u.searchParams.get('scope'),READ_SCOPE); assert.equal(u.searchParams.get('redirect_uri'),CALLBACK);
  assert.equal(u.searchParams.get('code_challenge_method'),'S256');
  assert.equal(u.searchParams.get('code_challenge'),hash(p.verifier));
  assert.equal(u.searchParams.get('include_granted_scopes'),'false'); assert.equal(u.searchParams.has('client_secret'),false);
  assert.deepEqual(await f.adapter.complete({authorized:true,identity:second},{state,code:'fake'}),unavailable);
  assert.equal(f.calls.length,0);
  f.hook((url,init)=>{ if(url.endsWith('/token')) assert.equal(init.body.get('code_verifier'),p.verifier); });
  assert.equal((await f.adapter.complete(f.ctx,{state,code:'fake'})).status,'connected');
  assert.deepEqual(await f.adapter.complete(f.ctx,{state,code:'fake'}),unavailable);
  assert.equal(f.calls.length,1);
  assert.deepEqual(f.vaults.get(owner.ownerId).selected,[]);
});
test('expired state never reaches Google', async()=>{
  const f=fixture();const start=await f.adapter.connect(f.ctx);f.advance(300001);
  assert.deepEqual(await f.adapter.complete(f.ctx,{state:new URL(start.authorizationUrl).searchParams.get('state'),code:'fake'}),unavailable);
  assert.equal(f.calls.length,0);
});
test('incorrect/broader scope rejected; no grant stored', async()=>{
  const f=fixture();
  f.hook(()=>json({token_type:'Bearer',access_token:'fixture-access',refresh_token:'fixture-refresh',expires_in:3600,
      scope:READ_SCOPE+' https://www.googleapis.com/auth/drive'}));
  const start=await f.adapter.connect(f.ctx);
  assert.deepEqual(await f.adapter.complete(f.ctx,{state:new URL(start.authorizationUrl).searchParams.get('state'),code:'fake'}),unavailable);
  assert.equal(f.vaults.size,0);
});
test('fresh grant empty selected snapshot makes no Google call; explicit candidates bounded',async()=>{
  const f=fixture();await connect(f);f.calls.length=0;
  const snap=await f.adapter.readSelected(f.ctx);assert.equal(snap.status,'ready');assert.deepEqual(snap.notebooks,[]);
  assert.equal(f.calls.length,0);
  const list=await f.adapter.listCandidates(f.ctx);
  assert.equal(list.notebooks.length,2);assert.equal(list.truncated,true);
  assert.equal('nextPageToken'in list,false);
  assert.deepEqual(f.calls.map(c=>c.url),['https://oauth2.googleapis.com/token','https://notebook.googleapis.com/v1/notebooks?pageSize=50']);
});
test('selection accepts only exact UUID and optional matching Google URL; read only selected notebook metadata', async()=>{
  const f=fixture();await connect(f);f.calls.length=0;
  for(const bad of [[{id:'../random'}],[{id:A,openUrl:'https://notebook.google.com/notebook/'+B}],[{id:A},{id:A.toUpperCase()}],[{id:A,url:'https://example.invalid'}]]) {
    assert.deepEqual(await f.adapter.select(f.ctx,bad),unavailable);
  }
  assert.equal(f.calls.length,0);
  const openUrl='https://notebook.google.com/notebook/'+A;
  assert.equal((await f.adapter.select(f.ctx,[{id:A,openUrl}])).status,'selected');
  f.calls.length=0;
  const snap=await f.adapter.readSelected(f.ctx);
  assert.equal(snap.status,'ready');
  assert.equal(snap.notebooks.length,1);const n=snap.notebooks[0];
  assert.equal(n.id,A);assert.equal(n.openUrl,openUrl);
  assert.equal(n.sourceCount,1);assert.equal(n.sourceCountTruncated,true);
  assert.equal(n.sources[0].originalUrl,'https://example.invalid/reference');
  assert.equal(n.sources[0].createdAt,null);
  assert.equal('textContent'in n.sources[0],false);assert.equal('error'in n.sources[0],false);
  assert.deepEqual(f.calls.map(c=>c.url),['https://oauth2.googleapis.com/token','https://notebook.googleapis.com/v1/notebooks/'+A,'https://notebook.googleapis.com/v1/notebooks/'+A+'/sources?pageSize=50']);
});
test('wrong parent fails closed; provider URLs never fetched; credential-bearing URL omitted', async()=>{
  const f=fixture();await connect(f);await f.adapter.select(f.ctx,[{id:A}]);
  f.hook(url=>url.endsWith('/sources?pageSize=50')?json({sources:[source(B)]}):null);
  assert.deepEqual(await f.adapter.readSelected(f.ctx),unavailable);
  f.hook(url=>url.endsWith('/sources?pageSize=50')?json({sources:[{...source(A),originalUrl:'https://example.invalid/file?credential=private'}]}):null);
  const snap=await f.adapter.readSelected(f.ctx);assert.equal(snap.status,'ready');
  assert.equal(snap.notebooks[0].openUrl,null);assert.equal(snap.notebooks[0].sources[0].originalUrl,null);
  assert(f.calls.every(c=>c.url.startsWith('https://notebook.googleapis.com/')||c.url==='https://oauth2.googleapis.com/token'));
});
test('rate limit/auth/oversize errors are generic unavailable, no raw response',async()=>{
  const f=fixture();await connect(f);await f.adapter.select(f.ctx,[{id:A}]);
  for(const status of [401,403,429,500]) {
    f.hook(url=>url.includes('notebook.googleapis.com')?json({error:{message:'do not disclose'}},status):null);
    assert.deepEqual(await f.adapter.readSelected(f.ctx),unavailable);
  }
  f.hook(url=>url.includes('notebook.googleapis.com')?json({data:'x'.repeat(600000)}):null);
  assert.deepEqual(await f.adapter.readSelected(f.ctx),unavailable);
});
test('replace account clears selection; grant is per-owner; disconnect is local only',async()=>{
  const f=fixture();await connect(f);await f.adapter.select(f.ctx,[{id:A}]);
  const secondCtx={authorized:true,identity:second};assert.deepEqual(await f.adapter.readSelected(secondCtx),disconnected);
  await connect(f,secondCtx);await f.adapter.select(secondCtx,[{id:B}]);
  await connect(f);assert.deepEqual((await f.adapter.readSelected(f.ctx)).notebooks,[]);
  assert.equal((await f.adapter.readSelected(secondCtx)).notebooks[0].id,B);
  f.calls.length=0;assert.deepEqual(await f.adapter.disconnect(f.ctx),disconnected);assert.equal(f.calls.length,0);
  assert.equal(f.vaults.has(second.ownerId),true);assert.equal(f.vaults.has(owner.ownerId),false);
});
test('owner changes mid-request suppress projection and selection update',async()=>{
  const f=fixture();await connect(f);
  f.hook(url=>{if(url.includes('notebook.googleapis.com')) f.ctx.identity=second;return null;});
  assert.deepEqual(await f.adapter.select(f.ctx,[{id:A}]),unavailable);
  assert.deepEqual(f.vaults.get(owner.ownerId).selected,[]);
});

test('disconnect or repeated connect cancels older owner pending consent without touching other owner', async()=>{
  const f=fixture();
  const stateFrom = r => new URL(r.authorizationUrl).searchParams.get('state');
  const state1=stateFrom(await f.adapter.connect(f.ctx));
  const otherCtx={authorized:true,identity:second};
  const otherState=stateFrom(await f.adapter.connect(otherCtx));
  const state2=stateFrom(await f.adapter.connect(f.ctx));
  assert.deepEqual(await f.adapter.complete(f.ctx,{state:state1,code:'fake'}),unavailable);
  await f.adapter.disconnect(f.ctx);
  assert.deepEqual(await f.adapter.complete(f.ctx,{state:state2,code:'fake'}),unavailable);
  assert.equal(f.calls.length,0);
  assert.equal((await f.adapter.complete(otherCtx,{state:otherState,code:'fake'})).status,'connected');
});
