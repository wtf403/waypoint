// Synthetic in-process only. No listener, provider calls, actual identities,
// real credentials, user data, or persistent database.
import {randomBytes,createHash} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import assert from 'node:assert/strict';
import {betterAuth} from 'better-auth';
import {oauthProvider} from '@better-auth/oauth-provider';
import {getMigrations} from 'better-auth/db/migration';
import {ORIGIN,ISSUER,WIDGET_RESOURCE,WIDGET_SCOPE,NATIVE_REDIRECT,NATIVE_CLIENT,
 INTROSPECTION_CLIENT,providerOptions,verifyWidgetGrant,verifyMcpGrant,createWaypointIssuer,
 codexClient,matchesCodexRedirect,MCP_RESOURCE,MCP_SCOPE} from './issuer.mjs';

const db=new DatabaseSync(':memory:');
const ownerGithubId='90000000000000000001'; // Fictional, not a real GitHub ID.
try {
 const fixtureSecret=randomBytes(32).toString('base64url');
 assert.throws(()=>createWaypointIssuer(db,{}),/disabled/);
 // Only this fabricated fixture has password signup and preapproved consent.
 const auth=betterAuth({baseURL:ORIGIN,basePath:'/api/auth',
   secret:fixtureSecret,database:db,
   emailAndPassword:{enabled:true},trustedOrigins:[ORIGIN],
   logger:{disabled:true},
   plugins:[oauthProvider(providerOptions({clientPrivileges:()=>true,resourcePrivileges:()=>true}))]
 });
 await (await getMigrations(auth.options)).runMigrations();
 const signup=await auth.handler(new Request(ISSUER+'/sign-up/email',{
   method:'POST',headers:{'content-type':'application/json',origin:ORIGIN},
   body:JSON.stringify({name:'Fictional owner',email:'fixture@example.invalid',password:randomBytes(24).toString('base64url')})
 }));
 assert.equal(signup.status,200);
 const {user}=await signup.json();
 const cookie=signup.headers.getSetCookie().map(x=>x.split(';',1)[0]).join('; ');
 const headers=new Headers({cookie,origin:ORIGIN});
 const adapter=(await auth.$context).adapter;
 await adapter.create({model:'account',data:{accountId:ownerGithubId,providerId:'github',userId:user.id,createdAt:new Date(),updatedAt:new Date()}});
 const native=await auth.api.adminCreateOAuthClient({headers,body:{...NATIVE_CLIENT,skip_consent:true}});
 const resource=await auth.api.adminCreateOAuthClient({headers,body:{...INTROSPECTION_CLIENT}});
 const config={enabled:true,ownerGithubId,nativeClientId:native.client_id,
   introspectionClientId:resource.client_id,introspectionClientSecret:resource.client_secret};
 const registered='http://127.0.0.1/callback/fictional';
 assert.throws(()=>codexClient('http://localhost/callback/fictional'));
 assert.throws(()=>codexClient('http://127.0.0.1:1234/callback/fictional'));
 const codex=await auth.api.adminCreateOAuthClient({headers,body:{...codexClient(registered),skip_consent:true}});
 const issuerConfig={...config,secret:fixtureSecret,githubClientId:'fictional',githubClientSecret:'fictional',
  codexClientId:codex.client_id,codexRedirectURI:registered};
 const issuer=createWaypointIssuer(db,issuerConfig);
 const cVerifier=randomBytes(32).toString('base64url');
 const cQuery=new URLSearchParams({response_type:'code',client_id:codex.client_id,
  redirect_uri:'http://127.0.0.1:43210/callback/fictional',scope:MCP_SCOPE,state:'fictional-state',
  code_challenge:createHash('sha256').update(cVerifier).digest('base64url'),
  code_challenge_method:'S256',resource:MCP_RESOURCE});
 const authorizePath='/api/auth/oauth2/authorize';
 const authorize=async q=>issuer.issuerRequest(new Request(ORIGIN+authorizePath+'?'+q,{headers:{cookie}}),{rawPath:authorizePath});
 for(const bad of ['http://localhost:43210/callback/fictional','http://127.0.0.1:43210/callback/other',
   'http://127.0.0.1:43210/callback/fictional?x=1','http://127.0.0.2:43210/callback/fictional']) {
  const q=new URLSearchParams(cQuery);q.set('redirect_uri',bad);assert.equal((await authorize(q)).status,404);
 }
 for(const badPort of [10001,50001]) {
  const redirect=`http://127.0.0.1:${badPort}/callback/fictional`;
  assert.equal(matchesCodexRedirect(redirect,registered),true);
  const q=new URLSearchParams(cQuery);q.set('redirect_uri',redirect);
  const result=await authorize(q);assert.equal(result.status,302);
  assert.ok(new URL(result.headers.get('location')).searchParams.get('code'));
 }
 const wrongClient=new URLSearchParams(cQuery);wrongClient.set('client_id','unknown');assert.equal((await authorize(wrongClient)).status,404);
 const cResponse=await authorize(cQuery);assert.equal(cResponse.status,302);
 const cLocation=new URL(cResponse.headers.get('location'));assert.equal(cLocation.pathname,'/callback/fictional');
 const cCode=cLocation.searchParams.get('code');assert.ok(cCode);
 const cBody=new URLSearchParams({grant_type:'authorization_code',client_id:codex.client_id,
  redirect_uri:cQuery.get('redirect_uri'),code:cCode,code_verifier:cVerifier,resource:MCP_RESOURCE});
 const tokenPath='/api/auth/oauth2/token';
 const cToken=await issuer.issuerRequest(new Request(ORIGIN+tokenPath,{method:'POST',
  headers:{'content-type':'application/x-www-form-urlencoded'},body:cBody}),{rawPath:tokenPath});
 assert.equal(cToken.status,200);const cResult=await cToken.json();
 assert.ok(await verifyMcpGrant({auth:issuer.auth,authorizationValues:['Bearer '+cResult.access_token],config:issuerConfig}));
 assert.equal(await verifyMcpGrant({auth:issuer.auth,authorizationValues:['Bearer '+cResult.access_token],
  config:{...issuerConfig,codexClientId:'unknown'}}),null);
 console.log('PASS Codex loopback grant and client/host/path denial');
 const verifier=randomBytes(32).toString('base64url'),csrf=randomBytes(16).toString('base64url');
 const query=new URLSearchParams({response_type:'code',client_id:native.client_id,
   redirect_uri:NATIVE_REDIRECT,scope:WIDGET_SCOPE,state:csrf,
   code_challenge:createHash('sha256').update(verifier).digest('base64url'),
   code_challenge_method:'S256',resource:WIDGET_RESOURCE});
 const authorized=await auth.handler(new Request(ISSUER+'/oauth2/authorize?'+query,{headers:{cookie}}));
 const location=authorized.headers.get('location');assert.ok(location);
 const redirect=new URL(location);
 assert.equal(redirect.protocol+redirect.pathname,NATIVE_REDIRECT);
 assert.equal(redirect.searchParams.get('state'),csrf);
 assert.equal(redirect.searchParams.get('iss'),ISSUER);
 const code=redirect.searchParams.get('code');assert.ok(code);
 const requestBody=new URLSearchParams({grant_type:'authorization_code',
  client_id:native.client_id,redirect_uri:NATIVE_REDIRECT,code,code_verifier:verifier,resource:WIDGET_RESOURCE});
 const redeem=()=>auth.handler(new Request(ISSUER+'/oauth2/token',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded'},body:requestBody}));
 const first=await redeem();assert.equal(first.status,200);
 const tokens=await first.json();assert.equal(tokens.token_type.toLowerCase(),'bearer');
 assert.ok(!tokens.refresh_token && !tokens.id_token);
 const authz=['Bearer '+tokens.access_token];
 const read=(authorizationValues=authz,c=config)=>verifyWidgetGrant({auth,authorizationValues,config:c});
 const grant=await read();assert.ok(grant,'exact owner/audience/scope active token');
 assert.equal(grant.subject,user.id);assert.equal(grant.audience,WIDGET_RESOURCE);
 assert.deepEqual(grant.scopes,[WIDGET_SCOPE]);
 assert.equal(await read([]),null);assert.equal(await read([...authz,...authz]),null);
 assert.equal(await read(authz,{...config,ownerGithubId:'90000000000000000002'}),null);
 assert.equal(await read(authz,{...config,nativeClientId:'fictional-other-client'}),null);
 const revoked=await auth.handler(new Request(ISSUER+'/oauth2/revoke',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded'},body:new URLSearchParams({
  client_id:native.client_id,token:tokens.access_token,token_type_hint:'access_token'
 })}));
 assert.equal(revoked.status,200);assert.equal(await read(),null);
 assert.equal((await redeem()).status,400);
 console.log('PASS in-process fictional PKCE/opaque introspection, exact owner/client binding, duplicate denial, code replay denied, revoked token denied');
}finally{db.close()}

