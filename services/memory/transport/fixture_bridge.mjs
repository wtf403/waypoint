// Fictional only: invoked inside the nonroot isolated Linux fixture directory.
import assert from 'node:assert/strict';
import {writeFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {createRecentBridge,makeRequestFrame} from './bridge.mjs';
import {createMemoryRecentOwnerGateway,ORIGIN,PREFIX,SCOPE} from '../activation/browser_gateway.mjs';
const directory=process.env.FIXTURE_SOCKET_DIR,now=1700000000000;
assert(directory?.startsWith('/tmp/waypoint-memory-recent-transport-fictional.'));
const policy={directory,providerUid:65534,bridgeGid:65534,authUid:process.geteuid(),authGid:process.getegid(),accountRef:'demo-account',bindingRef:'demo-store'};
let seq=0;
const bridge=createRecentBridge({approved:true,policy,controlKey:Buffer.alloc(32,65),readKey:Buffer.alloc(32,66),clock:()=>now,issue:()=>String(++seq).padStart(43,'a')});
assert(bridge.available);
const account='demo-account',session='demo-session';
const issuer={auth:{api:{getSession:async()=>({user:{id:account},session:{id:session,userId:account,expiresAt:new Date(now+600000)}})}},ownerOnly:async o=>o===account,resolveOwnerSubject:async()=>account};
const gate=createMemoryRecentOwnerGateway({enabled:true,policy:{schemaVersion:1,mode:'owner-recent-readonly-v1',scope:SCOPE,bindingRef:'demo-store',accountRef:account},
 issuer,control:bridge.control,read:bridge.read,clock:()=>now,issue:()=>String(++seq).padStart(43,'z')});
async function call(action,body={}){
 const rawPath=PREFIX+action,headers=new Headers({'content-type':'application/json',origin:ORIGIN,cookie:'fixture=fictional','x-waypoint-memory-action':action});
 const r=await gate.route(new Request(ORIGIN+rawPath,{method:'POST',headers,body:JSON.stringify(body)}),
 {rawPath,authorizationValues:[],cookieValues:['fixture=fictional'],originValues:[ORIGIN],contentTypes:['application/json'],intentValues:[action]});
 return {code:r.status,value:r.headers.get('content-type')?.includes('json')?await r.json():null};
}
async function approve(){
 const p=await call('proposal',{windowDays:30});assert.equal(p.code,200);
 const r=await call('approve',{proposalId:p.value.proposalId,consent:true});assert.equal(r.code,200);
}
assert.equal((await call('read')).code,403);
await approve();
let r=await call('read');assert.equal(r.code,200);assert.equal(r.value.rows.length,5);
assert.deepEqual(Object.keys(r.value.rows[0]).sort(),['createdAt','text']);
assert.equal(r.value.rows[0].text,'Fictional memory 1');
assert(!JSON.stringify(r.value).includes('foreign'));
assert.equal((await call('disconnect')).code,200);
assert.equal((await call('read')).code,403);
// New grant, simulated slow synthetic get. Revocation must pass independently
// via control socket while the read channel holds the real Gateway RLock.
await approve();
writeFileSync(join(directory,'fixture-slow'),'yes',{mode:0o600});
const pending=call('read');
for(let i=0;i<100&&!existsSync(join(directory,'fixture-started'));i++)await new Promise(r=>setTimeout(r,20));
assert(existsSync(join(directory,'fixture-started')));
assert.equal((await call('disconnect')).code,200);
assert.equal((await pending).code,503);
await gate.close();bridge.close();
console.log('PASS Node owner browser gateway -> dedicated authenticated control/read Unix channels -> fictional oldest/foreign filtered; five date+text rows, no point IDs to browser, revoke during read discards');
