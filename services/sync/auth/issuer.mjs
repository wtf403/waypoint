// Detached owner-only OAuth candidate; no listener or live provisioning.
import {createHash} from 'node:crypto';
import { betterAuth } from 'better-auth';
import { APIError } from 'better-auth/api';
import { oauthProvider, oauthProviderAuthServerMetadata, verifyOAuthQueryParams } from '@better-auth/oauth-provider';
import {openCanonicalConsentCoordinator,CANONICAL_CIMD_SCOPE,CANONICAL_EPOCH_CLAIM} from './cimd-consent-lifecycle.mjs';
export {CANONICAL_CIMD_SCOPE};
import { cimd } from '@better-auth/cimd';
import { fetchClientMetadataResource } from '@better-auth/cimd/node';
import {configuredLearning,permitsLearningRead,createVerifiedLearningContext,LEARNING_READ_SCOPE} from './learning-access.mjs';

export const ORIGIN = 'https://waypoint.403.wtf';
export const ISSUER = ORIGIN+'/api/auth';
export const GITHUB_CALLBACK = ORIGIN+'/auth/callback';
export const WIDGET_RESOURCE = ORIGIN;
export const WIDGET_SCOPE = 'widget.stats.read';
export const MCP_RESOURCE = ORIGIN+'/life-os/mcp';
export const CANONICAL_MCP_RESOURCE = ORIGIN+'/mcp';
export const MCP_SCOPE = 'waypoint.mcp.read';
export const PROGRESS_WRITE_SCOPE = 'waypoint.progress.write';
export const OFFLINE_SCOPE = 'offline_access';
export const NATIVE_REDIRECT = 'wtf.403.waypoint:/oauth/callback';
export const WIDGET_PATH = '/life-os/widget-stats';

// Exact public ChatGPT metadata identity. No account identity, private key,
// dynamic registration, provider credential or arbitrary client URL.
export const CHATGPT_CIMD_ID = 'https://chatgpt.com/oauth/client.json';
export const CHATGPT_CIMD_REDIRECT = 'https://chatgpt.com/connector_platform_oauth_redirect';
export const CHATGPT_CIMD_JWKS = 'https://chatgpt.com/oauth/jwks.json';
const CLIENT_ASSERTION_TYPE = 'urn:ietf:params:oauth:client-assertion-type:jwt-bearer';
const CHATGPT_METADATA_GRANTS=new Set(['authorization_code','refresh_token','urn:ietf:params:oauth:grant-type:jwt-bearer']);

function canonicalChatgptCimdConfigured(config) {
  const flag=config?.canonicalChatgptCimdEnabled;
  if(flag===undefined || flag===false)return false;
  if(flag!==true || config?.canonicalMcpEnabled!==true ||
     config.canonicalMcpClientId!==CHATGPT_CIMD_ID ||
     config.canonicalMcpRedirectURI!==CHATGPT_CIMD_REDIRECT ||
     !configString(config.canonicalCimdIntrospectionClientId) ||
     !configString(config.canonicalCimdIntrospectionClientSecret,32) ||
     [CHATGPT_CIMD_ID,config.nativeClientId,config.mcpClientId,config.codexClientId,
      config.introspectionClientId].includes(config.canonicalCimdIntrospectionClientId) ||
     config.localEnrollment===true || config.codexEnrollment===true)
    throw Error('Distinct canonical ChatGPT CIMD requires explicit approved activation');
  return true;
}

