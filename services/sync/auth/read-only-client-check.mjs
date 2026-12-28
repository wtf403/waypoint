// Source-only fictional provider policy and issuer dispatch regression, no actual user/auth.
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {createWaypointIssuer,mcpClient,codexClient,NATIVE_CLIENT,ISSUER,ORIGIN,WIDGET_RESOURCE,WIDGET_SCOPE,MCP_RESOURCE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE,verifyMcpGrant,verifyWidgetGrant,providerOptions} from './issuer.mjs';
import {createMcpGateway} from './mcp-gateway.mjs';
const cfg={enabled:true,ownerGithubId:'4242',secret:'fixture-secret-not-real-'+ 'a'.repeat(35),githubClientId:'fixture-github',githubClientSecret:'fixture-secret',
 mcpClientId:'fixture-chatgpt',mcpRedirectURI:'https://chatgpt.com/fixture-callback',codexClientId:'fixture-codex',codexRedirectURI:'http://127.0.0.1/callback/fixture',nativeClientId:'fixture-native',introspectionClientId:'fixture-introspector',introspectionClientSecret:'f'.repeat(32)};
const read=[MCP_SCOPE,OFFLINE_SCOPE].join(' '),write=[MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE].join(' ');
assert.equal(mcpClient(cfg.mcpRedirectURI).scope,read);
assert.equal(codexClient(cfg.codexRedirectURI).scope,write);
assert.equal(NATIVE_CLIENT.scope,WIDGET_SCOPE);
assert(providerOptions().resources.find(r=>r.identifier===MCP_RESOURCE).allowedScopes.includes(PROGRESS_WRITE_SCOPE)); // separate explicit Codex support remains, not default
const db=new DatabaseSync(':memory:');
const issuer=createWaypointIssuer(db,cfg);
let delegates=0;
issuer.auth.handler=async request=>{delegates++;return new Response('fixture admitted',{status:200});};
const scopeURL=(client,redirect,scope,resource=MCP_RESOURCE)=>new URLSearchParams({client_id:client,redirect_uri:redirect,scope,resource,code_challenge_method:'S256'});
async function authorize(client,redirect,scope,resource){
 const path='/api/auth/oauth2/authorize';return (await issuer.issuerRequest(new Request(ORIGIN+path+'?'+scopeURL(client,redirect,scope,resource)),{rawPath:path})).status;
}
async function refresh(client,scope){
 const path='/api/auth/oauth2/token',form=new URLSearchParams({grant_type:'refresh_token',client_id:client,refresh_token:'fictional-refresh',resource:MCP_RESOURCE});
 if(scope!==undefined)form.set('scope',scope);
 return (await issuer.issuerRequest(new Request(ORIGIN+path,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:form}),{rawPath:path})).status;
}
try {
 assert.equal(await authorize(cfg.mcpClientId,cfg.mcpRedirectURI,read),200);
 assert.equal(await authorize(cfg.mcpClientId,cfg.mcpRedirectURI,write),404);
 assert.equal(await authorize(cfg.mcpClientId,cfg.mcpRedirectURI,read+' learning.read'),404);
 assert.equal(await authorize(cfg.mcpClientId,cfg.mcpRedirectURI,PROGRESS_WRITE_SCOPE),404);
 assert.equal(await authorize(cfg.codexClientId,'http://127.0.0.1:40555/callback/fixture',write),200);
 assert.equal(await authorize(cfg.nativeClientId,NATIVE_CLIENT.redirect_uris[0],WIDGET_SCOPE,WIDGET_RESOURCE),200);
 assert.equal(await authorize(cfg.mcpClientId,'https://example.invalid/callback',read),404);
 assert.equal(await refresh(cfg.mcpClientId,read),200);
 assert.equal(await refresh(cfg.mcpClientId,write),404);
 assert.equal(await refresh(cfg.codexClientId,write),200);
 assert.equal(await refresh(cfg.mcpClientId,undefined),200); // standard refresh omission; resource still rejects stale overbroad token
 assert.equal(delegates,6);
 const now=Date.now(),base={active:true,iss:ISSUER,aud:MCP_RESOURCE,scope:read,token_type:'bearer',sid:'fictional-session',sub:'fictional-owner',exp:Math.floor(now/1000)+120};
 const deps=(client,scopes=read,audience=MCP_RESOURCE)=>({config:cfg,now,authorizationValues:['Bearer '+ 'x'.repeat(43)],auth:{api:{oauth2Introspect:async()=>({...base,client_id:client,azp:client,scope:scopes,aud:audience})},$context:Promise.resolve({adapter:{findMany:async()=>[{providerId:'github',accountId:'4242',userId:base.sub}]}})}});
 const chat=await verifyMcpGrant(deps(cfg.mcpClientId));assert.deepEqual(chat.scopes,[MCP_SCOPE]);
 assert.equal(await verifyMcpGrant(deps(cfg.mcpClientId,write)),null);
 assert.equal(await verifyMcpGrant(deps(cfg.mcpClientId,read+' learning.read')),null);
 const opted={...cfg,learningAccess:{mode:'read-only-v1',clientId:cfg.mcpClientId}};
 const learning=await verifyMcpGrant({...deps(cfg.mcpClientId,read+' learning.read'),config:opted});
 assert.deepEqual(learning.scopes,[MCP_SCOPE,'learning.read']);
 assert.equal(await verifyMcpGrant({...deps(cfg.mcpClientId,write+' learning.read'),config:opted}),null);
 assert.equal(await verifyMcpGrant({...deps(cfg.codexClientId,read+' learning.read'),config:opted}),null);
 const codex=await verifyMcpGrant(deps(cfg.codexClientId,write));assert.deepEqual(codex.scopes,[MCP_SCOPE,PROGRESS_WRITE_SCOPE]);
 assert.deepEqual((await verifyWidgetGrant(deps(cfg.nativeClientId,WIDGET_SCOPE,WIDGET_RESOURCE))).scopes,[WIDGET_SCOPE]);
 assert.equal(await verifyMcpGrant(deps(cfg.nativeClientId,WIDGET_SCOPE,WIDGET_RESOURCE)),null);
 let grant=chat,forward=0;
 const gate=createMcpGateway({verify:async()=>grant,forward:async()=>{forward++;return new Response(null,{status:200})}});
 const request=name=>new Request(MCP_RESOURCE,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',id:7,method:'tools/call',params:{name,arguments:{}}})});
 const ctx={rawPath:'/life-os/mcp',authorizationValues:['Bearer fictional-token']};
 assert.equal((await gate(request('life_os.open'),ctx)).status,200);
 assert.equal((await gate(request('waypoint.habit_complete'),ctx)).status,403);
 grant=codex;assert.equal((await gate(request('waypoint.habit_complete'),ctx)).status,200);
 assert.equal(forward,2);
 const optedDb=new DatabaseSync(':memory:');
 try {
  const configuredIssuer=createWaypointIssuer(optedDb,opted);
  configuredIssuer.auth.handler=async()=>new Response('fixture admitted',{status:200});
  const path='/api/auth/oauth2/authorize';
  const permit=async(client,redirect,scope)=> (await configuredIssuer.issuerRequest(new Request(ORIGIN+path+'?'+scopeURL(client,redirect,scope)),{rawPath:path})).status;
  assert.equal(await permit(cfg.mcpClientId,cfg.mcpRedirectURI,read+' learning.read'),200);
  assert.equal(await permit(cfg.mcpClientId,cfg.mcpRedirectURI,write+' learning.read'),404);
  assert.equal(await permit(cfg.codexClientId,'http://127.0.0.1:40555/callback/fixture',write+' learning.read'),404);
 }finally{optedDb.close()}
 console.log('PASS read-only ChatGPT registration, issuer authorize/explicit refresh denial, historical broader token denied, separate explicit Codex/native rights preserved, learning configured+read-only exact client, gateway legacy write still explicit.');
} finally {db.close()}
