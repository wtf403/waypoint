// Only in-memory synthetic authorities, actual pinned Better Auth calls.
// Never follows the GitHub OAuth URL or a ChatGPT callback, and never starts a listener.
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {createHash} from "node:crypto";
import {execFileSync,execFile,spawn} from "node:child_process";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {startAuthoritySocket,createAuthoritySocketClient} from "./src/auth/authority-socket.ts";
import {DatabaseSync} from "node:sqlite";
import {readFile,mkdtemp,chmod,rm,writeFile} from "node:fs/promises";
import {createCanonicalIssuerBinding} from "./src/auth/issuer-binding.mjs";
import {createWaypointCanonical,canonicalClientPolicy,ORIGIN,ISSUER,RESOURCE,SCOPE,REFERENCE} from "./src/canonical.ts";
const require=createRequire(new URL("../../sync/auth/package.json",import.meta.url));
const {betterAuth}=require("better-auth");
const {oauthProvider}=require("@better-auth/oauth-provider");
const {getMigrations}=require("better-auth/db/migration");
const db=new DatabaseSync(":memory:");
const callback="https://chatgpt.com/fictional-e2e-fixture";
const ownerId="12345", ref="fictional_generation_"+ "x".repeat(40);
const legacyIds=["fixture-legacy-native","fixture-legacy-web","fixture-legacy-desktop","fixture-legacy-introspector"];
const opts={loginPage:"/auth/sign-in",consentPage:"/auth/consent",scopes:["waypoint.mcp.read","offline_access","waypoint.progress.write"],
  resources:[{identifier:ORIGIN+"/life-os/mcp",allowedScopes:["waypoint.mcp.read","offline_access","waypoint.progress.write"],accessTokenTtl:300}],
  advertisedMetadata:{scopes_supported:["waypoint.mcp.read","offline_access","waypoint.progress.write"]},
  enforcePerClientResources:true,allowDynamicClientRegistration:false,allowUnauthenticatedClientRegistration:false,
  grantTypes:["authorization_code","refresh_token"],accessTokenExpiresIn:300,disableJwtPlugin:true,storeTokens:"hashed",
  clientPrivileges:()=>false,resourcePrivileges:()=>false};
function construct(options){
  return betterAuth({baseURL:ORIGIN,basePath:"/api/auth",database:db,secret:"fictional-auth-fixture-"+"a".repeat(32),
    emailAndPassword:{enabled:true},socialProviders:{github:{clientId:"fictional-github-client",clientSecret:"fictional-github-secret",redirectURI:ORIGIN+"/auth/callback"}},
    trustedOrigins:[ORIGIN],advanced:{useSecureCookies:true},logger:{disabled:true},plugins:[oauthProvider(options)]});
}
// Separate synthetic pre-enrollment step. No production enrollment helper.
const prep=construct({...opts,scopes:[...opts.scopes,SCOPE],resources:[...opts.resources,{identifier:RESOURCE,allowedScopes:[SCOPE]}],
  clientPrivileges:()=>true,resourcePrivileges:()=>true});
await(await getMigrations(prep.options)).runMigrations();
const signup=await prep.api.signUpEmail({body:{email:"fixture@example.invalid",password:"fictional-fixture-password-"+"a".repeat(24),name:"Fixture owner"},asResponse:true});
assert.equal(signup.status,200);
const {user}=await signup.json(), subject=user.id;
const cookie=signup.headers.getSetCookie().map(s=>s.split(";")[0]).join("; ");
const ownerHeaders=new Headers({origin:ORIGIN,cookie});
const admin=async body=>await prep.api.adminCreateOAuthClient({headers:ownerHeaders,body});
const registered=await admin({client_name:"Canonical read-only fixture",...canonicalClientPolicy(callback,callback)});
const introspector=await admin({client_name:"Canonical resource-only introspection fixture",redirect_uris:[ORIGIN+"/auth/unused-canonical-fixture"],
 scope:SCOPE,resources:[RESOURCE],application_type:"web",grant_types:["authorization_code"],response_types:["code"],
 token_endpoint_auth_method:"client_secret_post",require_pkce:true,skip_consent:false});
