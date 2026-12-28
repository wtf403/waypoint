// Real framework requests, synthetic trusted server-side authorities. No socket,
// real login, real token, personal record, deployment or credential material.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {canonicalClientPolicy,createWaypointCanonical,ORIGIN,RESOURCE,ISSUER,DISCOVERY,SCOPE,REFERENCE} from "./src/canonical.ts";
import {parsePreview,tabs} from "./views/dashboard/contract.ts";
const build=JSON.parse(await readFile(new URL("./.mcp-use/build/manifest.json",import.meta.url)));
const client="fictional-waypoint-web",owner="5678",subject="fictional-owner";
const token="synthetic_waypoint_opaque_for_local_fixture_only",bearer="Bearer "+token;
const grantsSeen={introspect:0,current:0};
const epoch=()=>Math.floor(Date.now()/1000);
let claims,grant,browser=null,authorityOK=true;
function reset(){
 const now=epoch();
 claims={active:true,iss:ISSUER,aud:RESOURCE,client_id:client,azp:client,sub:subject,sid:"fictional-session",scope:SCOPE,
   token_type:"Bearer",iat:now-2,exp:now+100,[REFERENCE]:"fictional-grant-1"};
 grant={active:true,githubId:owner,subject,reference:"fictional-grant-1",clientId:client,resource:RESOURCE,scope:SCOPE,issuedAfter:now-15};
 authorityOK=true;
}
reset();
const fictitiousCallback="https://chatgpt.com/canonical_test_fixture";
const registration=canonicalClientPolicy(fictitiousCallback,fictitiousCallback);
assert.deepEqual(registration.grant_types,["authorization_code"]);assert.deepEqual(registration.resources,[RESOURCE]);
assert.equal(registration.scope,SCOPE);assert(registration.require_pkce);assert(!registration.skip_consent);
for(const r of ["https://other.invalid/test",fictitiousCallback+"?x",fictitiousCallback+"#x"])
  assert.throws(()=>canonicalClientPolicy(r,r));
assert.throws(()=>canonicalClientPolicy(fictitiousCallback,"https://chatgpt.com/other"));
const o={clientId:client,ownerGithubId:owner,issuerMetadata:{issuer:ISSUER,authorization_endpoint:ISSUER+"/oauth2/authorize",
 token_endpoint:ISSUER+"/oauth2/token",response_types_supported:["code"],grant_types_supported:["authorization_code"],
 code_challenge_methods_supported:["S256"],token_endpoint_auth_methods_supported:["none"],scopes_supported:[SCOPE]},
 introspect:async t=>{grantsSeen.introspect++;return t===token?claims:{active:false};},
 currentEnrollment:async id=>{grantsSeen.current++;if(!authorityOK)throw Error("fictional outage");return id===subject?grant:null;},
 browserIdentity:async()=>browser,beginBrowserLogin:async()=>new Response(null,{status:303,headers:{location:"https://github.com/login/oauth/authorize?state=fictional&code_challenge_method=S256&code_challenge="+'a'.repeat(43)+"&redirect_uri="+encodeURIComponent(ORIGIN+"/auth/callback")}}),build,timeoutMs:100};
