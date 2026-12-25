// Detached owner-only OAuth candidate; no listener or live provisioning.
import { betterAuth } from 'better-auth';
import { APIError } from 'better-auth/api';
import { oauthProvider, oauthProviderAuthServerMetadata } from '@better-auth/oauth-provider';

export const ORIGIN = 'https://waypoint.403.wtf';
export const ISSUER = ORIGIN+'/api/auth';
export const GITHUB_CALLBACK = ORIGIN+'/auth/callback';
export const WIDGET_RESOURCE = ORIGIN;
export const WIDGET_SCOPE = 'widget.stats.read';
export const MCP_RESOURCE = ORIGIN+'/life-os/mcp';
export const MCP_SCOPE = 'waypoint.mcp.read';
export const PROGRESS_WRITE_SCOPE = 'waypoint.progress.write';
export const OFFLINE_SCOPE = 'offline_access';
export const NATIVE_REDIRECT = 'wtf.403.waypoint:/oauth/callback';
export const WIDGET_PATH = '/life-os/widget-stats';

// The actual ChatGPT redirect must be supplied from the connection configuration.
export function mcpClient(redirectURI) {
  const u = new URL(redirectURI);
  if (u.protocol !== 'https:' || u.hostname !== 'chatgpt.com' || u.port ||
      u.username || u.password || u.hash || u.search || !u.pathname.startsWith('/'))
    throw Error('Invalid ChatGPT redirect');
  return Object.freeze({client_name:'Waypoint ChatGPT', redirect_uris:[redirectURI],
    application_type:'web', token_endpoint_auth_method:'none', scope:MCP_SCOPE+' '+OFFLINE_SCOPE+' '+PROGRESS_WRITE_SCOPE,
    grant_types:['authorization_code','refresh_token'], response_types:['code'],
    resources:[MCP_RESOURCE], require_pkce:true, skip_consent:false});
}

// Codex binds a loopback listener on an ephemeral port. The callback path is
// configured from the actual Codex registration, never inferred from a probe.
export function codexClient(redirectURI) {
  let u; try { u=new URL(redirectURI); } catch { throw Error('Invalid Codex redirect'); }
  if(u.protocol!=='http:' || u.hostname!=='127.0.0.1' || u.port || u.username ||
     u.password || u.hash || u.search || !/^\/callback\/[A-Za-z0-9_-]{1,128}$/.test(u.pathname) ||
     redirectURI!=='http://127.0.0.1'+u.pathname) throw Error('Invalid Codex redirect');
  return Object.freeze({client_name:'Waypoint Codex',redirect_uris:[redirectURI],
    application_type:'native',token_endpoint_auth_method:'none',
    scope:MCP_SCOPE+' '+OFFLINE_SCOPE+' '+PROGRESS_WRITE_SCOPE,
    grant_types:['authorization_code','refresh_token'],response_types:['code'],
    resources:[MCP_RESOURCE],require_pkce:true,skip_consent:false});
}
export function matchesCodexRedirect(requested, registered) {
  try {
    codexClient(registered);
    const u=new URL(requested);
    return u.protocol==='http:' && u.hostname==='127.0.0.1' &&
      /^[1-9][0-9]{0,4}$/.test(u.port) && Number(u.port)<=65535 &&
      !u.username && !u.password && !u.search && !u.hash &&
      requested===`http://127.0.0.1:${u.port}${u.pathname}` &&
      'http://127.0.0.1'+u.pathname===registered;
  } catch {return false;}
}

export const NATIVE_CLIENT = Object.freeze({
  client_name:'Waypoint iOS', redirect_uris:[NATIVE_REDIRECT],
  application_type:'native', token_endpoint_auth_method:'none',
  scope:WIDGET_SCOPE, grant_types:['authorization_code'], response_types:['code'],
  resources:[WIDGET_RESOURCE], require_pkce:true, skip_consent:false,
});
// Confidential resource-server client for introspection only; never ship
// this client's secret to a mobile app or use it as an end-user grant.
export const INTROSPECTION_CLIENT = Object.freeze({
  client_name:'Waypoint widget resource verification',
  redirect_uris:[ORIGIN+'/auth/unused-introspection-client'],
  application_type:'web', token_endpoint_auth_method:'client_secret_post',
  scope:WIDGET_SCOPE+' '+MCP_SCOPE+' '+OFFLINE_SCOPE+' '+PROGRESS_WRITE_SCOPE, grant_types:['authorization_code'], response_types:['code'],
  resources:[WIDGET_RESOURCE,MCP_RESOURCE],require_pkce:true,skip_consent:false,
});