assert.equal(registered.scope,SCOPE);assert.deepEqual(registered.grant_types,["authorization_code"]);
const providerContext=await prep.$context;
await providerContext.adapter.create({model:"account",data:{providerId:"github",accountId:ownerId,userId:subject,createdAt:new Date(),updatedAt:new Date()}});
let issuer;
let grant={active:true,githubId:ownerId,subject,reference:ref,clientId:registered.client_id,resource:RESOURCE,scope:SCOPE,issuedAfter:Math.floor(Date.now()/1000)-20};
const input={clientId:registered.client_id,approvedCallback:callback,ownerGithubId:ownerId,legacyClientIds:legacyIds,
  readGeneration:async s=>s===subject?grant:null,issuerInstance:()=>issuer};
assert.throws(()=>createCanonicalIssuerBinding(input));
const b=createCanonicalIssuerBinding({...input,enabled:true});
const options=b.providerOptions(opts);assert.deepEqual(opts.scopes,["waypoint.mcp.read","offline_access","waypoint.progress.write"]);assert.equal(opts.resources.length,1);
const auth=construct(options);
const resolveOwnerSubject=async()=>{
  const rows=await(await auth.$context).adapter.findMany({model:"account",where:[{field:"providerId",value:"github"},{field:"accountId",value:ownerId}],limit:2});
  return rows.length===1?rows[0].userId:null;
};
issuer={auth,resolveOwnerSubject,ownerOnly:async s=>await resolveOwnerSubject()===s};
const authorities=b.bindAuthorities({introspectionClientId:introspector.client_id,introspectionClientSecret:introspector.client_secret});
assert.equal(await authorities.currentEnrollment(subject),null,"no grant before actual consent");
assert.equal((await authorities.browserIdentity(new Request(ORIGIN+"/",{headers:{cookie}}))).githubId,ownerId);
assert.equal(await authorities.browserIdentity(new Request(ORIGIN+"/")),null);
const login=await authorities.beginBrowserLogin(new Request(ORIGIN+"/"),new AbortController().signal);
assert.equal(login.status,303);
const loginURL=new URL(login.headers.get("location"));
assert.equal(loginURL.origin,"https://github.com");assert.equal(loginURL.searchParams.get("code_challenge_method"),"S256");
assert.equal(loginURL.searchParams.get("redirect_uri"),ORIGIN+"/auth/callback");
assert(login.headers.getSetCookie().length>0);
const verifier="q".repeat(43),challenge=createHash("sha256").update(verifier).digest("base64url");
const q=new URLSearchParams({client_id:registered.client_id,redirect_uri:callback,scope:SCOPE,resource:RESOURCE,response_type:"code",state:"fictional-state",code_challenge:challenge,code_challenge_method:"S256"});
assert(b.authorize(q));for(const k of ["scope","client_id","redirect_uri","resource","code_challenge_method"]){const bad=new URLSearchParams(q);bad.append(k,bad.get(k));assert(!b.authorize(bad));}
const broad=new URLSearchParams(q);broad.set("scope",SCOPE+" offline_access");assert(!b.authorize(broad));
const direct=await b.dispatchAuthorize(new Request(ISSUER+"/oauth2/authorize?"+q),{rawTarget:"/api/auth/oauth2/authorize?"+q});
assert.equal(direct.status,303);
const directTarget=new URL(direct.headers.get("location"));
assert.equal(directTarget.origin,"https://github.com");assert.equal(directTarget.searchParams.get("code_challenge_method"),"S256");
assert.notEqual(directTarget.searchParams.get("state"),loginURL.searchParams.get("state"));
assert.equal(await authorities.currentEnrollment(subject),null); // login is not consent
const authorize=await b.dispatchAuthorize(new Request(ISSUER+"/oauth2/authorize?"+q,{headers:{cookie,accept:"application/json"}}),{rawTarget:"/api/auth/oauth2/authorize?"+q});
assert.equal(authorize.status,303);const cURL=new URL(authorize.headers.get("location"),ORIGIN);
assert.equal(cURL.pathname,"/auth/consent");assert.equal(cURL.searchParams.get("scope"),SCOPE);
const consent=await auth.handler(new Request(ISSUER+"/oauth2/consent",{method:"POST",headers:{cookie,origin:ORIGIN,"content-type":"application/json"},body:JSON.stringify({accept:true,oauth_query:cURL.search.slice(1)})}));
assert.equal(consent.status,200);const granted=new URL((await consent.json()).url);
assert.equal(granted.origin,"https://chatgpt.com");assert.equal(granted.pathname,"/fictional-e2e-fixture");
const form=new URLSearchParams({grant_type:"authorization_code",client_id:registered.client_id,redirect_uri:callback,code:granted.searchParams.get("code"),code_verifier:verifier,resource:RESOURCE});
assert(b.token(form));const badForm=new URLSearchParams(form);badForm.set("grant_type","refresh_token");assert(!b.token(badForm));
const exchange=await auth.handler(new Request(ISSUER+"/oauth2/token",{method:"POST",headers:{"content-type":"application/x-www-form-urlencoded"},body:form}));
assert.equal(exchange.status,200);const exchanged=await exchange.json();assert.equal(exchanged.scope,SCOPE);assert(!exchanged.refresh_token);
const token=exchanged.access_token;assert.equal(typeof token,"string");
const revoke=new URLSearchParams({client_id:registered.client_id,token,token_type_hint:"access_token"});
assert(b.revoke(revoke));const wrongRevoke=new URLSearchParams(revoke);wrongRevoke.set("token_type_hint","refresh_token");assert(!b.revoke(wrongRevoke));
const claims=await authorities.introspect(token);assert.equal(claims.active,true);assert.equal(claims[REFERENCE],ref);
assert.equal(claims.scope,SCOPE);assert.deepEqual(await authorities.currentEnrollment(subject),grant);
const build=JSON.parse(await readFile(new URL("./.mcp-use/build/manifest.json",import.meta.url)));
const directory=await mkdtemp(join(tmpdir(),"waypoint-auth-fixture-"));await chmod(directory,0o700);
const oldMask=process.umask(0o007);const socketConfig={directory,socket:join(directory,"authority.sock")};
const socket=await startAuthoritySocket({...socketConfig,enabled:true,authority:authorities});process.umask(oldMask);
const socketAuthority=createAuthoritySocketClient(socketConfig);assert(await socketAuthority.ready());
const image=process.env.WAYPOINT_FIXTURE_IMAGE;
let testContainer=null, configDirectory;
process.once("exit",()=>{if(testContainer)try{execFileSync("docker",["rm","-f",testContainer],{stdio:"ignore"})}catch{}});
function docker(args){return execFileSync("docker",args,{encoding:"utf8",timeout:30000,stdio:["ignore","pipe","pipe"]}).trim();}
function dockerAsync(args){return new Promise((ok,bad)=>execFile("docker",args,{timeout:10000},(error,out)=>error?bad(Error("ephemeral container command failed")):ok(out)));}
const execContainer=(name,token,expected)=>{
  // Node fetch deliberately rewrites Host to the loopback URL, so use the
  // trusted reverse proxy equivalent's raw HTTP Host header in this fixture.
  const script=`import {request} from "node:http";const data=await new Promise((r,j)=>{let s="";process.stdin.on("data",c=>s+=c);process.stdin.on("end",()=>r(s));process.stdin.on("error",j)});
const body=JSON.stringify({jsonrpc:"2.0",id:1,method:"tools/call",params:{name:"life_os.open",arguments:{}}});
const r=await new Promise((ok,bad)=>{const q=request({hostname:"127.0.0.1",port:8080,path:"/mcp",method:"POST",headers:{Host:"waypoint.403.wtf",authorization:"Bearer "+data,"content-type":"application/json","content-length":Buffer.byteLength(body),accept:"application/json, text/event-stream","mcp-protocol-version":"2025-06-18"}},ok);q.on("error",bad);q.end(body);});let t="";for await(const b of r)t+=b;
if(r.statusCode!==Number(process.argv[1])||(r.statusCode===200&&!t.includes('"status":"disconnected"'))||t.includes(data)){console.error("fixture HTTP status:",r.statusCode);process.exit(1)}`;
  return new Promise((resolve,reject)=>{const p=spawn("docker",["exec","-i",name,"node","--input-type=module","-e",script,String(expected)],{stdio:["pipe","ignore","pipe"]});let detail="";p.stderr.on("data",c=>{detail+=String(c).slice(0,120)});p.on("error",reject);p.on("exit",c=>c===0?resolve():reject(Error("Isolated runtime container rejected the expected fixture result "+(detail.match(/fixture HTTP status: [0-9]{3}/)?.[0]??"without HTTP result"))));p.stdin.end(token);});
};
if(image){
 assert.match(image,/^waypoint-canonical-local:[0-9a-f]{40}$/);
 // No socket to the Docker daemon is given to the container. No port,
 // network, issuer DB, credentials, provider records, or other host mounts.
 assert.throws(()=>docker(["run","--rm","--network","none",image]),"unconfigured runtime must fail");
 configDirectory=await mkdtemp(join(tmpdir(),"waypoint-config-fixture-"));
 await writeFile(join(configDirectory,"canonical.json"),JSON.stringify({clientId:registered.client_id,ownerGithubId:ownerId,
   issuerMetadata:{issuer:ISSUER,authorization_endpoint:ISSUER+"/oauth2/authorize",token_endpoint:ISSUER+"/oauth2/token",
   response_types_supported:["code"],grant_types_supported:opts.grantTypes,scopes_supported:options.scopes,
   code_challenge_methods_supported:["S256"],token_endpoint_auth_methods_supported:["none"]}}),{mode:0o440});
 testContainer=docker(["run","-d","--rm","--network","none","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges",
   "--tmpfs","/tmp:size=16m","--user",process.getuid()+":"+process.getgid(),
   "-e","WAYPOINT_CANONICAL_ENABLED=1","-e","HOME=/tmp",
   "--mount","type=bind,src="+directory+",dst=/run/waypoint-authority,readonly",
   "--mount","type=bind,src="+configDirectory+",dst=/run/waypoint-config,readonly",image]);
 try{
  for(let i=0;i<30;i++){try{await dockerAsync(["exec",testContainer,"node","-e","fetch('http://127.0.0.1:8080/healthz').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))"]);break;}catch{if(i===29)throw Error("Container readiness failed");await new Promise(r=>setTimeout(r,300));}}
  await execContainer(testContainer,token,200);
 }catch(e){try{docker(["rm","-f",testContainer])}catch{}testContainer=null;throw e;}
}
const handle=createWaypointCanonical({enabled:true,mcpOnly:true,build,clientId:registered.client_id,ownerGithubId:ownerId,...socketAuthority,
  issuerMetadata:{issuer:ISSUER,authorization_endpoint:ISSUER+"/oauth2/authorize",token_endpoint:ISSUER+"/oauth2/token",
    response_types_supported:["code"],grant_types_supported:opts.grantTypes,scopes_supported:options.scopes,
    code_challenge_methods_supported:["S256"],token_endpoint_auth_methods_supported:["none"]}});
