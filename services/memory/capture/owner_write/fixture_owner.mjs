// Actual first-party gateway and real private Unix connection to synthetic provider.
import assert from 'node:assert/strict';
import {createOwnerCaptureGateway,ORIGIN,PAGE,PREFIX} from './owner_gateway.mjs';
import {fixtureCaptureBridge,SCOPE} from './write_bridge.mjs';
import {ownerSession} from '../../activation/browser_gateway.mjs';
assert.equal(process.geteuid(),33);assert.equal(process.getegid(),33);
const directory=process.argv[2];assert(directory.startsWith('/tmp/waypoint-owner-write-fixture.')&&directory.endsWith('/socket'));
const policy={schemaVersion:1,mode:'owner-explicit-text-v1',scope:SCOPE,accountRef:'fictional-owner',bindingRef:'fictional-store',localProcessingApproved:true};
const bridge=fixtureCaptureBridge({approved:true,policy:{directory,providerUid:1,bridgeGid:65534,authUid:33,authGid:33,
 accountRef:policy.accountRef,bindingRef:policy.bindingRef},writeKey:Buffer.alloc(32,7)},directory);
assert(bridge.available);
const issuer={resolveOwnerSubject:async()=>'fictional-owner',ownerOnly:async x=>x==='fictional-owner',
 auth:{api:{getSession:async({headers,query})=>{
  assert.deepEqual([...headers.keys()],['cookie']);assert.deepEqual(query,{disableCookieCache:true,disableRefresh:true});
  if(headers.get('cookie')!=='fixture=owner')return null;
  return {user:{id:'fictional-owner'},session:{id:'fixture-session',userId:'fictional-owner',expiresAt:new Date(Date.now()+300000)}};
 }}}};
const g=createOwnerCaptureGateway({enabled:true,policy,issuer,ownerSessionFactory:ownerSession,write:bridge.write});assert(g.available);
function call(path,action,body,cookie='fixture=owner',extra={}){
 const h=new Headers(cookie?{cookie}:{});if(action){h.set('Content-Type','application/json');h.set('Origin',ORIGIN);h.set('X-Waypoint-Memory-Capture-Action',action);h.set('Sec-Fetch-Site','same-origin');}
 for(const [k,v] of Object.entries(extra))h.set(k,v);
 return g.route(new Request(ORIGIN+path,{method:action?'POST':'GET',headers:h,...(action?{body:JSON.stringify(body)}:{})}),
  {rawPath:path,authorizationValues:h.has('authorization')?[h.get('authorization')]:[],cookieValues:cookie?[cookie]:[],
  contentTypes:action?['application/json']:[],originValues:action?[ORIGIN]:[],intentValues:action?[action]:[],bodyPresent:!!action});
}
try{
 assert.equal((await call(PAGE,null,null,null)).status,403);
 assert.equal((await call(PAGE)).status,200);
 assert.equal((await call(PREFIX+'proposal','proposal',{text:'Fictional reviewed note π'},'fixture=owner',{Authorization:'Bearer fictional'})).status,403);
 const draft=await (await call(PREFIX+'proposal','proposal',{text:'Fictional reviewed note π'})).json();
 assert.equal(draft.status,'approval_required');assert.equal(draft.text,'Fictional reviewed note π');
 assert.equal((await call(PREFIX+'save','save',{proposalId:draft.proposalId,confirm:false})).status,400);
 const save=await call(PREFIX+'save','save',{proposalId:draft.proposalId,confirm:true});
 assert.equal(save.status,200);assert.deepEqual(await save.json(),{status:'saved',count:1});
 assert.equal((await call(PREFIX+'save','save',{proposalId:draft.proposalId,confirm:true})).status,403);
 console.log('owner page → reviewed exact draft → explicit confirm → one authenticated IPC save → generic receipt, replay denied');
}finally{g.close();bridge.close();}
