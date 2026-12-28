import assert from 'node:assert/strict';
import test from 'node:test';
import {createMemoryRecentOwnerGateway,ORIGIN,PREFIX,SCOPE} from './browser_gateway.mjs';

function fixture(extra={}){
 let now=1700000000000,owner='demo-account',seq=0,reads=0,approvals=0,revoked=0;
 const issuer={resolveOwnerSubject:async()=> 'demo-account',ownerOnly:async o=>o==='demo-account',
   auth:{api:{getSession:async()=> owner?{user:{id:owner},session:{id:'demo-session',userId:owner,expiresAt:new Date(now+360000)}}:null}}};
 const control={approve:async()=>{approvals++;return true;},revoke:async()=>{revoked++;return true;}};
 const mockRead=async grant=>{reads++;return {status:'ready',windowDays:grant.windowDays,
   observedAt:new Date(now).toISOString(),rows:[{id:'00000000-0000-4000-8000-000000000001',
     createdAt:new Date(now-1000).toISOString(),text:'fictional memory'}]};};
 const gate=createMemoryRecentOwnerGateway({enabled:true,
   policy:{schemaVersion:1,mode:'owner-recent-readonly-v1',scope:SCOPE,bindingRef:'demo-store',accountRef:'demo-account'},
   issuer,control,read:mockRead,clock:()=>now,issue:()=>String(++seq).padStart(43,'a'),...extra});
 async function call(action,body={},opts={}){
    const rawPath=PREFIX+action,headers=new Headers({'content-type':'application/json','origin':ORIGIN,
      'cookie':'fictional_session=1','x-waypoint-memory-action':action,...opts.headers});
    const request=new Request(ORIGIN+rawPath+(opts.query||''),{method:opts.method||'POST',headers,body:opts.raw||JSON.stringify(body)});
    const r=await gate.route(request,{rawPath,authorizationValues:[],cookieValues:['fictional_session=1'],
      originValues:[ORIGIN],contentTypes:['application/json'],intentValues:[action],...opts.ctx});
    return {code:r.status,value:r.headers.get('content-type')?.includes('json')?await r.json():null};
 }
 return {call,gate,advance:t=>now+=t,setOwner:o=>owner=o,get counts(){return {reads,approvals,revoked}}};
}
async function approve(f,days=30){
 const p=await f.call('proposal',{windowDays:days});
 assert.equal(p.code,200);assert.equal(p.value.status,'approval_required');
 assert.equal(p.value.maxRows,5);assert.equal(p.value.scope,SCOPE);
 return f.call('approve',{proposalId:p.value.proposalId,consent:true});
}
test('defaults never call owner or provider',async()=>{
 const f=fixture({enabled:false});
 assert.equal((await f.call('proposal',{windowDays:30})).code,404);
 assert.deepEqual(f.counts,{reads:0,approvals:0,revoked:0});
});
test('proposal and approval do not query provider; explicit read projects date+text only',async()=>{
 const f=fixture();
 assert.equal((await f.call('read')).code,403);
 const result=await approve(f);
 assert.equal(result.code,200);assert.equal(result.value.status,'approved');
 assert.deepEqual(f.counts,{reads:0,approvals:1,revoked:0});
 const r=await f.call('read');
 assert.equal(r.code,200);assert.equal(r.value.rows.length,1);
 assert.deepEqual(Object.keys(r.value.rows[0]).sort(),['createdAt','text']);
 assert.equal(f.counts.reads,1);
 assert.equal((await f.call('read')).code,403); // no polling
 await f.gate.close();
});
test('non-owner, changed session and wrong action rejected',async()=>{
 const f=fixture();f.setOwner('foreign');
 assert.equal((await f.call('proposal',{windowDays:7})).code,403);
 f.setOwner('demo-account');
 assert.equal((await f.call('proposal',{windowDays:7},{ctx:{originValues:['https://other.invalid']}})).code,403);
 assert.equal((await f.call('proposal',{windowDays:7},{ctx:{authorizationValues:['Bearer fake']}})).code,403);
 assert.equal((await f.call('proposal',{windowDays:7},{ctx:{intentValues:['read']}})).code,403);
 assert.deepEqual(f.counts,{reads:0,approvals:0,revoked:0});
});
test('owner-supplied IDs/namespace or duplicate consent fields rejected',async()=>{
 const f=fixture();
 assert.equal((await f.call('proposal',{windowDays:7,owner:'foreign'})).code,400);
 assert.equal((await f.call('proposal',{}, {raw:'{"windowDays":7,"windowDays":30}'})).code,400);
 const p=await f.call('proposal',{windowDays:7});
 assert.equal((await f.call('approve',{proposalId:p.value.proposalId,consent:false})).code,400);
 assert.equal((await f.call('approve',{proposalId:p.value.proposalId,consent:true})).code,200);
 assert.equal((await f.call('approve',{proposalId:p.value.proposalId,consent:true})).code,403);
 assert.equal(f.counts.approvals,1);
});
test('expired proposal and revoked grant no reads',async()=>{
 const f=fixture();const p=await f.call('proposal',{windowDays:90});f.advance(120001);
 assert.equal((await f.call('approve',{proposalId:p.value.proposalId,consent:true})).code,403);
 assert.equal((await approve(f)).code,200);
 assert.equal((await f.call('disconnect')).code,200);
 assert.equal((await f.call('read')).code,403);assert.deepEqual(f.counts,{reads:0,approvals:1,revoked:1});
});
test('grant expiration no read',async()=>{
 const f=fixture();await approve(f);f.advance(300001);
 assert.equal((await f.call('read')).code,403);
 assert.equal(f.counts.reads,0);
});
test('revocation during in-flight read discards result',async()=>{
 let finish,start;const started=new Promise(r=>start=r);
 const f=fixture({read:async grant=>{start();return new Promise(r=>finish=()=>r({status:'ready',rows:[],windowDays:grant.windowDays,observedAt:'2023-11-14T22:13:20.000Z'}));}});
 await approve(f);const read=f.call('read');await started;
 assert.equal((await f.call('disconnect')).code,200);finish();
 const result=await read;assert.equal(result.code,503);
 assert.equal(f.counts.revoked,1);
});
test('provider malformed or extra data never reaches owner browser',async()=>{
 const f=fixture({read:async()=>({status:'ready',rows:[],windowDays:30,observedAt:'2023-11-14T22:13:20.000Z',vectors:[1]})});
 await approve(f);assert.equal((await f.call('read')).code,503);
});

import {createMemoryRecentOwnerPage} from './owner_page.mjs';
test('optional owner page exact first-party path, frame denied, no automatic read or HTML insertion',async()=>{
 const path='/auth/integrations/memory/recent',request=new Request(ORIGIN+path);
 assert.equal(createMemoryRecentOwnerPage()(request,{rawPath:path}).status,404);
 const r=createMemoryRecentOwnerPage({enabled:true})(request,{rawPath:path});
 assert.equal(r.status,200);assert.equal(r.headers.get('x-frame-options'),'DENY');
 assert.match(await r.text(),/Allow recent previews for 5 minutes/);
 const script=path+'/browser.js';
 const js=createMemoryRecentOwnerPage({enabled:true})(new Request(ORIGIN+script),{rawPath:script});
 const src=await js.text();assert.equal(js.status,200);
 assert.match(src,/byId\('read'\)\.addEventListener\('click'/);
 assert.ok(!src.includes('innerHTML')&&!src.includes('localStorage')&&!src.includes('setInterval'));
 assert.match(src,/text\.textContent=row\.text/);
});