function configString(value,min=1,max=512) {
  return typeof value==='string' && value.length>=min && value.length<=max &&
    /^[!-~]+$/.test(value);
}
function validMcpScopes(value) {
  if(typeof value!=='string')return false;
  const scopes=value.split(' ');
  return scopes.includes(MCP_SCOPE) && new Set(scopes).size===scopes.length &&
    scopes.every(scope=>[MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE].includes(scope));
}
function canonicalGithubId(value) {
  return typeof value==='string' && /^[1-9][0-9]{0,19}$/.test(value);
}
function profileIsOwner(profile,ownerGithubId) {
  return profile && typeof profile.id==='number' &&
    Number.isSafeInteger(profile.id) && profile.id>0 &&
    String(profile.id)===ownerGithubId && profile.login==='wtf403';
}
async function ownerSubject(adapter, ownerGithubId) {
  const accounts=await adapter.findMany({
    model:'account',where:[{field:'providerId',value:'github'},
      {field:'accountId',value:ownerGithubId}],select:['userId','providerId','accountId'],limit:2
  });
  if(accounts.length!==1 || accounts[0].providerId!=='github' ||
      accounts[0].accountId!==ownerGithubId || !configString(accounts[0].userId))return null;
  return accounts[0].userId;
}

export function providerOptions(overrides={}) {
  return {
    loginPage:'/auth/sign-in',consentPage:'/auth/consent',
    scopes:[WIDGET_SCOPE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE],
    resources:[
      {identifier:WIDGET_RESOURCE,allowedScopes:[WIDGET_SCOPE],accessTokenTtl:300},
      {identifier:MCP_RESOURCE,allowedScopes:[MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE],accessTokenTtl:300},
    ],
    enforcePerClientResources:true,
    allowDynamicClientRegistration:false,allowUnauthenticatedClientRegistration:false,
    grantTypes:['authorization_code','refresh_token'], codeExpiresIn:120,accessTokenExpiresIn:300,
    refreshTokenExpiresIn:2592000,refreshTokenReuseInterval:0,
    advertisedMetadata:{token_endpoint_auth_methods_supported:['none'],scopes_supported:[WIDGET_SCOPE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE]},
    disableJwtPlugin:true,storeTokens:'hashed',
    clientPrivileges:()=>false,resourcePrivileges:()=>false,
    ...overrides
  };
}

async function boundedBody(request, limit=16384) {
  if(!request.body)return '';
  const reader=request.body.getReader();
  const chunks=[];let total=0;
  try {
    while(true){
      const {done,value}=await reader.read();if(done)break;
      total+=value.byteLength;if(total>limit){await reader.cancel();return null;}
      chunks.push(value);
    }
    return new TextDecoder('utf-8',{fatal:true}).decode(Buffer.concat(chunks));
  } catch {return null;}
  finally{reader.releaseLock();}
}

