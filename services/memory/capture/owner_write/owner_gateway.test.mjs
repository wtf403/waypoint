import test from 'node:test';
import assert from 'node:assert/strict';
import {Script} from 'node:vm';
import {createOwnerCaptureGateway,textDraft,ORIGIN,PAGE,PREFIX,CAPTURE_PATHS} from './owner_gateway.mjs';
import {ownerSession} from '../../activation/browser_gateway.mjs';
import {SCOPE,createCaptureBridge} from './write_bridge.mjs';
const NOW=Date.parse('2027-01-02T00:00:00Z');
const policy={schemaVersion:1,mode:'owner-explicit-text-v1',scope:SCOPE,accountRef:'fictional-owner',bindingRef:'fictional-store',localProcessingApproved:true};
function fixture(){
 let clock=NOW,owner='fictional-owner',writes=[],after=()=>{},result={status:'saved',count:1};
 const issuer={resolveOwnerSubject:async()=>owner,ownerOnly:async o=>o===owner&&owner==='fictional-owner',
 auth:{api:{getSession:async({headers,query})=>{assert.deepEqual([...headers.keys()],['cookie']);assert.deepEqual(query,{disableCookieCache:true,disableRefresh:true});
  const cookie=headers.get('cookie');if(!['fixture=A','fixture=B'].includes(cookie))return null;
  return {user:{id:owner},session:{id:cookie==='fixture=A'?'sessionA':'sessionB',userId:owner,expiresAt:new Date(clock+600000)}};
 }}}};
 const opts={enabled:true,policy,issuer,ownerSessionFactory:ownerSession,clock:()=>clock,write:async grant=>{writes.push(grant);after();return result;}};
 return {opts,writes,advance:ms=>clock+=ms,setOwner:x=>owner=x,after:x=>after=x,result:x=>result=x};
}
function direct(g,path,{action,cookie='fixture=A',body={},raw,extra={},ctx={}}={}){
 const headers=new Headers(cookie?{cookie}:{});
 if(action){headers.set('Content-Type','application/json');headers.set('Origin',ORIGIN);headers.set('X-Waypoint-Memory-Capture-Action',action);headers.set('Sec-Fetch-Site','same-origin');}
 for(const [k,v] of Object.entries(extra))headers.set(k,v);
 return g.route(new Request(ORIGIN+path,{method:action?'POST':'GET',headers,...(action?{body:raw??JSON.stringify(body)}:{})}),
  {rawPath:path.split('?')[0],authorizationValues:headers.has('authorization')?[headers.get('authorization')]:[],cookieValues:cookie?[cookie]:[],
   contentTypes:action?['application/json']:[],originValues:action?[ORIGIN]:[],intentValues:action?[action]:[],bodyPresent:!!action,...ctx});
}
async function proposal(g,text='Fictional reviewed note'){
 const r=await direct(g,PREFIX+'proposal',{action:'proposal',body:{text}});assert.equal(r.status,200);
 return r.json();
}
const save=(g,id,opts={})=>direct(g,PREFIX+'save',{action:'save',body:{proposalId:id,confirm:true},...opts});
test('defaults off before identity or transport; exact text normalization excludes invalid and credential shapes',()=>{
 const g=createOwnerCaptureGateway({issuer:new Proxy({},{get(){throw Error('never')}}),write:()=>{throw Error('never')}});
 assert.equal(g.available,false);assert.equal(g.route,undefined);
 assert.equal(createCaptureBridge().available,false);
 assert.equal(CAPTURE_PATHS.length,5);assert.equal(new Set(CAPTURE_PATHS).size,5);
 assert(textDraft('Fictional\nUTF8 π'));
 for(const s of ['', ' ', 'x'.repeat(2049),'\u202e hidden','\ud800','ghp_'+'X'.repeat(36)])assert.equal(textDraft(s),null);
 assert.equal(createOwnerCaptureGateway({...fixture().opts,policy:{...policy,scope:'memory.preview_recent_selected'}}).available,false);
});
test('static owner-only page/script and no writes on load or proposal; exact one confirm, replay denied',async()=>{
 const f=fixture(),g=createOwnerCaptureGateway(f.opts);assert(g.available);
 for(const path of [PAGE,PAGE+'/browser.js']){
  assert.equal((await direct(g,path,{cookie:null})).status,403);
  assert.equal((await direct(g,path,{extra:{Authorization:'Bearer fixture-mcp'}})).status,403);
  assert.equal((await direct(g,path+'?x=1')).status,403);
  const r=await direct(g,path);assert.equal(r.status,200);assert.equal(r.headers.get('cache-control'),'private, no-store');
  if(path.endsWith('.js')){const script=await r.text();assert.doesNotThrow(()=>new Script(script));assert(!script.includes('localStorage'));}
 }
 assert.deepEqual(f.writes,[]);
 const p=await proposal(g,'Fictional\nUTF8 π');assert.equal(p.text,'Fictional\nUTF8 π');assert.equal(p.digest,textDraft(p.text).digest);
 assert.deepEqual(f.writes,[]);
 const r=await save(g,p.proposalId);assert.equal(r.status,200);assert.deepEqual(await r.json(),{status:'saved',count:1});
 assert.equal(f.writes.length,1);const grant=f.writes[0];assert.equal(grant.text,p.text);assert.equal(grant.scope,SCOPE);
 assert.equal(grant.bindingRef,policy.bindingRef);assert.equal(grant.sessionRef,'sessionA');
 assert.equal((await save(g,p.proposalId)).status,403);assert.equal(f.writes.length,1);
});
test('wrong session, duplicate/mixed headers, CSRF or edited/expired/cancelled proposal never dispatch',async()=>{
 const f=fixture(),g=createOwnerCaptureGateway(f.opts);
 for(const opts of [{ctx:{originValues:[ORIGIN,ORIGIN]}},{ctx:{cookieValues:['fixture=A','fixture=B']}},
   {extra:{Origin:'https://wrong.invalid'}},{extra:{Authorization:'Bearer fixture-native'}},
   {ctx:{intentValues:['save']}},{raw:'{"text":"a","text":"b"}'}]){
  const r=await direct(g,PREFIX+'proposal',{action:'proposal',body:{text:'Fictional'},...opts});assert(r.status===403||r.status===400);
 }
 let p=await proposal(g);assert.equal((await save(g,p.proposalId,{cookie:'fixture=B'})).status,403);
 assert.equal((await save(g,p.proposalId)).status,403);
 p=await proposal(g);assert.equal((await save(g,p.proposalId,{body:{proposalId:p.proposalId,confirm:true,text:'new content'}})).status,400);
 assert.equal((await direct(g,PREFIX+'cancel',{action:'cancel',body:{proposalId:p.proposalId}})).status,200);
 assert.equal((await save(g,p.proposalId)).status,403);
 p=await proposal(g);f.advance(120001);assert.equal((await save(g,p.proposalId)).status,403);assert.deepEqual(f.writes,[]);
});
test('uncertain result never reports saved and consumed proposal never repeats; session revoked after dispatch uncertain',async()=>{
 const f=fixture(),g=createOwnerCaptureGateway(f.opts);
 let p=await proposal(g);f.result({status:'uncertain',count:0});let r=await save(g,p.proposalId);
 assert.equal(r.status,503);assert.deepEqual(await r.json(),{status:'uncertain',count:0});assert.equal((await save(g,p.proposalId)).status,403);
 p=await proposal(g);f.result({status:'saved',count:1});f.after(()=>f.setOwner('foreign'));r=await save(g,p.proposalId);
 assert.equal(r.status,503);assert.deepEqual(await r.json(),{status:'uncertain',count:0});assert.equal(f.writes.length,2);
});
