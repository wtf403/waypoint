import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {randomBytes,createHash} from 'node:crypto';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import http from 'node:http';
import {createNotebookGateway} from './notebook-gateway.mjs';
import {createNotebookGrantStore} from './notebook-grant-store.mjs';
import {READ_SCOPE,CALLBACK} from '../integrations/notebook/adapter.mjs';
const ORIGIN='https://waypoint.403.wtf',P='/api/integrations/notebook/';
const A='00000000-0000-4000-8000-000000000001', B='00000000-0000-4000-8000-000000000002', S='00000000-0000-4000-8000-000000000003';
const rnd=()=>randomBytes(32).toString('base64url');
function fixture({grantTtlMs,enabled=true,approved=true}={}){
 const db=new DatabaseSync(':memory:'),calls=[],credentialNames=[],ownerCalls=[];
 let now=Date.parse('2027-01-02T00:00:00Z'),active=true,tokenIssue=null;
 const clock=()=>now;
 const issuer={auth:{api:{async getSession({headers,query}){
   assert.deepEqual([...headers.keys()],['cookie']);assert.deepEqual(query,{disableCookieCache:true,disableRefresh:true});ownerCalls.push('getSession');
   if(!active)return null;const c=headers.get('cookie');if(!['fixture=owner-session-a','fixture=owner-session-b','fixture=wrong-user'].includes(c))return null;
   const user=c==='fixture=wrong-user'?'other-fictional-owner':'fictional-owner';return {user:{id:user},session:{id:c==='fixture=owner-session-a'?'session-A':'session-B',userId:user,expiresAt:new Date(now+3600000)}};
 }}},ownerOnly:async o=>o==='fictional-owner'&&active,resolveOwnerSubject:async()=>active?'fictional-owner':null};
 const fetcher=async(u,init)=>{const url=String(u);calls.push({url,method:init.method,grantType:init.body?.get('grant_type'),refresh:init.body?.get('refresh_token')});
   assert.equal(init.credentials,'omit');assert.equal(init.redirect,'error');assert.equal(init.cache,'no-store');assert.equal(init.referrerPolicy,'no-referrer');
   if(url==='https://oauth2.googleapis.com/token'){
     assert.equal(init.body.get('client_id'),'fixture-dedicated-client');assert.equal(init.body.get('client_secret'),'fixture-dedicated-secret');
     if(tokenIssue)return tokenIssue(init);
     const v={token_type:'Bearer',access_token:'fixture-access',expires_in:3600};
     return Response.json(init.body.get('grant_type')==='authorization_code'?{...v,scope:READ_SCOPE,refresh_token:'fixture-refresh-token'}:v);
   }
   assert.equal(init.method,'GET');assert.equal(init.headers.authorization,'Bearer fixture-access');
   const nb=id=>({name:'notebooks/'+id,displayName:'Fictional notebook',createTime:'2027-01-01T00:00:00Z'});
   if(url.endsWith('/notebooks?pageSize=50'))return Response.json({notebooks:[nb(A),nb(B)]});
   if(url.endsWith('/notebooks/'+A+'/sources?pageSize=50'))return Response.json({sources:[{name:'notebooks/'+A+'/sources/'+S,displayName:'Fictional reading',mimeType:'text/plain',state:'ACTIVE',originalUrl:'https://example.invalid/notes',textContent:{content:'Never expose this'}}]});
   return Response.json(nb(url.split('/').at(-1)));
 };
 const route=createNotebookGateway({enabled,dedicatedClientApproved:approved,issuer,database:db,storageKey:Buffer.alloc(32,17),clock,grantTtlMs,fetcher,
  readProtected:async name=>{credentialNames.push(name);return name.endsWith('_ID')?'fixture-dedicated-client':'fixture-dedicated-secret'}});
 const request=(path,{action,body={},cookie='fixture=owner-session-a',origin=ORIGIN,bearer,duplicateOrigin=false,method=action?'POST':'GET',intent=action}={})=>{
  const headers=new Headers({cookie});if(method==='POST'){headers.set('content-type','application/json');headers.set('origin',origin);if(intent)headers.set('x-waypoint-notebook-action',intent);headers.set('sec-fetch-site','same-origin')}
  if(bearer)headers.set('authorization',bearer);
  const rawPath=path.split('?')[0];return route(new Request(ORIGIN+path,{method,headers,...(method==='POST'?{body:JSON.stringify(body)}:{})}),{rawPath,authorizationValues:bearer?[bearer]:[],cookieValues:[cookie],contentTypes:method==='POST'?['application/json']:[],originValues:method==='POST'?(duplicateOrigin?[origin,origin]:[origin]):[],intentValues:intent?[intent]:[],bodyPresent:method==='POST'});
 };
 const connect=async()=>{const r=await request(P+'connect',{action:'connect'});assert.equal(r.status,200);const b=await r.json();assert.equal(b.status,'consent-required');const u=new URL(b.authorizationUrl);assert.equal(u.origin,'https://accounts.google.com');assert.equal(u.searchParams.get('scope'),READ_SCOPE);assert.equal(u.searchParams.get('redirect_uri'),CALLBACK);assert.equal(u.searchParams.get('code_challenge_method'),'S256');assert.equal(u.searchParams.has('client_secret'),false);return u.searchParams.get('state')};
 const complete=async(state,options={})=>request(P+'oauth/callback?state='+state+'&code=fixture-code&scope='+encodeURIComponent(READ_SCOPE),options);
 const link=async()=>{const state=await connect(),r=await complete(state);assert.equal(r.status,303);assert.equal(r.headers.get('location'),P+'oauth/result');return state};
 return {db,route,request,connect,complete,link,calls,credentialNames,ownerCalls,advance:t=>now+=t,deactivate:()=>{active=false},clock,tokenIssue:f=>{tokenIssue=f},close:()=>db.close()};
}
test('default disabled and unapproved dedicated client are inert',async()=>{const f=fixture({enabled:false});try{assert.equal((await f.request(P+'connect',{action:'connect'})).status,404);assert.deepEqual([f.calls.length,f.credentialNames.length,f.ownerCalls.length],[0,0,0]);assert.equal(f.db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE type='table'").get().n,0);}finally{f.close()};const g=fixture({approved:false});try{assert.equal((await g.request(P+'connect',{action:'connect'})).status,404);assert.equal(g.ownerCalls.length,0)}finally{g.close()}});
test('same-origin explicit POST, raw cardinality and current owner-only session',async()=>{const f=fixture();try{for(const opts of [{origin:'https://evil.invalid'},{intent:'readSelected'},{duplicateOrigin:true},{cookie:'fixture=wrong-user'},{bearer:'Bearer fictional'},{cookie:'fixture=unknown'}])assert.equal((await f.request(P+'connect',{action:'connect',...opts})).status,403);assert.equal(f.calls.length,0);assert.equal(f.credentialNames.length,0);assert.equal((await f.request(P+'connect',{action:'connect',body:{ownerId:'fictional-owner'}})).status,400);assert.equal((await f.request(P+'connect')).status,403);}finally{f.close()}});
test('dedicated callback state-bound same session, consume once, encrypted pending and grant, fixed result redirect',async()=>{const f=fixture();try{const state=await f.connect();const pending=f.db.prepare('SELECT * FROM notebook_pending').get();assert.equal(pending.state_hash,createHash('sha256').update(state).digest('base64url'));assert(!JSON.stringify(pending).includes('session-A'));assert(!JSON.stringify(pending).includes(state));
 assert.equal((await f.complete(state,{cookie:'fixture=owner-session-b'})).status,303);assert.equal(f.calls.length,0);assert.equal(f.db.prepare('SELECT count(*) AS n FROM notebook_pending').get().n,1);
 const redirect=await f.complete(state);assert.equal(redirect.status,303);assert.equal(redirect.headers.get('location'),P+'oauth/result');assert.equal(redirect.headers.get('referrer-policy'),'no-referrer');assert.equal(f.calls.length,1);assert.equal(f.db.prepare('SELECT count(*) AS n FROM notebook_pending').get().n,0);
 const stored=f.db.prepare('SELECT * FROM notebook_grant').get();assert(!Buffer.from(stored.cipher).toString('utf8').includes('fixture-refresh-token'));assert(!JSON.stringify(stored).includes('fictional-owner'));assert(!JSON.stringify(stored).includes('fixture-access'));
 await f.complete(state);assert.equal(f.calls.length,1);const result=await f.request(P+'oauth/result');assert.equal(result.status,200);assert.match(await result.text(),/connection is available/);assert.equal(f.calls.length,1);
 }finally{f.close()}});
test('expired/invalid/duplicate state and provider denial never exchange',async()=>{const f=fixture();try{let state=await f.connect();await f.request(P+'oauth/callback?state='+state+'&state='+state+'&code=fixture-code');assert.equal(f.calls.length,0);f.advance(300001);await f.complete(state);assert.equal(f.calls.length,0);state=await f.connect();await f.request(P+'oauth/callback?state='+state+'&error=access_denied');await f.complete(state);assert.equal(f.calls.length,0);assert.equal(f.db.prepare('SELECT count(*) AS n FROM notebook_pending').get().n,0);}finally{f.close()}});
test('reauthorization lost during exchange and expanded scope do not persist',async()=>{const f=fixture();try{const state=await f.connect();f.tokenIssue(()=>{f.deactivate();return Response.json({token_type:'Bearer',access_token:'fixture-access',expires_in:3600,scope:READ_SCOPE,refresh_token:'fixture-refresh-token'})});await f.complete(state);assert.equal(f.db.prepare('SELECT count(*) AS n FROM notebook_grant').get().n,0);}finally{f.close()};const g=fixture();try{const state=await g.connect();g.tokenIssue(()=>Response.json({token_type:'Bearer',access_token:'fixture-access',expires_in:3600,scope:READ_SCOPE+' https://www.googleapis.com/auth/drive',refresh_token:'fixture-refresh-token'}));await g.complete(state);assert.equal(g.db.prepare('SELECT count(*) AS n FROM notebook_grant').get().n,0);}finally{g.close()}});
test('no implicit account listing, explicit selected metadata only and local disconnect',async()=>{const f=fixture();try{let r=await f.request(P+'read-selected',{action:'readSelected'});assert.equal((await r.json()).status,'disconnected');assert.equal(f.calls.length,0);await f.link();r=await f.request(P+'read-selected',{action:'readSelected'});assert.deepEqual((await r.json()).notebooks,[]);assert.equal(f.calls.length,1);
 const candidates=await (await f.request(P+'list-candidates',{action:'listCandidates'})).json();assert.equal(candidates.notebooks.length,2);assert(!JSON.stringify(candidates).includes('fixture-access'));
 const selected=await (await f.request(P+'select',{action:'select',body:{notebooks:[{id:A,openUrl:'https://notebook.google.com/notebook/'+A}]}})).json();assert.equal(selected.status,'selected');
 const start=f.calls.length;const snapshot=await (await f.request(P+'read-selected',{action:'readSelected'})).json();assert.equal(snapshot.status,'ready');assert.equal(snapshot.notebooks.length,1);assert.equal(snapshot.notebooks[0].id,A);assert(!JSON.stringify(snapshot).includes('Never expose this'));assert(!JSON.stringify(snapshot).includes('fixture-refresh-token'));assert.deepEqual(f.calls.slice(start).map(x=>x.url),['https://oauth2.googleapis.com/token','https://notebook.googleapis.com/v1/notebooks/'+A,'https://notebook.googleapis.com/v1/notebooks/'+A+'/sources?pageSize=50']);
 const before=f.calls.length;await f.request(P+'disconnect',{action:'disconnect'});assert.equal(f.calls.length,before);assert.equal((await (await f.request(P+'read-selected',{action:'readSelected'})).json()).status,'disconnected');assert.equal(f.db.prepare('SELECT count(*) AS n FROM notebook_grant').get().n,0);
 }finally{f.close()}});
test('cross-process lease fence and owner partition prevent stale completion/overwrite',async()=>{const dir=mkdtempSync(join(tmpdir(),'notebook-fixture-'));const path=join(dir,'fixture.sqlite');const db1=new DatabaseSync(path),db2=new DatabaseSync(path),key=Buffer.alloc(32,23);let now=1000000;const clock=()=>now;try{const a=createNotebookGrantStore({database:db1,storageKey:key,clock}),b=createNotebookGrantStore({database:db2,storageKey:key,clock});
 const l=a.acquire('owner-A','connect');assert(l);assert.equal(b.acquire('owner-A','disconnect'),null);const state=rnd(),grant=rnd();await l.pendingStore.put(state,{ownerId:'owner-A',sessionId:'session-A',verifier:rnd(),expiresAt:now+300000,previousGrantId:null});
 now+=14001;const winner=b.acquire('owner-A','disconnect');assert(winner);await winner.pendingStore.cancelOwner('owner-A');await assert.rejects(l.vault.replaceGrant('owner-A',null,{grantId:grant,revision:0,scope:READ_SCOPE,refreshToken:'fictional-refresh',selected:[]}));l.release();assert.equal(winner.assertActive(),true);assert.equal(await winner.vault.get('owner-A'),null);winner.release();
 const a2=a.acquire('owner-A','complete');assert(await a2.vault.replaceGrant('owner-A',null,{grantId:grant,revision:0,scope:READ_SCOPE,refreshToken:'fixture-A',selected:[]}));a2.release();const other=b.acquire('owner-B','readSelected');assert.equal(await other.vault.get('owner-B'),null);await assert.rejects(other.vault.get('owner-A'));other.release();
 }finally{db1.close();db2.close();rmSync(dir,{recursive:true,force:true})}});
test('expiry, refresh CAS, selection CAS, encrypted corruption fail closed',async()=>{const db=new DatabaseSync(':memory:'),key=Buffer.alloc(32,21);let now=1000000;try{const s=createNotebookGrantStore({database:db,storageKey:key,clock:()=>now,grantTtlMs:60000});const id=rnd();let l=s.acquire('fixture-owner','complete');assert(await l.vault.replaceGrant('fixture-owner',null,{grantId:id,revision:0,scope:READ_SCOPE,refreshToken:'fictional-refresh',selected:[]}));assert.equal(await l.vault.rotateRefresh('fixture-owner',id,'wrong','replacement'),false);assert(await l.vault.rotateRefresh('fixture-owner',id,'fictional-refresh','replacement'));assert(await l.vault.replaceSelection('fixture-owner',id,0,[{id:A,openUrl:null}]));assert.equal(await l.vault.replaceSelection('fixture-owner',id,0,[]),false);assert.equal((await l.vault.get('fixture-owner')).refreshToken,'replacement');l.release();now+=60001;l=s.acquire('fixture-owner','readSelected');assert.equal(await l.vault.get('fixture-owner'),null);l.release();
 l=s.acquire('fixture-owner','complete');assert(await l.vault.replaceGrant('fixture-owner',null,{grantId:rnd(),revision:0,scope:READ_SCOPE,refreshToken:'fictional-refresh',selected:[]}));l.release();db.exec("UPDATE notebook_grant SET tag=zeroblob(16)");l=s.acquire('fixture-owner','readSelected');await assert.rejects(l.vault.get('fixture-owner'));l.release();}finally{db.close()}});
test('dedicated database guard rejects unrelated schema before setup; rate limits and gateway expiry fail closed',async()=>{
 const wrong=new DatabaseSync(':memory:');try{wrong.exec('CREATE TABLE session(id TEXT)');assert.throws(()=>createNotebookGrantStore({database:wrong,storageKey:Buffer.alloc(32,11)}));assert.equal(wrong.prepare("SELECT count(*) AS n FROM sqlite_master WHERE name LIKE 'notebook_%'").get().n,0)}finally{wrong.close()}
 const f=fixture({grantTtlMs:60000});try{await f.link();f.advance(60001);const before=f.calls.length;assert.equal((await(await f.request(P+'read-selected',{action:'readSelected'})).json()).status,'disconnected');assert.equal(f.calls.length,before);await f.connect();await f.connect();assert.equal((await f.request(P+'connect',{action:'connect'})).status,409);assert.equal(f.calls.length,before)}finally{f.close()}
});