export function createWaypointIssuer(database, config) {
  if(config?.enabled!==true || !database || !canonicalGithubId(config.ownerGithubId) ||
     !configString(config.secret,32) || !configString(config.githubClientId) ||
     !configString(config.githubClientSecret))throw Error('Waypoint issuer disabled or not provisioned');
  const ownerId=config.ownerGithubId;
  if (config.mcpClientId !== undefined || config.mcpRedirectURI !== undefined) {
    if (!configString(config.mcpClientId) || config.mcpClientId===config.nativeClientId ||
        config.mcpClientId===config.introspectionClientId) throw Error('Invalid MCP client');
    mcpClient(config.mcpRedirectURI);
  }
  if (config.codexClientId !== undefined || config.codexRedirectURI !== undefined) {
    if (!configString(config.codexClientId) ||
        [config.nativeClientId,config.mcpClientId,config.introspectionClientId].includes(config.codexClientId))
      throw Error('Invalid Codex client');
    codexClient(config.codexRedirectURI);
  }
  // Management endpoints are never returned by public handler. Enabling
  // local enrollment is a separate, temporary owner-approved offline step.
  const localEnrollment=config.localEnrollment===true;
  const codexEnrollment=config.codexEnrollment===true;
  if(codexEnrollment) codexClient(config.enrollmentCodexRedirect);
  if(!localEnrollment && (!configString(config.nativeClientId) ||
     !configString(config.introspectionClientId) ||
     !configString(config.introspectionClientSecret,32) ||
     config.nativeClientId===config.introspectionClientId))
       throw Error('Waypoint OAuth clients not provisioned');
  let auth;
  async function ownerOnly(userId) {
    if(!configString(userId))return false;
    return await ownerSubject((await auth.$context).adapter,ownerId)===userId;
  }
  const opts=providerOptions({
    clientPrivileges:async ({action,user,headers})=>
      (localEnrollment || codexEnrollment) && action==='create' && headers.get('origin')===ORIGIN && await ownerOnly(user?.id),
    resourcePrivileges:async ({action,user,headers,resourceId})=>
      (localEnrollment || codexEnrollment) && action==='link' && [WIDGET_RESOURCE,MCP_RESOURCE].includes(resourceId) &&
      headers.get('origin')===ORIGIN && await ownerOnly(user?.id)
  });
  auth=betterAuth({
    baseURL:ORIGIN,basePath:'/api/auth',secret:config.secret,database,
    emailAndPassword:{enabled:false},
    account:{encryptOAuthTokens:true,accountLinking:{enabled:false,disableImplicitLinking:true}},
    trustedOrigins:[ORIGIN],disabledPaths:['/token'],
    socialProviders:{github:{
      clientId:config.githubClientId,clientSecret:config.githubClientSecret,
      redirectURI:GITHUB_CALLBACK,
      mapProfileToUser(profile){
        if(!profileIsOwner(profile,ownerId))throw new APIError('FORBIDDEN');
        return {};
      }
    }},
    databaseHooks:{
      account:{create:{before:async account=>account.providerId==='github' &&
        account.accountId===ownerId}},
      session:{create:{before:async (session, context)=>{
        if(!context)return false;
        // A current trusted account relation, not a username or an email.
        return await ownerSubject(context.context.adapter,ownerId)===session.userId;
      }}}
    },
    advanced:{useSecureCookies:true},
    logger:{disabled:true},
    plugins:[oauthProvider(opts)],
  });
  const metadata=oauthProviderAuthServerMetadata(auth);
  const publicRoutes=new Map([
    ['/api/auth/oauth2/authorize','GET'],
    ['/api/auth/oauth2/token','POST'],
    ['/api/auth/oauth2/consent','POST'],
    ['/api/auth/oauth2/revoke','POST'],
    ['/api/auth/sign-in/social','POST'],
    ['/api/auth/get-session','GET'],
    ['/api/auth/sign-out','POST'],
    ['/auth/callback','GET']
  ]);
  const discovery=new Set(['/api/auth/.well-known/oauth-authorization-server',
      '/.well-known/oauth-authorization-server/api/auth']);
  const deny=()=>new Response(null,{status:404,headers:{'cache-control':'no-store'}});
  // An ingress adapter MUST supply unchanged raw path and validated TLS origin;
  // WHATWG path normalization alone is insufficient. No management,
  // introspection, account linking, arbitrary registration or other auth
  // routes are forwarded through this boundary.
  async function issuerRequest(request,{rawPath}={}) {
    const url=new URL(request.url);
    if(url.origin!==ORIGIN || rawPath!==url.pathname)return deny();
    if(discovery.has(rawPath) && request.method==='GET' && !url.search)
      return metadata(request);
    if(publicRoutes.get(rawPath)!==request.method)return deny();
    if(localEnrollment && (rawPath==='/api/auth/oauth2/authorize' ||
        rawPath==='/api/auth/oauth2/token'))return deny();
    if(rawPath==='/api/auth/oauth2/authorize'){
      // Each pre-enrolled client has a separate redirect, resource and scope.
      const id=url.searchParams.get('client_id');
      const native=id===config.nativeClientId;
      const mcp=!!config.mcpClientId && id===config.mcpClientId;
      const codex=!!config.codexClientId && id===config.codexClientId;
      if(url.searchParams.getAll('client_id').length!==1 || (!native && !mcp && !codex) ||
         url.searchParams.getAll('resource').length!==1 ||
         url.searchParams.get('resource')!==(native?WIDGET_RESOURCE:MCP_RESOURCE) ||
         url.searchParams.getAll('scope').length!==1 ||
         (native?url.searchParams.get('scope')!==WIDGET_SCOPE:!validMcpScopes(url.searchParams.get('scope'))) ||
         url.searchParams.getAll('redirect_uri').length!==1 ||
         (codex?!matchesCodexRedirect(url.searchParams.get('redirect_uri'),config.codexRedirectURI):
           url.searchParams.get('redirect_uri')!==(native?NATIVE_REDIRECT:config.mcpRedirectURI)) ||
         url.searchParams.getAll('code_challenge_method').length!==1 ||
         url.searchParams.get('code_challenge_method')!=='S256')return deny();
    }
    if(rawPath==='/api/auth/sign-in/social' || rawPath==='/api/auth/oauth2/consent') {
      if(request.headers.get('origin')!==ORIGIN ||
        !/^application\/json(?:;\s*charset=utf-8)?$/i.test(request.headers.get('content-type')??''))return deny();
      const input=await boundedBody(request);let data;
      try{data=JSON.parse(input);}catch{return deny();}
      if(!data || typeof data!=='object' || Array.isArray(data))return deny();
      let body;
      if(rawPath.endsWith('/social')){
        const allowed=(localEnrollment || codexEnrollment)?['provider','oauth_query','callbackURL']:['provider','oauth_query'];
        if(data.provider!=='github' || Object.keys(data).some(k=>!allowed.includes(k)) ||
           (data.callbackURL!==undefined && data.callbackURL!==ORIGIN+'/auth/enroll'))return deny();
        if(!localEnrollment && !codexEnrollment && (typeof data.oauth_query!=='string' || !data.oauth_query.length))return deny();
        if(data.oauth_query!==undefined && (typeof data.oauth_query!=='string' || data.oauth_query.length>8192))return deny();
        body={provider:'github',...(data.oauth_query===undefined?{}:{oauth_query:data.oauth_query}),
          ...(data.callbackURL===undefined?{}:{callbackURL:data.callbackURL})};
      }else{
        if(typeof data.accept!=='boolean' || typeof data.oauth_query!=='string' ||
            data.oauth_query.length<1 || data.oauth_query.length>8192 ||
            Object.keys(data).some(k=>!['accept','oauth_query'].includes(k)))return deny();
        body={accept:data.accept,oauth_query:data.oauth_query};
      }
      const headers=new Headers(request.headers);headers.delete('content-length');
      return auth.handler(new Request(request.url,{method:'POST',headers,body:JSON.stringify(body)}));
    }
    if(rawPath==='/api/auth/oauth2/token' || rawPath==='/api/auth/oauth2/revoke'){
      if(request.headers.has('authorization') ||
        !/^application\/x-www-form-urlencoded(?:;\s*charset=utf-8)?$/i.test(request.headers.get('content-type')??''))return deny();
      const input=await boundedBody(request);if(input===null)return deny();
      const body=new URLSearchParams(input);
      const native=body.get('client_id')===config.nativeClientId;
      const mcp=!!config.mcpClientId && body.get('client_id')===config.mcpClientId;
      const codex=!!config.codexClientId && body.get('client_id')===config.codexClientId;
      if(!native && !mcp && !codex)return deny();
      const tokenRequest=rawPath.endsWith('/token');
      const refresh=tokenRequest && body.get('grant_type')==='refresh_token';
      const keys=tokenRequest?(refresh?['grant_type','client_id','refresh_token','resource']:
        ['grant_type','client_id','redirect_uri','code','code_verifier','resource']):
        ['client_id','token','token_type_hint'];
      const optional=refresh?['scope']:(!tokenRequest?['token_type_hint']:[]);
      const required=keys.filter(k=>!optional.includes(k));
      if([...body.keys()].some(k=>!keys.includes(k) && !optional.includes(k)) ||
         required.some(k=>body.getAll(k).length!==1 || !body.get(k)) ||
         optional.some(k=>body.getAll(k).length>1 || (body.has(k) && !body.get(k))))return deny();
      if(refresh && body.has('scope') && !validMcpScopes(body.get('scope')))return deny();
      if(tokenRequest){
        if(refresh) {
          if(!(mcp || codex) || body.get('resource')!==MCP_RESOURCE)return deny();
        } else if(body.get('grant_type')!=='authorization_code' ||
          (codex?!matchesCodexRedirect(body.get('redirect_uri'),config.codexRedirectURI):
            body.get('redirect_uri')!==(native?NATIVE_REDIRECT:config.mcpRedirectURI)) ||
          body.get('resource')!==(native?WIDGET_RESOURCE:MCP_RESOURCE))return deny();
      }else if(body.has('token_type_hint') && body.get('token_type_hint')!=='access_token' &&
        !((mcp || codex) && body.get('token_type_hint')==='refresh_token'))return deny();
      const headers=new Headers(request.headers);headers.delete('content-length');
      return auth.handler(new Request(request.url,{method:'POST',headers,body}));
    }
    if(rawPath==='/auth/callback') {
      url.pathname='/api/auth/callback/github';
      return auth.handler(new Request(url,{method:'GET',headers:request.headers}));
    }
    return auth.handler(request);
  }
  return {auth,issuerRequest,ownerOnly,localEnrollment};
}