// The companion provides resolve-once public DNS and pinned connections.
// Limit even that maintained transport to two exact owner-reviewed public
// resources; no other fetch, redirect, bearer/cookie or account data.
export function chatgptCimdOptions(secureFetch=fetchClientMetadataResource) {
  if(typeof secureFetch!=='function')throw Error('maintained CIMD transport required');
  return Object.freeze({
    metadataProfile:'mcp-2026-07-28',
    metadataRevalidationInterval:300,metadataStaleIfError:0,maxCacheEntries:1,
    metadataFetchPolicy:{minimumFetchInterval:5,maximumConcurrentFetches:1,
      maximumConcurrentFetchesPerOrigin:1,maximumFetchesPerMinute:12,maximumFetchesPerOriginPerMinute:12},
    isMetadataDocumentUrlAllowed:id=>id===CHATGPT_CIMD_ID,
    isCrossOriginJwksUriAllowed:()=>false,
    originBoundFields:['redirect_uris','post_logout_redirect_uris'],
    async fetchClientMetadataResource(input,init) {
      const target=input instanceof Request?input.url:input instanceof URL?input.href:input;
      const method=init?.method??(input instanceof Request?input.method:'GET');
      const headers=new Headers(init?.headers??(input instanceof Request?input.headers:undefined));
      if(![CHATGPT_CIMD_ID,CHATGPT_CIMD_JWKS].includes(target) || method!=='GET' ||
         headers.has('authorization') || headers.has('cookie'))throw Error('unapproved CIMD public fetch');
      const response=await secureFetch(input,init);
      if(!(response instanceof Response) || response.redirected ||
         (response.status>=300 && response.status<400 && response.status!==304))throw Error('CIMD redirect refused');
      if(target!==CHATGPT_CIMD_ID || response.status!==200)return response;
      // Do not synthesize/modify provider metadata or make onClientCreated a
      // security gate. Verify the reviewed actual document before handing it
      // to the maintained parser; a changed contract requires fresh review.
      const raw=await boundedBody(response,5120);
      if(raw===null)throw Error('CIMD metadata bounded response required');
      let doc;try{doc=JSON.parse(raw);}catch{throw Error('invalid CIMD metadata');}
      if(!doc || typeof doc!=='object' || Array.isArray(doc) ||
         doc.client_id!==CHATGPT_CIMD_ID ||
         !Array.isArray(doc.redirect_uris) || doc.redirect_uris.length!==1 ||
         doc.redirect_uris[0]!==CHATGPT_CIMD_REDIRECT ||
         doc.token_endpoint_auth_method!=='private_key_jwt' ||
         !Array.isArray(doc.token_endpoint_auth_methods_supported) ||
         !doc.token_endpoint_auth_methods_supported.includes('private_key_jwt') ||
         doc.token_endpoint_auth_methods_supported.some(x=>x!=='none'&&x!=='private_key_jwt') ||
         Object.hasOwn(doc,'client_secret') ||
         doc.jwks_uri!==CHATGPT_CIMD_JWKS || Object.hasOwn(doc,'jwks') ||
         Object.hasOwn(doc,'scope') ||
         !Array.isArray(doc.response_types)||doc.response_types.length!==1||doc.response_types[0]!=='code' ||
         !Array.isArray(doc.grant_types)||!doc.grant_types.includes('authorization_code') ||
         doc.grant_types.some(x=>!CHATGPT_METADATA_GRANTS.has(x)))
        throw Error('ChatGPT CIMD metadata differs from reviewed contract');
      const responseHeaders=new Headers(response.headers);
      responseHeaders.delete('content-length');
      return new Response(raw,{status:response.status,headers:responseHeaders});
    }
  });
}


// The actual ChatGPT redirect must be supplied from the connection configuration.
export function mcpClient(redirectURI) {
  const u = new URL(redirectURI);
  if (u.protocol !== 'https:' || u.hostname !== 'chatgpt.com' || u.port ||
      u.username || u.password || u.hash || u.search || !u.pathname.startsWith('/'))
    throw Error('Invalid ChatGPT redirect');
  return Object.freeze({client_name:'Waypoint ChatGPT', redirect_uris:[redirectURI],
    application_type:'web', token_endpoint_auth_method:'none', scope:MCP_SCOPE+' '+OFFLINE_SCOPE,
    grant_types:['authorization_code','refresh_token'], response_types:['code'],
    resources:[MCP_RESOURCE], require_pkce:true, skip_consent:false});
}

