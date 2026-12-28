// Fictional configuration and introspection, no account, no network.
import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {ISSUER,MCP_RESOURCE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE,WIDGET_SCOPE,WIDGET_RESOURCE,NATIVE_CLIENT,mcpClient,codexClient,providerOptions,verifyMcpGrant,verifyWidgetGrant} from './issuer.mjs';
import {configuredLearning,LEARNING_HEADER,LEARNING_READ_SCOPE,LEARNING_WRITE_SCOPE,learningGrantAllowed,createLearningEnvelope} from './learning-access.mjs';
import {createMcpGateway} from './mcp-gateway.mjs';
import {createPrivateForwarder} from './http-adapter.mjs';
const now=Date.now(), token='synthetic_'+'x'.repeat(43);
const config={enabled:true,ownerGithubId:'4242',mcpClientId:'fixture-chatgpt',codexClientId:'fixture-codex',nativeClientId:'fixture-native',introspectionClientId:'fixture-introspector',introspectionClientSecret:'x'.repeat(40)};
const opted={...config,learningAccess:{mode:'read-only-v1',clientId:config.mcpClientId}};
const policy=configuredLearning(opted);
const access={active:true,iss:ISSUER,client_id:config.mcpClientId,azp:config.mcpClientId,aud:MCP_RESOURCE,scope:MCP_SCOPE,token_type:'Bearer',sid:'fictional-session',sub:'fictional-owner',exp:Math.floor(now/1000)+120};
let introspections=0;
const auth=(claims=access,owner='fictional-owner')=>({
 api:{oauth2Introspect:async()=>{introspections++;return claims}},
 $context:Promise.resolve({adapter:{findMany:async()=>[{providerId:'github',accountId:'4242',userId:owner}]}}),
});
async function verify(claims,cfg=config,owner='fictional-owner'){
 return verifyMcpGrant({auth:auth(claims,owner),authorizationValues:['Bearer '+token],config:cfg,now});
}
assert.equal(configuredLearning(config),null);
assert.equal(configuredLearning({...config,learningAccess:{mode:'read-only-v1',clientId:config.codexClientId}}),null);
assert.equal(configuredLearning({...config,learningAccess:{mode:'read-only-v1',clientId:config.mcpClientId,write:true}}),null);
assert(!providerOptions().scopes.includes(LEARNING_READ_SCOPE));
assert(providerOptions({},policy).resources[1].allowedScopes.includes(LEARNING_READ_SCOPE));
assert(!providerOptions({},policy).scopes.includes(LEARNING_WRITE_SCOPE));
assert(!mcpClient('https://chatgpt.com/connector-callback').scope.includes(LEARNING_READ_SCOPE));
assert(!codexClient('http://127.0.0.1/callback/example').scope.includes(LEARNING_READ_SCOPE));
assert.equal(NATIVE_CLIENT.scope,WIDGET_SCOPE);
const legacy=await verify(access);
assert.deepEqual(legacy,{subject:'fictional-owner',audience:MCP_RESOURCE,scopes:[MCP_SCOPE],expires_at:new Date(access.exp*1000).toISOString()});
const read={...access,scope:MCP_SCOPE+' '+LEARNING_READ_SCOPE};
assert.equal(await verify(read),null); // old registered/feature default off
const granted=await verify(read,opted);
assert(learningGrantAllowed(granted,policy));assert.match(granted.learning.ownerRef,/^[0-9a-f]{64}$/);
assert(!JSON.stringify(granted.learning).includes('fictional-owner'));assert(!JSON.stringify(granted.learning).includes('fictional-session'));
for(const claims of [
 {...read,client_id:config.codexClientId,azp:config.codexClientId},
 {...read,client_id:config.nativeClientId,azp:config.nativeClientId},
 {...read,azp:config.codexClientId},{...read,sub:'wrong-owner'},{...read,aud:WIDGET_RESOURCE},
 {...read,sid:''},{...read,exp:Math.floor(now/1000)-1},
 {...read,scope:MCP_SCOPE+' '+LEARNING_READ_SCOPE+' '+LEARNING_WRITE_SCOPE},
 {...read,scope:LEARNING_READ_SCOPE},
])assert.equal(await verify(claims,opted),null);
assert.equal(await verify(read,opted,'different-owner'),null);
assert.equal(await verify({...read,scope:MCP_SCOPE+' '+LEARNING_READ_SCOPE+' '+PROGRESS_WRITE_SCOPE},opted),null);
const widget=await verifyWidgetGrant({auth:auth({...access,client_id:config.nativeClientId,azp:config.nativeClientId,aud:WIDGET_RESOURCE,scope:WIDGET_SCOPE}),authorizationValues:['Bearer '+token],config:opted,now});
assert.deepEqual(widget.scopes,[WIDGET_SCOPE]);assert(!widget.learning);
const url='https://waypoint.403.wtf/life-os/mcp';
const make=(name,args={},headers={})=>new Request(url,{method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
let forwarded=0;let current=granted;
const gw=createMcpGateway({verify:async()=>current,forward:async()=>{forwarded++;return new Response(null,{status:200})},learning:policy});
let r=await gw(new Request('https://waypoint.403.wtf/.well-known/oauth-protected-resource/life-os/mcp'),{rawPath:'/.well-known/oauth-protected-resource/life-os/mcp'});
assert((await r.json()).scopes_supported.includes(LEARNING_READ_SCOPE));
const defaultGw=createMcpGateway({verify:async()=>legacy,forward:async()=>new Response(null,{status:200})});
r=await defaultGw(new Request('https://waypoint.403.wtf/.well-known/oauth-protected-resource/life-os/mcp'),{rawPath:'/.well-known/oauth-protected-resource/life-os/mcp'});
assert(!(await r.json()).scopes_supported.includes(LEARNING_READ_SCOPE));
const input={rawPath:'/life-os/mcp',authorizationValues:['Bearer '+token]};
assert.equal((await gw(make('learning.list'),input)).status,200);
assert.equal(forwarded,1);
for(const req of [make('learning.prepare'),make('learning.commit'),make('learning.create_folder'),make('learning.list',{owner:'self-asserted'}),make('learning.list',{}, {cookie:'ambient=fictional'})])assert.equal((await gw(req,input)).status,403);
assert.equal(forwarded,1);
current=legacy;
assert.equal((await gw(make('learning.list'),input)).status,403);
assert.equal((await gw(make('waypoint.progress'),input)).status,200);
assert.equal((await gw(make('waypoint.habit_complete'),input)).status,403);
assert.equal((await gw(make('learning.list'),{...input,authorizationValues:[]})).status,401);
let capture;
const original=globalThis.fetch;
try{
 globalThis.fetch=async(target,init)=>{capture={target,init};return new Response('{}',{status:200,headers:{'content-type':'application/json'}})};
 const forward=createPrivateForwarder(token,'http://127.0.0.1:31121/life-os/mcp',policy);
 const malicious=make('learning.list',{}, {[LEARNING_HEADER]:'self-asserted','x-waypoint-progress-write':'1','Authorization':'Bearer public-fixture'});
 await forward(malicious,granted);
 assert.equal(capture.target.toString(),'http://127.0.0.1:31121/life-os/mcp');
 assert.equal(capture.init.headers.get('authorization'),'Bearer '+token);
 assert.equal(capture.init.headers.get('x-waypoint-progress-write'),null);
 assert.notEqual(capture.init.headers.get(LEARNING_HEADER),'self-asserted');
 const body=Buffer.from(capture.init.body),encoded=capture.init.headers.get(LEARNING_HEADER);
 assert.match(encoded,/^[A-Za-z0-9_-]+\.[0-9a-f]{64}$/);
 const ctx=JSON.parse(Buffer.from(encoded.split('.')[0],'base64url').toString('utf8'));
 assert.deepEqual(Object.keys(ctx).sort(),['schemaVersion','kind','ownerRef','sessionRef','scope','issuedAtMs','expiresAtMs','bodySha256'].sort());
 assert.equal(ctx.scope,LEARNING_READ_SCOPE);
 // Offline cross-language fixture only, with unmistakably synthetic token/body.
 writeFileSync('learning-envelope-fixture.json',JSON.stringify({token,body:body.toString('base64'),envelope:encoded,nowMs:ctx.issuedAtMs,ownerRef:ctx.ownerRef}));
 const discovery=()=>new Request(url,{method:'POST',headers:{'Content-Type':'application/json',[LEARNING_HEADER]:'spoof'},body:JSON.stringify({jsonrpc:'2.0',id:2,method:'tools/list'})});
 await forward(discovery(),granted);
 const catalog=Buffer.from(capture.init.body),catalogEnvelope=capture.init.headers.get(LEARNING_HEADER);
 assert.match(catalogEnvelope,/^[A-Za-z0-9_-]+\.[0-9a-f]{64}$/);
 const catalogCtx=JSON.parse(Buffer.from(catalogEnvelope.split('.')[0],'base64url').toString('utf8'));
 assert.equal(catalogCtx.scope,LEARNING_READ_SCOPE);assert.notEqual(catalogEnvelope,encoded);
 writeFileSync('learning-catalog-fixture.json',JSON.stringify({token,body:catalog.toString('base64'),envelope:catalogEnvelope,nowMs:catalogCtx.issuedAtMs,ownerRef:catalogCtx.ownerRef}));
 await forward(discovery(),legacy);assert.equal(capture.init.headers.get(LEARNING_HEADER),null);
 await forward(make('waypoint.progress',{}, {[LEARNING_HEADER]:'spoof'}),legacy);
 assert.equal(capture.init.headers.get(LEARNING_HEADER),null);
 assert.throws(()=>createLearningEnvelope(token,granted,policy,Buffer.from(JSON.stringify({method:'tools/call',params:{name:'learning.commit'}})),now));
}finally{globalThis.fetch=original;}
console.log('PASS default scopes unchanged, exact owner/client/audience/SID/expiry/introspection, distinct read grant, write/cookie/argument denial, native+legacy behavior preserved, signed fixed-loopback body and spoofed header stripped.');
