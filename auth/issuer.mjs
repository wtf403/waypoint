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
export const NATIVE_REDIRECT = 'wtf.403.waypoint:/oauth/callback';
export const WIDGET_PATH = '/life-os/widget-stats';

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
  scope:WIDGET_SCOPE, grant_types:['authorization_code'], response_types:['code'],
  resources:[WIDGET_RESOURCE],require_pkce:true,skip_consent:false,
});

function configString(value,min=1,max=512) {
  return typeof value==='string' && value.length>=min && value.length<=max &&
    /^[!-~]+$/.test(value);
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
    scopes:[WIDGET_SCOPE,MCP_SCOPE],
    resources:[
      {identifier:WIDGET_RESOURCE,allowedScopes:[WIDGET_SCOPE],accessTokenTtl:300},
      {identifier:MCP_RESOURCE,allowedScopes:[MCP_SCOPE],accessTokenTtl:300},
    ],
    enforcePerClientResources:true,
    allowDynamicClientRegistration:false,allowUnauthenticatedClientRegistration:false,
    grantTypes:['authorization_code'], codeExpiresIn:120,accessTokenExpiresIn:300,
    advertisedMetadata:{token_endpoint_auth_methods_supported:['none'],scopes_supported:[WIDGET_SCOPE]},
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
  // Management endpoints are never returned by public handler. Enabling
  // local enrollment is a separate, temporary owner-approved offline step.
  const localEnrollment=config.localEnrollment===true;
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
      localEnrollment && action==='create' && headers.get('origin')===ORIGIN && await ownerOnly(user?.id),
    resourcePrivileges:async ({action,user,headers,resourceId})=>
      localEnrollment && action==='link' && resourceId===WIDGET_RESOURCE &&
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
      // No multiple resource indicators or arbitrary client, native-only here.
      if(url.searchParams.getAll('client_id').length!==1 ||
         url.searchParams.get('client_id')!==config.nativeClientId ||
         url.searchParams.getAll('resource').length!==1 ||
         url.searchParams.get('resource')!==WIDGET_RESOURCE ||
         url.searchParams.getAll('scope').length!==1 ||
         url.searchParams.get('scope')!==WIDGET_SCOPE ||
         url.searchParams.getAll('redirect_uri').length!==1 ||
         url.searchParams.get('redirect_uri')!==NATIVE_REDIRECT ||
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
        if(data.provider!=='github' || Object.keys(data).some(k=>!['provider','oauth_query'].includes(k)))return deny();
        if(!localEnrollment && (typeof data.oauth_query!=='string' || !data.oauth_query.length))return deny();
        if(data.oauth_query!==undefined && (typeof data.oauth_query!=='string' || data.oauth_query.length>8192))return deny();
        body={provider:'github',...(data.oauth_query===undefined?{}:{oauth_query:data.oauth_query})};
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
      const keys=rawPath.endsWith('/token')?
        ['grant_type','client_id','redirect_uri','code','code_verifier','resource']:
        ['client_id','token','token_type_hint'];
      if([...body.keys()].some(k=>!keys.includes(k)) ||
        keys.some(k=>body.getAll(k).length!==1 || !body.get(k)) ||
        body.get('client_id')!==config.nativeClientId)return deny();
      if(rawPath.endsWith('/token')){
        if(body.get('grant_type')!=='authorization_code' ||
          body.get('redirect_uri')!==NATIVE_REDIRECT ||
          body.get('resource')!==WIDGET_RESOURCE)return deny();
      }else if(body.get('token_type_hint')!=='access_token')return deny();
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
export async function verifyWidgetGrant({auth,authorizationValues,config,now=Date.now()}) {
  // Caller supplies raw Authorization header list (not coalesced), after
  // fixed ingress method/origin/raw-path checks, never request identity.
  if(config?.enabled!==true || config.localEnrollment===true ||
    !canonicalGithubId(config.ownerGithubId) || !configString(config.nativeClientId) ||
    !configString(config.introspectionClientId) || !configString(config.introspectionClientSecret,32) ||
    config.nativeClientId===config.introspectionClientId ||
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
       active.client_id!==config.nativeClientId || active.azp!==config.nativeClientId ||
       !(active.aud===WIDGET_RESOURCE || (Array.isArray(active.aud)&&
          active.aud.length===1 && active.aud[0]===WIDGET_RESOURCE)) ||
       active.scope!==WIDGET_SCOPE || active.token_type?.toLowerCase()!=='bearer' ||
       !configString(active.sid) || !configString(active.sub) ||
       !Number.isSafeInteger(active.exp) || !Number.isFinite(now) || active.exp*1000<=now)
      return null;
    const owner=await ownerSubject((await auth.$context).adapter,config.ownerGithubId);
    if(owner!==active.sub)return null;
    return Object.freeze({subject:owner,audience:WIDGET_RESOURCE,scopes:[WIDGET_SCOPE],expires_at:new Date(active.exp*1000).toISOString()});
  } catch {
    // Provider/DB failure, bad credential or revoked session: no grant.
    return null;
  }
}