// Separate owner-enrolled canonical public client; not automatically created.
export function canonicalMcpClient(redirectURI) {
  const legacy=mcpClient(redirectURI);
  return Object.freeze({...legacy, client_name:'Waypoint ChatGPT canonical',
    scope:MCP_SCOPE+' '+OFFLINE_SCOPE, resources:[CANONICAL_MCP_RESOURCE]});
}
function canonicalMcpConfigured(config) {
  const useCimd=canonicalChatgptCimdConfigured(config);
  if(config?.canonicalMcpEnabled!==true)return false;
  const id=config.canonicalMcpClientId;
  // Disabling discovery must not reinterpret a prior CIMD client as a
  // manually enrolled canonical client, even if its token remains active.
  if(!useCimd && id===CHATGPT_CIMD_ID)throw Error('CIMD client is disabled');
  if(config.localEnrollment===true || config.codexEnrollment===true ||
     !configString(config.mcpClientId) || !configString(config.nativeClientId) ||
     !configString(config.introspectionClientId) || !configString(id) ||
     [config.mcpClientId,config.codexClientId,config.nativeClientId,config.introspectionClientId].includes(id))
    throw Error('Canonical MCP requires distinct pre-enrolled client');
  canonicalMcpClient(config.canonicalMcpRedirectURI);
  return true;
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
function validMcpScopes(value,learning=null,clientId=null,allowProgressWrite=false) {
  if(typeof value!=='string')return false;
  const scopes=value.split(' ');
  return scopes.includes(MCP_SCOPE) && new Set(scopes).size===scopes.length &&
    scopes.every(scope=>[MCP_SCOPE,OFFLINE_SCOPE].includes(scope) ||
      (allowProgressWrite && scope===PROGRESS_WRITE_SCOPE) ||
      (scope===LEARNING_READ_SCOPE && permitsLearningRead(learning,clientId)));
}
function clientBinding(config,id,canonical) {
  if(!configString(id))return null;
  if(id===config.nativeClientId)
    return {resource:WIDGET_RESOURCE,redirect:NATIVE_REDIRECT,kind:'widget',refresh:false};
  if(id===config.mcpClientId)
    return {resource:MCP_RESOURCE,redirect:config.mcpRedirectURI,kind:'mcp',refresh:true};
  if(id===config.codexClientId)
    return {resource:MCP_RESOURCE,redirect:config.codexRedirectURI,kind:'codex',refresh:true};
  if(canonical && id===config.canonicalMcpClientId) {
    const useCimd=canonicalChatgptCimdConfigured(config);
    return {resource:CANONICAL_MCP_RESOURCE,redirect:config.canonicalMcpRedirectURI,
      kind:useCimd?'canonical-cimd':'canonical',refresh:!useCimd};
  }
  return null;
}
function bindingRedirect(binding,redirect) {
  return binding.kind==='codex'?matchesCodexRedirect(redirect,binding.redirect):redirect===binding.redirect;
}
function bindingScopes(binding,scopes,learning,clientId) {
  if(binding.kind==='widget')return scopes===WIDGET_SCOPE;
  if(binding.kind==='canonical-cimd')return scopes===CANONICAL_CIMD_SCOPE;
  // Canonical public clients are read-only and never inherit legacy Learning.
  if(binding.kind==='canonical')return validMcpScopes(scopes,null,null,false);
  // Preserve the current private client split: ChatGPT remains read-only;
  // only the distinct enrolled Codex client may request progress writes.
  return (binding.kind==='mcp'||binding.kind==='codex')&&
    validMcpScopes(scopes,learning,clientId,binding.kind==='codex');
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

export function providerOptions(overrides={},canonicalEnabled=false,cimdEnabled=false,learning=null) {
  // Retain the two existing source-level call forms: the historical private
  // canonical helper passes Boolean modes; the private Learning helper
  // passes its exact read-only policy as the second argument. Neither form
  // infers/turns on the other authority, and mixed forms fail closed.
  if(canonicalEnabled===null||typeof canonicalEnabled==='object') {
    if(cimdEnabled!==false||learning!==null)throw Error('Conflicting issuer policy arguments');
    learning=canonicalEnabled;canonicalEnabled=false;
  }
  if(typeof canonicalEnabled!=='boolean'||typeof cimdEnabled!=='boolean')throw Error('Invalid issuer modes');
  if(cimdEnabled===true && canonicalEnabled!==true)throw Error('CIMD requires isolated canonical resource');
  if(learning!==null&&(!learning||Object.getPrototypeOf(learning)!==Object.prototype||
    Object.keys(learning).sort().join(',')!=='clientId,mode'||!permitsLearningRead(learning,learning.clientId)))
    throw Error('Invalid Learning read policy');
  const legacyExtra=learning?[LEARNING_READ_SCOPE]:[];
  return {
    loginPage:'/auth/sign-in',consentPage:'/auth/consent',
    scopes:[WIDGET_SCOPE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE,...legacyExtra,...(cimdEnabled===true?[CANONICAL_CIMD_SCOPE]:[])],
    resources:[
      {identifier:WIDGET_RESOURCE,allowedScopes:[WIDGET_SCOPE],accessTokenTtl:300},
      {identifier:MCP_RESOURCE,allowedScopes:[MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE,...legacyExtra],accessTokenTtl:300},
      ...(canonicalEnabled===true?[{identifier:CANONICAL_MCP_RESOURCE,allowedScopes:cimdEnabled===true?[CANONICAL_CIMD_SCOPE]:[MCP_SCOPE,OFFLINE_SCOPE],accessTokenTtl:300}]:[]),
    ],
    enforcePerClientResources:true,
    allowDynamicClientRegistration:false,allowUnauthenticatedClientRegistration:false,
    grantTypes:['authorization_code','refresh_token'], codeExpiresIn:120,signedQueryExpiresIn:600,accessTokenExpiresIn:300,
    refreshTokenExpiresIn:2592000,refreshTokenReuseInterval:0,
    ...(cimdEnabled===true?{clientRegistrationDefaultResources:[CANONICAL_MCP_RESOURCE],
      clientRegistrationAllowedResources:[],clientRegistrationDefaultScopes:[CANONICAL_CIMD_SCOPE],
      clientRegistrationAllowedScopes:[],clientRegistrationRequirePKCE:true}:{}),
    advertisedMetadata:{token_endpoint_auth_methods_supported:cimdEnabled===true?['none','private_key_jwt']:['none'],scopes_supported:[WIDGET_SCOPE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE,...legacyExtra,...(cimdEnabled===true?[CANONICAL_CIMD_SCOPE]:[])]},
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

export function createWaypointIssuer(database, config, {cimdTransport=fetchClientMetadataResource,canonicalMaintenanceLogin}={}) {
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
  const canonical=canonicalMcpConfigured(config);
  const useCimd=canonicalChatgptCimdConfigured(config);
  if(canonicalMaintenanceLogin!==undefined && (typeof canonicalMaintenanceLogin!=='function'||canonical||useCimd||localEnrollment||codexEnrollment))
    throw Error('Conflicting canonical maintenance login mode');
  // Optional Learning is a separate legacy read policy; it does not run
  // during enrollment or in a canonical maintenance flow.
  const learning=(localEnrollment||codexEnrollment||canonicalMaintenanceLogin!==undefined)?null:configuredLearning(config);
  let auth;
  async function ownerOnly(userId) {
    if(!configString(userId))return false;
    return await ownerSubject((await auth.$context).adapter,ownerId)===userId;
  }
  // Sole canonical coordinator, inside this issuer's existing DB. The
  // maintained adapter reads consent under the issuer's own authority; no
  // cookie capture, provider-row mutation or separate privileged operator.
  async function readCanonicalConsent({subject,epoch,clientId,resource,scope}) {
    if(clientId!==CHATGPT_CIMD_ID||resource!==CANONICAL_MCP_RESOURCE||scope!==CANONICAL_CIMD_SCOPE)return null;
    const rows=await (await auth.$context).adapter.findMany({model:'oauthConsent',
      where:[{field:'clientId',value:clientId},{field:'userId',value:subject},{field:'referenceId',value:epoch}],
      select:['id','clientId','userId','referenceId','scopes','resources'],limit:2});
    return Array.isArray(rows)&&rows.length===1?rows[0]:null;
  }
  const authority=useCimd?openCanonicalConsentCoordinator({database,clientId:CHATGPT_CIMD_ID,
    resource:CANONICAL_MCP_RESOURCE,ownerOnly,readConsent:readCanonicalConsent}):null;
  const opts=providerOptions({
    ...(authority?{postLogin:{page:'/auth/consent',shouldRedirect:()=>false,
      consentReferenceId:authority.reference},
      customTokenResponseFields:authority.issuance,
      extensions:[{claims:{accessToken:authority.claim}}]}:{}),
    clientPrivileges:async ({action,user,headers})=>
      (localEnrollment || codexEnrollment) && action==='create' && headers.get('origin')===ORIGIN && await ownerOnly(user?.id),
    resourcePrivileges:async ({action,user,headers,resourceId})=>
      (localEnrollment || codexEnrollment) && action==='link' && [WIDGET_RESOURCE,MCP_RESOURCE].includes(resourceId) &&
      headers.get('origin')===ORIGIN && await ownerOnly(user?.id)
  },canonical,useCimd,learning);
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
    plugins:[oauthProvider(opts),...(useCimd?[cimd(chatgptCimdOptions(cimdTransport))]:[])],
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
  let consentQueue=Promise.resolve(),consentPending=0;
  function serializeConsent(fn) {
    if(consentPending>=4)throw new Error('Canonical consent temporarily unavailable');
    consentPending++;
    const result=consentQueue.then(fn,fn).finally(()=>{consentPending--;});
    consentQueue=result.catch(()=>{});return result;
  }
  async function currentOwnerSession(headers) {
    // Existing normal server-side maintained session verification of the
    // current incoming authenticated request. No cookies copied or stored.
    const session=await auth.api.getSession({headers});
    return session?.user?.id&&session.session?.userId===session.user.id&&await ownerOnly(session.user.id)?session:null;
  }
  function exactSignedCanonicalQuery(q) {
    return [['client_id',CHATGPT_CIMD_ID],['resource',CANONICAL_MCP_RESOURCE],
      ['scope',CANONICAL_CIMD_SCOPE],['redirect_uri',CHATGPT_CIMD_REDIRECT],
      ['response_type','code'],['code_challenge_method','S256']].every(([k,v])=>q.getAll(k).length===1&&q.get(k)===v)&&
      q.getAll('code_challenge').length===1&&/^[A-Za-z0-9_-]{43}$/.test(q.get('code_challenge')??'')&&
      q.getAll('state').length<=1&&(q.get('state')??'').length<=1024&&
      q.getAll('exp').length===1&&/^[0-9]{1,16}$/.test(q.get('exp')??'');
  }
  function signedConsentDigest(q) {
    // Fixed signed authorization facts uniquely identify the reviewed
    // continuation; no OAuth code, signature, cookie or raw session stored.
    const facts=['client_id','resource','scope','redirect_uri','response_type','code_challenge_method',
      'code_challenge','state','exp'].map(k=>q.get(k));
    return createHash('sha256').update(JSON.stringify(facts)).digest('hex');
  }
  async function approvedConsentResponse(response,query) {
    if(!(response instanceof Response)||response.status>=400)return false;
    let location=response.headers.get('location');
    if(!location)try {const raw=await boundedBody(response.clone());const data=JSON.parse(raw);location=data?.url;}catch{return false;}
    let target;try{target=new URL(location);}catch{return false;}
    const expected=new URL(CHATGPT_CIMD_REDIRECT);
    return target.origin===expected.origin&&target.pathname===expected.pathname&&
      !target.username&&!target.password&&!target.hash&&!target.searchParams.has('error')&&
      target.searchParams.getAll('code').length===1&&!!target.searchParams.get('code')&&
      target.searchParams.get('iss')===ISSUER&&target.searchParams.get('state')===query.get('state');
  }
  // An ingress adapter MUST supply unchanged raw path and validated TLS origin;
  // WHATWG path normalization alone is insufficient. No management,
  // introspection, account linking, arbitrary registration or other auth
  // routes are forwarded through this boundary.
  async function issuerRequest(request,{rawPath}={}) {
    const url=new URL(request.url);
    if(url.origin!==ORIGIN || rawPath!==url.pathname)return deny();
    if(discovery.has(rawPath) && request.method==='GET' && !url.search)
      return metadata(request);
    if(rawPath==='/api/auth/waypoint/canonical-disconnect') {
      if(!authority||request.method!=='POST'||url.search||request.headers.get('origin')!==ORIGIN||
         request.headers.has('authorization')||!/^application\/json(?:;\s*charset=utf-8)?$/i.test(request.headers.get('content-type')??''))return deny();
      let body;try{body=JSON.parse(await boundedBody(request));}catch{return deny();}
      if(!body||typeof body!=='object'||Array.isArray(body)||Object.keys(body).length!==1||body.confirm!==true)return deny();
      try{if(!await currentOwnerSession(request.headers))return deny();
        return await serializeConsent(async()=>{
        const principal=await currentOwnerSession(request.headers);if(!principal)return deny();
        const retired=await authority.disconnect(principal.user,principal.session);let cleanupPending=false;
        for(const entry of retired) {
          // Delete only this exact recipient/canonical consent, after durable
          // local retirement, through the maintained authenticated owner API.
          try{const c=await readCanonicalConsent({subject:entry.subject,epoch:entry.epoch,
            clientId:CHATGPT_CIMD_ID,resource:CANONICAL_MCP_RESOURCE,scope:CANONICAL_CIMD_SCOPE});
            if(c?.id===entry.consentId)
              await auth.api.deleteOAuthConsent({headers:request.headers,body:{id:entry.consentId}});
            else if(c)cleanupPending=true;
          }catch{cleanupPending=true;}
        }
        return Response.json({canonical_disconnected:true,provider_consent_cleanup_pending:cleanupPending},{headers:{'cache-control':'no-store'}});
      });}catch{return deny();}
    }
    if(publicRoutes.get(rawPath)!==request.method)return deny();
    if(localEnrollment && (rawPath==='/api/auth/oauth2/authorize' ||
        rawPath==='/api/auth/oauth2/token'))return deny();
    if(rawPath==='/api/auth/oauth2/authorize'){
      // Each pre-enrolled client has a separate redirect, resource and scope.
      const id=url.searchParams.get('client_id');
      const binding=clientBinding(config,id,canonical);
      if(url.searchParams.getAll('client_id').length!==1 || !binding ||
         url.searchParams.getAll('resource').length!==1 ||
         url.searchParams.get('resource')!==binding.resource ||
         url.searchParams.getAll('scope').length!==1 ||
         !bindingScopes(binding,url.searchParams.get('scope'),learning,id) ||
         url.searchParams.getAll('redirect_uri').length!==1 ||
         !bindingRedirect(binding,url.searchParams.get('redirect_uri')) ||
         url.searchParams.getAll('code_challenge_method').length!==1 ||
         url.searchParams.get('code_challenge_method')!=='S256')return deny();
      if(binding.kind==='canonical-cimd' &&
         (url.searchParams.getAll('response_type').length!==1||url.searchParams.get('response_type')!=='code'||
          url.searchParams.getAll('code_challenge').length!==1||
          !/^[A-Za-z0-9_-]{43}$/.test(url.searchParams.get('code_challenge')??'')))return deny();
    }
    if(rawPath==='/api/auth/sign-in/social' || rawPath==='/api/auth/oauth2/consent') {
      if(request.headers.get('origin')!==ORIGIN ||
        !/^application\/json(?:;\s*charset=utf-8)?$/i.test(request.headers.get('content-type')??''))return deny();
      const input=await boundedBody(request);let data;
      try{data=JSON.parse(input);}catch{return deny();}
      if(!data || typeof data!=='object' || Array.isArray(data))return deny();
      let body;
      if(rawPath.endsWith('/social')){
        // The existing owner enrollment callback may be used in one exact
        // separate canonical-OFF maintenance window; never turn on old
        // native/Codex enrollment privileges or accept arbitrary redirect.
        let maintenance=false;
        if(canonicalMaintenanceLogin&&data.provider==='github'&&data.callbackURL===ORIGIN+'/auth/enroll'&&
           !url.search&&!request.headers.has('authorization')&&input===JSON.stringify(data)&&
           Object.keys(data).sort().join(',')==='callbackURL,provider'){
          try{maintenance=await canonicalMaintenanceLogin()===true;}catch{return deny();}
          if(!maintenance)return deny();
        }
        const allowed=(localEnrollment || codexEnrollment || maintenance)?['provider','oauth_query','callbackURL']:['provider','oauth_query'];
        if(data.provider!=='github' || Object.keys(data).some(k=>!allowed.includes(k)) ||
           (data.callbackURL!==undefined && data.callbackURL!==ORIGIN+'/auth/enroll'))return deny();
        if(!localEnrollment && !codexEnrollment && !maintenance && (typeof data.oauth_query!=='string' || !data.oauth_query.length))return deny();
        if(data.oauth_query!==undefined && (typeof data.oauth_query!=='string' || data.oauth_query.length>8192))return deny();
        body={provider:'github',...(data.oauth_query===undefined?{}:{oauth_query:data.oauth_query}),
          ...(data.callbackURL===undefined?{}:{callbackURL:data.callbackURL})};
      }else{
        if(typeof data.accept!=='boolean' || typeof data.oauth_query!=='string' ||
            data.oauth_query.length<1 || data.oauth_query.length>8192 ||
            Object.keys(data).some(k=>!['accept','oauth_query'].includes(k)))return deny();
        body={accept:data.accept,oauth_query:data.oauth_query};
      }
      // The pinned provider still checks the signed continuation. Do not
      // continue a pending canonical sign-in or consent after the feature
      // has been disabled; leave legacy and enrollment flows unchanged.
      if(body.oauth_query) {
        const continuation=new URLSearchParams(body.oauth_query);
        if(!canonical && continuation.getAll('resource').includes(CANONICAL_MCP_RESOURCE))return deny();
        const canonicalContinuation=continuation.getAll('resource').includes(CANONICAL_MCP_RESOURCE);
        const isCimd=continuation.getAll('client_id').includes(CHATGPT_CIMD_ID);
        if(canonicalContinuation && (isCimd!==useCimd))return deny();
        // Do not continue a pending Learning scope after separate legacy
        // policy was removed, and never accept it on the canonical resource.
        if(continuation.getAll('scope').some(value=>value.split(' ').includes(LEARNING_READ_SCOPE))) {
          const clientId=continuation.get('client_id');
          const learningBinding=clientBinding(config,clientId,canonical);
          if(canonicalContinuation||continuation.getAll('client_id').length!==1||
             continuation.getAll('scope').length!==1||continuation.getAll('resource').length!==1||
             continuation.get('resource')!==MCP_RESOURCE||learningBinding?.kind!=='mcp'||
             !bindingScopes(learningBinding,continuation.get('scope'),learning,clientId))return deny();
        }
      }
      const headers=new Headers(request.headers);headers.delete('content-length');
      // Only the separately scoped canonical consent acceptance enters the
      // app-owned generation lifecycle. The maintained provider still
      // validates its signed continuation and authenticates the same owner.
      if(authority&&rawPath==='/api/auth/oauth2/consent'&&body.oauth_query) {
        const query=new URLSearchParams(body.oauth_query);
        if(query.getAll('resource').includes(CANONICAL_MCP_RESOURCE)) {
          if(!exactSignedCanonicalQuery(query)||!await verifyOAuthQueryParams(body.oauth_query,config.secret))return deny();
          if(body.accept===true)try{if(!await currentOwnerSession(request.headers))return deny();
            return await serializeConsent(async()=>{
            const principal=await currentOwnerSession(request.headers);if(!principal)return deny();
            // If queue delay expired the signed query, never mutate authority.
            if(!await verifyOAuthQueryParams(body.oauth_query,config.secret))return deny();
            const epoch=await authority.beginConsent(principal.user,principal.session,signedConsentDigest(query));
            try {
              const response=await auth.handler(new Request(request.url,{method:'POST',headers,body:JSON.stringify(body)}));
              if(!await approvedConsentResponse(response,query)){authority.retire(epoch);return deny();}
              await authority.activate(epoch,principal.user,principal.session);
              return response;
            }catch{authority.retire(epoch);return deny();}
          });}catch{return deny();}
        }
      }
      return auth.handler(new Request(request.url,{method:'POST',headers,body:JSON.stringify(body)}));
    }
    if(rawPath==='/api/auth/oauth2/token' || rawPath==='/api/auth/oauth2/revoke'){
      if(request.headers.has('authorization') ||
        !/^application\/x-www-form-urlencoded(?:;\s*charset=utf-8)?$/i.test(request.headers.get('content-type')??''))return deny();
      const input=await boundedBody(request);if(input===null)return deny();
      const body=new URLSearchParams(input);
      const binding=clientBinding(config,body.get('client_id'),canonical);
      if(!binding)return deny();
      const tokenRequest=rawPath.endsWith('/token');
      const refresh=tokenRequest && body.get('grant_type')==='refresh_token';
      const cimdRequest=binding.kind==='canonical-cimd';
      if(cimdRequest && refresh)return deny();
      const keys=tokenRequest?(refresh?['grant_type','client_id','refresh_token','resource']:
        ['grant_type','client_id','redirect_uri','code','code_verifier','resource']):
        ['client_id','token','token_type_hint'];
      // The maintained issuer verifies signature, assertion audience, expiry,
      // one-use assertion identity and PKCE. This façade only binds the exact
      // new mode, never accepts assertion fields on legacy/native requests.
      if(cimdRequest)keys.push('client_assertion_type','client_assertion');
      const optional=refresh?['scope']:(!tokenRequest?['token_type_hint']:[]);
      const required=keys.filter(k=>!optional.includes(k));
      if([...body.keys()].some(k=>!keys.includes(k) && !optional.includes(k)) ||
         required.some(k=>body.getAll(k).length!==1 || !body.get(k)) ||
         optional.some(k=>body.getAll(k).length>1 || (body.has(k) && !body.get(k))))return deny();
      if(cimdRequest && (body.get('client_assertion_type')!==CLIENT_ASSERTION_TYPE ||
         body.get('client_assertion').length>12000))return deny();
      if(refresh && body.has('scope') && !bindingScopes(binding,body.get('scope'),learning,body.get('client_id')))return deny();
      if(tokenRequest){
        if(refresh) {
          if(!binding.refresh || body.get('resource')!==binding.resource)return deny();
        } else if(body.get('grant_type')!=='authorization_code' ||
          !bindingRedirect(binding,body.get('redirect_uri')) ||
          body.get('resource')!==binding.resource)return deny();
      }else if(body.has('token_type_hint') && body.get('token_type_hint')!=='access_token' &&
        !(binding.refresh && body.get('token_type_hint')==='refresh_token'))return deny();
      const headers=new Headers(request.headers);headers.delete('content-length');
      return auth.handler(new Request(request.url,{method:'POST',headers,body}));
    }
    if(rawPath==='/auth/callback') {
      url.pathname='/api/auth/callback/github';
      return auth.handler(new Request(url,{method:'GET',headers:request.headers}));
    }
    return auth.handler(request);
  }
  const resolveOwnerSubject=async()=>ownerSubject((await auth.$context).adapter,ownerId);
  return {auth,issuerRequest,ownerOnly,localEnrollment,resolveOwnerSubject,currentOwnerSession,canonicalConsentAuthority:authority?Object.freeze({verify:authority.verify}):null};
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
  const resource=args.resource??MCP_RESOURCE;
  if(resource!==MCP_RESOURCE && resource!==CANONICAL_MCP_RESOURCE)return null;
  if(resource===CANONICAL_MCP_RESOURCE) {
    try {if(!canonicalMcpConfigured(args.config))return null;} catch {return null;}
  }
  let useCimd=false;
  try {if(resource===CANONICAL_MCP_RESOURCE)useCimd=canonicalChatgptCimdConfigured(args.config);} catch{return null;}
  return verifyGrant({...args,kind:resource===CANONICAL_MCP_RESOURCE?(useCimd?'canonical-cimd':'canonical'):'mcp'});
}
async function verifyGrant({auth,authorizationValues,config,kind,now=Date.now(),canonicalConsentAuthority}) {
  const clientIds=kind==='widget'?[config?.nativeClientId]:(kind==='canonical'||kind==='canonical-cimd')?
    [config?.canonicalMcpClientId]:[config?.mcpClientId,config?.codexClientId].filter(Boolean);
  const audience=kind==='widget'?WIDGET_RESOURCE:(kind==='canonical'||kind==='canonical-cimd')?CANONICAL_MCP_RESOURCE:MCP_RESOURCE;
  const scope=kind==='widget'?WIDGET_SCOPE:kind==='canonical-cimd'?CANONICAL_CIMD_SCOPE:MCP_SCOPE;
  const introspector=kind==='canonical-cimd'?config?.canonicalCimdIntrospectionClientId:config?.introspectionClientId;
  const introspectionSecret=kind==='canonical-cimd'?config?.canonicalCimdIntrospectionClientSecret:config?.introspectionClientSecret;
  const learning=kind==='mcp'&&config?.localEnrollment!==true&&config?.codexEnrollment!==true?configuredLearning(config):null;
  // Caller supplies raw Authorization header list (not coalesced), after
  // fixed ingress method/origin/raw-path checks, never request identity.
  if(config?.enabled!==true || config.localEnrollment===true ||
    !canonicalGithubId(config.ownerGithubId) || !clientIds.length || clientIds.some(id=>!configString(id)) ||
    !configString(introspector) || !configString(introspectionSecret,32) ||
    clientIds.includes(introspector) ||
    !Array.isArray(authorizationValues) || authorizationValues.length!==1 ||
    typeof authorizationValues[0]!=='string' ||
    !/^Bearer [A-Za-z0-9._~+/-]{16,2048}={0,2}$/.test(authorizationValues[0]))return null;
  try {
    const token=authorizationValues[0].slice(7);
    const active=await auth.api.oauth2Introspect({body:{
      token,token_type_hint:'access_token',
      client_id:introspector, client_secret:introspectionSecret
    }});
    if(active?.active!==true || active.iss!==ISSUER ||
       !clientIds.includes(active.client_id) || active.azp!==active.client_id ||
       !(active.aud===audience || (Array.isArray(active.aud)&&
          active.aud.length===1 && active.aud[0]===audience)) ||
       ((kind==='widget'||kind==='canonical-cimd')?active.scope!==scope:
         kind==='canonical'?!validMcpScopes(active.scope,null,null,false):
         !validMcpScopes(active.scope,learning,active.client_id,!!config.codexClientId&&
           config.codexClientId!==config.mcpClientId&&active.client_id===config.codexClientId)) || active.token_type?.toLowerCase()!=='bearer' ||
       !configString(active.sid) || !configString(active.sub) ||
       !Number.isSafeInteger(active.exp) || !Number.isFinite(now) || active.exp*1000<=now)
      return null;
    const owner=await ownerSubject((await auth.$context).adapter,config.ownerGithubId);
    if(owner!==active.sub)return null;
    if(kind==='canonical-cimd' &&
       (!Number.isSafeInteger(active.iat) || active.iat*1000>now || active.exp<=active.iat || active.exp-active.iat>300 ||
        typeof canonicalConsentAuthority?.verify!=='function' ||
        !await canonicalConsentAuthority.verify({subject:owner,sid:active.sid,epoch:active[CANONICAL_EPOCH_CLAIM]})))return null;
    // Canonical separate semantic scope maps to the existing internal read
    // permission only after the exact provider and generation checks.
    const scopes=kind==='widget'?[scope]:kind==='canonical-cimd'?[MCP_SCOPE]:active.scope.split(' ').filter(s=>s!==OFFLINE_SCOPE);
    const learningContext=kind==='mcp'&&scopes.includes(LEARNING_READ_SCOPE)?createVerifiedLearningContext(active,owner,learning):null;
    if(scopes.includes(LEARNING_READ_SCOPE)&&!learningContext)return null;
    return Object.freeze({subject:owner,audience,scopes,expires_at:new Date(active.exp*1000).toISOString(),
      ...(kind==='canonical-cimd'?{canonicalEpoch:active[CANONICAL_EPOCH_CLAIM]}:{}),...(learningContext?{learning:learningContext}:{})});
  } catch {
    // Provider/DB failure, bad credential or revoked session: no grant.
    return null;
  }
}