// Review the exact detached factory's real library discovery and deny-list.
// Separate empty synthetic DB: it is not a GitHub login or live enrollment.
const metadataDb=new DatabaseSync(':memory:');
try {
 const {issuerRequest,auth}=createWaypointIssuer(metadataDb,{
  enabled:true,ownerGithubId,secret:randomBytes(32).toString('base64url'),
  githubClientId:'fictional',githubClientSecret:'fictional',
  nativeClientId:'fixture-native',introspectionClientId:'fixture-resource',
  introspectionClientSecret:randomBytes(32).toString('base64url')
 });
 await (await getMigrations(auth.options)).runMigrations();
 const path='/.well-known/oauth-authorization-server/api/auth';
 const metadata=await issuerRequest(new Request(ORIGIN+path),{rawPath:path});
 assert.equal(metadata.status,200);
 const m=await metadata.json();
 assert.equal(m.issuer,ISSUER);
 assert.equal(m.authorization_endpoint,ISSUER+'/oauth2/authorize');
 assert.equal(m.token_endpoint,ISSUER+'/oauth2/token');
 assert.equal(m.revocation_endpoint,ISSUER+'/oauth2/revoke');
 assert.ok(m.code_challenge_methods_supported.includes('S256'));
 assert.deepEqual(m.token_endpoint_auth_methods_supported,['none']);
 assert.equal(m.authorization_response_iss_parameter_supported,true);
 for(const p of ['/api/auth/oauth2/register','/api/auth/oauth2/introspect',
   '/api/auth/admin/oauth2/create-client','/api/auth/callback/github','/life-os/widget-stats']){
   const response=await issuerRequest(new Request(ORIGIN+p),{rawPath:p});
   assert.equal(response.status,404,p);
 }
 const bad=new Request(ISSUER+'/sign-in/social',{method:'POST',
   headers:{origin:ORIGIN,'content-type':'application/json'},
   body:JSON.stringify({provider:'github',scopes:['repo']})});
 assert.equal((await issuerRequest(bad,{rawPath:'/api/auth/sign-in/social'})).status,404);
 console.log('PASS exact detached factory metadata, route-denial and excess-scope denial');
}finally{metadataDb.close()}