assert.throws(()=>createWaypointCanonical(o),/disabled/);
assert.throws(()=>createWaypointCanonical({...o,enabled:true,issuerMetadata:{...o.issuerMetadata,scopes_supported:["waypoint.mcp.read","offline_access"]}}),/Verified/);
assert.throws(()=>createWaypointCanonical({...o,enabled:true,build:{...build,views:{dashboard:{kind:"external"}}}}),/inline/);
const fetch=createWaypointCanonical({...o,enabled:true});
async function get(path,headers={},target=path){return await fetch(new Request(ORIGIN+path,{headers}),{rawTarget:target,authorization:headers.authorization?[headers.authorization]:[]});}
async function rpc(method,params,values=[bearer],ua="synthetic-review"){
 const h={"content-type":"application/json","accept":"application/json, text/event-stream","mcp-protocol-version":"2025-06-18","user-agent":ua};
 if(values.length)h.authorization=values.join(", ");
 return await fetch(new Request(RESOURCE,{method:"POST",headers:h,body:JSON.stringify({id:1,jsonrpc:"2.0",method,params}),}),{rawTarget:"/mcp",authorization:values});
}
async function json(r){
 const t=await r.text();assert(!t.includes(token));
 return JSON.parse(r.headers.get("content-type")?.includes("event-stream")?t.split("\n").find(s=>s.startsWith("data: ")).slice(6):t);
}
const signedOut=await get("/");assert.equal(signedOut.status,303);assert.equal(new URL(signedOut.headers.get("location")).origin,"https://github.com");assert.equal(await signedOut.text(),"");browser={githubId:"different"};assert.equal((await get("/")).status,303);
browser={githubId:owner};const page=await get("/");assert.equal(page.status,200);
assert.equal(page.headers.get("cache-control"),"no-store");const html=await page.text();for(const [,label] of tabs)assert(html.includes(label));
assert.equal((await get("/",{authorization:bearer})).status,401); // no bearer dashboard bridging
const m=await(await get(DISCOVERY)).json();
assert.equal(m.resource,RESOURCE);assert.deepEqual(m.authorization_servers,[ISSUER]);assert.deepEqual(m.scopes_supported,[SCOPE]);
for(const p of ["/mcp/","/life-os/mcp","/mcp?extra=1","/mcp/_mcp-use/views","/api/auth"])assert.equal((await get(p)).status,404);
assert.equal((await get("/mcp",{},"/not-raw")).status,404);
const call={name:"life_os.open",arguments:{}};
for(const method of ["initialize","tools/list","tools/call","resources/read"])assert.equal((await rpc(method,{},[])).status,401);
assert.equal((await rpc("tools/call",call,[bearer,bearer])).status,401);assert.equal(grantsSeen.introspect,0);
const init=await json(await rpc("initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"synthetic-waypoint",version:"1"}}));
assert.equal(init.result.protocolVersion,"2025-06-18");
const list=(await json(await rpc("tools/list",{}))).result.tools;
assert.deepEqual(list.map(x=>x.name),["life_os.open"]);assert.deepEqual(list[0]._meta.ui.visibility,["app"]);assert(list[0].annotations.readOnlyHint);
assert.deepEqual(list[0]._meta["openai/ui"].entrypoints,[{type:"global"}]);
const uri=list[0]._meta.ui.resourceUri;
assert(parsePreview((await json(await rpc("tools/call",call))).result.structuredContent));
const items=(await json(await rpc("resources/list",{}))).result.resources;assert.equal(items.length,1);assert.equal(items[0].uri,uri);
const envelope=await json(await rpc("resources/read",{uri})); if(envelope.error)throw Error(envelope.error.message); const content=envelope.result.contents[0];
assert.equal(content.uri,uri);assert.equal(content.mimeType,"text/html;profile=mcp-app");
assert.match(content.text,/DOCTYPE html/i);assert(content.text.includes("Waypoint"));assert(Buffer.byteLength(content.text)<=512*1024);
assert.deepEqual(content._meta.ui.csp,{connectDomains:[],resourceDomains:[],frameDomains:[]});
assert.equal(content._meta["openai/ui"].preferredDisplayMode,"fullscreen");
for(const mutate of [
 ()=>claims.active=false,()=>claims.iss="https://other.invalid/auth",()=>claims.aud=ORIGIN+"/life-os/mcp",
 ()=>claims.client_id="legacy-native",()=>claims.azp="legacy-desktop",()=>claims.exp=epoch()-1,
 ()=>claims.scope="waypoint.mcp.read offline_access",()=>claims.scope=SCOPE+" waypoint.progress.write",
 ()=>delete claims[REFERENCE],()=>grant.reference="fictional-replaced",()=>grant.githubId="123",
 ()=>grant.subject="other",()=>grant.issuedAfter=epoch(),()=>grant.resource=ORIGIN+"/life-os/mcp",
 ()=>grant.scope="waypoint.mcp.read",()=>grant.clientId="other",()=>grant.active=false
]){reset();mutate();assert.equal((await rpc("tools/call",call)).status,401);}
reset();assert.equal((await rpc("tools/call",call)).status,200);grant.active=false;
assert.equal((await rpc("resources/read",{uri})).status,401);
const rejected=await json(await rpc("tools/call",call,[bearer],"ChatGPT-synthetic-fixture"));
assert.equal(rejected.result.isError,true);assert(rejected.result._meta["mcp/www_authenticate"].length);
reset();authorityOK=false;assert.equal((await rpc("tools/list",{})).status,500);
console.log("Verified guarded /, protected-resource discovery, mcp-use initialize/list/call/read, same-token revocation and UI bytes:",Buffer.byteLength(content.text),"canonical scope:",SCOPE);