// Server-only enrollment metadata; integration must obtain and verify owner
// session and explicitly call Better Auth adminCreateOAuthClient during one
// local enrollment window, record returned IDs, then disable enrollment.
// No enrollment endpoint, default client, auto-registration, or credentials
// are provisioned by this source.
export async function verifyWidgetGrant(args) {
  return verifyGrant({...args,kind:'widget'});
}
export async function verifyMcpGrant(args) {
  return verifyGrant({...args,kind:'mcp'});
}
async function verifyGrant({auth,authorizationValues,config,kind,now=Date.now()}) {
  const clientIds=kind==='widget'?[config?.nativeClientId]:[config?.mcpClientId,config?.codexClientId].filter(Boolean);
  const audience=kind==='widget'?WIDGET_RESOURCE:MCP_RESOURCE;
  const scope=kind==='widget'?WIDGET_SCOPE:MCP_SCOPE;
  // Caller supplies raw Authorization header list (not coalesced), after
  // fixed ingress method/origin/raw-path checks, never request identity.
  if(config?.enabled!==true || config.localEnrollment===true ||
    !canonicalGithubId(config.ownerGithubId) || !clientIds.length || clientIds.some(id=>!configString(id)) ||
    !configString(config.introspectionClientId) || !configString(config.introspectionClientSecret,32) ||
    clientIds.includes(config.introspectionClientId) ||
    !Array.isArray(authorizationValues) || authorizationValues.length!==1 ||
    typeof authorizationValues[0]!=='string' ||
    !/^Bearer [A-Za-z0-9._~+/-]{16,2048}={0,2}$/.test(authorizationValues[0]))return null;
  try {
    const token=authorizationValues[0].slice(7);
    const active=await auth.api.oauth2Introspect({body:{
      token,token_type_hint:'access_token',
      client_id:config.introspectionClientId, client_secret:config.introspectionClientSecret
    }});
    if(active?.active!==true || active.iss!==ISSUER ||
       !clientIds.includes(active.client_id) || active.azp!==active.client_id ||
       !(active.aud===audience || (Array.isArray(active.aud)&&
          active.aud.length===1 && active.aud[0]===audience)) ||
       (kind==='widget'?active.scope!==scope:!validMcpScopes(active.scope)) || active.token_type?.toLowerCase()!=='bearer' ||
       !configString(active.sid) || !configString(active.sub) ||
       !Number.isSafeInteger(active.exp) || !Number.isFinite(now) || active.exp*1000<=now)
      return null;
    const owner=await ownerSubject((await auth.$context).adapter,config.ownerGithubId);
    if(owner!==active.sub)return null;
    return Object.freeze({subject:owner,audience,scopes:kind==='widget'?[scope]:active.scope.split(' ').filter(s=>s!==OFFLINE_SCOPE),expires_at:new Date(active.exp*1000).toISOString()});
  } catch {
    // Provider/DB failure, bad credential or revoked session: no grant.
    return null;
  }
}