assert.equal((await handle(new Request(ORIGIN+"/"),{rawTarget:"/",authorization:[]})).status,404);
async function call(){
  const authorization="Bearer "+token;
  const r=await handle(new Request(RESOURCE,{method:"POST",headers:{authorization,"content-type":"application/json",accept:"application/json, text/event-stream","mcp-protocol-version":"2025-06-18"},
  body:JSON.stringify({jsonrpc:"2.0",id:1,method:"tools/call",params:{name:"life_os.open",arguments:{}}})}),{rawTarget:"/mcp",authorization:[authorization]});
  const text=await r.text();assert(!text.includes(token));return {status:r.status,text};
}
const admitted=await call();assert.equal(admitted.status,200);assert(admitted.text.includes('"status":"disconnected"'));
grant={...grant,reference:"fictional_rotated_"+'b'.repeat(40)};
assert.equal((await call()).status,401);if(testContainer)await execContainer(testContainer,token,401);assert.equal((await authorities.introspect(token))[REFERENCE],ref,"provider-stored old reference never rewritten");
grant={...grant,reference:ref};
await(await auth.$context).adapter.deleteMany({model:"oauthConsent",where:[{field:"clientId",value:registered.client_id},{field:"userId",value:subject},{field:"referenceId",value:ref}]});
assert.equal((await call()).status,401);
assert.equal(await authorities.currentEnrollment(subject),null);
const revoked=await auth.handler(new Request(ISSUER+"/oauth2/revoke",{method:"POST",headers:{"content-type":"application/x-www-form-urlencoded"},body:revoke}));
assert.equal(revoked.status,200);
assert.equal((await authorities.introspect(token)).active,false);
if(testContainer){docker(["rm","-f",testContainer]);testContainer=null;await rm(configDirectory,{recursive:true});console.log("Verified exact built runtime image with isolated read-only filesystem, no network, no fake provider, actual current authorization and revocation.");}
await new Promise(resolve=>socket.close(resolve));
assert.equal(await socketAuthority.ready(),false);await rm(directory,{recursive:true});
db.close();
console.log("Verified real pinned Better Auth PKCE GitHub redirect, explicit provider consent, code-only opaque token issuance/introspection, current consent and generation, and actual Unix-socket-backed exact-scope mcp-use call/revocation; all fictional, in-memory, offline.");
