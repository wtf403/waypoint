// Internal source-only one-use Waypoint canonical introspector maintenance
// capability. NOT wired to any HTTP route, CLI, service or production state.
// Future owner/operator integration must supply the authenticated request in
// process, authoritative protected config/lock projection and fixed private
// directory under the existing deployment authority. Never copy cookies or
// expose the internal Better Auth instance/admin API or generated secret.
import {betterAuth} from 'better-auth';
import {oauthProvider} from '@better-auth/oauth-provider';
import {createHash,randomBytes} from 'node:crypto';
import {constants,openSync,closeSync,readFileSync,writeFileSync,fsyncSync,fstatSync,lstatSync,realpathSync,renameSync,existsSync} from 'node:fs';
import {join,isAbsolute} from 'node:path';
import {ORIGIN,CANONICAL_MCP_RESOURCE,CANONICAL_CIMD_SCOPE,CHATGPT_CIMD_ID,CHATGPT_CIMD_REDIRECT,providerOptions} from './issuer.mjs';

export const CANONICAL_INTROSPECTOR_PROFILE='waypoint-canonical-introspector-v1';
const REVIEWED_OFF_SOURCE='e8f741312d11de8099267aff8cd7f0e13251deb18dcd211384287e73c07cdcd1';
const RECEIPT='canonical-introspector-receipt.json';
const TEMP='canonical-introspector-receipt.next.json';
const PLAN='canonical-activation-proposal.json';
const NAME='Waypoint canonical resource verification';
const UNUSED_REDIRECT=ORIGIN+'/auth/unused-canonical-introspection-client';
const DENIED='Canonical introspector maintenance refused';
function require(ok){if(!ok)throw Error(DENIED);}
const sha=data=>createHash('sha256').update(data).digest('hex');
const digest=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
const id=(value,min=1)=>typeof value==='string'&&value.length>=min&&value.length<=512&&/^[!-~]+$/.test(value);
const own=(object,key)=>Object.prototype.hasOwnProperty.call(object,key);
const exactly=(obj,keys)=>!!obj&&Object.getPrototypeOf(obj)===Object.prototype&&Object.keys(obj).sort().join('\0')===[...keys].sort().join('\0');
const array=(value,...expected)=>Array.isArray(value)&&value.length===expected.length&&value.every((x,i)=>x===expected[i]);
const normalized=value=>Array.isArray(value)?value.map(normalized):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(k=>[k,normalized(value[k])])):value;
const encode=value=>Buffer.from(JSON.stringify(normalized(value))+'\n');
function privateDirectory(dir){
  require(typeof dir==='string'&&isAbsolute(dir)&&realpathSync(dir)===dir);
  const s=lstatSync(dir);require(s.isDirectory()&&s.uid===process.geteuid()&&(s.mode&0o777)===0o700);
}
function syncDir(dir){const fd=openSync(dir,constants.O_RDONLY|constants.O_DIRECTORY|constants.O_NOFOLLOW);try{fsyncSync(fd);}finally{closeSync(fd);}}
function privateRead(dir,name){
  privateDirectory(dir);const path=join(dir,name);
  const before=lstatSync(path);
  require(before.isFile()&&before.uid===process.geteuid()&&(before.mode&0o777)===0o600&&before.nlink===1&&before.size>0&&before.size<=8192);
  // Never block opening a substituted FIFO/device before fstat can deny it.
  const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK|constants.O_CLOEXEC);
  try{
    const s=fstatSync(fd),current=lstatSync(path);
    require(s.isFile()&&s.uid===process.geteuid()&&(s.mode&0o777)===0o600&&s.nlink===1&&s.size>0&&s.size<=8192&&
      s.dev===before.dev&&s.ino===before.ino&&s.dev===current.dev&&s.ino===current.ino);
    const raw=readFileSync(fd);require(raw.length===s.size);
    const value=JSON.parse(raw.toString('utf8'));require(encode(value).equals(raw)); // reject duplicate fields, malformed/ambiguous bytes.
    return {raw,value};
  }finally{closeSync(fd);}
}
function privateWrite(dir,name,value){
  privateDirectory(dir);const raw=encode(value);require(raw.length>0&&raw.length<=8192);
  const fd=openSync(join(dir,name),constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW|constants.O_CLOEXEC,0o600);
  try{const s=fstatSync(fd);require(s.isFile()&&s.uid===process.geteuid()&&(s.mode&0o777)===0o600&&s.nlink===1);writeFileSync(fd,raw);fsyncSync(fd);}finally{closeSync(fd);}
  syncDir(dir);return sha(raw);
}
function protectedOffConfig(config){
  require(config&&config.enabled===true&&id(config.secret,32));
  for(const key of ['canonicalMcpEnabled','canonicalChatgptCimdEnabled','localEnrollment','codexEnrollment'])require(!own(config,key)||config[key]===false);
  for(const key of ['canonicalMcpClientId','canonicalMcpRedirectURI','canonicalCimdIntrospectionClientId','canonicalCimdIntrospectionClientSecret'])require(!own(config,key));
  const legacy=[config.nativeClientId,config.mcpClientId,config.introspectionClientId,...(config.codexClientId?[config.codexClientId]:[])];
  require(legacy.every(v=>id(v))&&new Set(legacy).size===legacy.length&&!legacy.includes(CHATGPT_CIMD_ID));
  return {secret:config.secret,legacy:Object.freeze([...legacy])};
}
async function checkedGuard(guard,expected){
  // Trusted future adapter must project actual source/locked protected
  // config state. Its booleans are not by themselves an operator grant.
  const fact=await guard();
  require(exactly(fact,['sourceProfile','protectedConfigSha256','canonicalMcpEnabled','canonicalChatgptCimdEnabled','maintenanceLockHeld','noOtherPendingConfirmed']));
  const snapshot=Object.freeze({sourceProfile:fact.sourceProfile,protectedConfigSha256:fact.protectedConfigSha256,
    canonicalMcpEnabled:fact.canonicalMcpEnabled,canonicalChatgptCimdEnabled:fact.canonicalChatgptCimdEnabled,
    maintenanceLockHeld:fact.maintenanceLockHeld,noOtherPendingConfirmed:fact.noOtherPendingConfirmed});
  require(snapshot.sourceProfile===REVIEWED_OFF_SOURCE&&digest(snapshot.protectedConfigSha256)&&
    ['absent','false'].includes(snapshot.canonicalMcpEnabled)&&['absent','false'].includes(snapshot.canonicalChatgptCimdEnabled)&&
    snapshot.maintenanceLockHeld===true&&snapshot.noOtherPendingConfirmed===true&&(!expected||expected===snapshot.protectedConfigSha256));
  return snapshot.protectedConfigSha256;
}
const fixedMetadata=()=>({client_name:NAME,redirect_uris:[UNUSED_REDIRECT],application_type:'web',
  token_endpoint_auth_method:'client_secret_post',scope:CANONICAL_CIMD_SCOPE,grant_types:['authorization_code'],
  response_types:['code'],resources:[CANONICAL_MCP_RESOURCE],require_pkce:true,skip_consent:false});
function metadataMatches(client,subject,clientId){
  require(client&&id(client.client_id)&&client.client_id===clientId&&client.user_id===subject&&client.client_name===NAME&&
    client.token_endpoint_auth_method==='client_secret_post'&&client.application_type==='web'&&client.scope===CANONICAL_CIMD_SCOPE&&
    array(client.redirect_uris,UNUSED_REDIRECT)&&array(client.grant_types,'authorization_code')&&array(client.response_types,'code')&&
    client.require_pkce===true&&client.skip_consent===false&&client.disabled===false);
}
async function currentOwnerProof({ownerAuth,ownerOnly,headers}){
  require(typeof ownerAuth?.api?.getSession==='function'&&typeof ownerOnly==='function'&&headers instanceof Headers&&headers.get('origin')===ORIGIN);
  const cookie=headers.get('cookie');require(typeof cookie==='string'&&cookie.length>0&&cookie.length<=8192);
  // Genuine current same-origin owner request; do not forward any other
  // credential/header or copy the cookie into a receipt/output/log.
  const boundHeaders=new Headers({origin:ORIGIN,cookie});
  const live=await ownerAuth.api.getSession({headers:boundHeaders});
  require(id(live?.user?.id)&&id(live?.session?.id)&&live.session.userId===live.user.id&&await ownerOnly(live.user.id));
  return Object.freeze({owner:live.user.id,sessionId:live.session.id,boundHeaders});
}
async function createPrivateProvider({database,config,ownerOnly,guard,ownerProof,expected,mode,existingId}){
  const current=protectedOffConfig(config);
  require(database&&typeof ownerOnly==='function'&&typeof guard==='function');
  const {owner,sessionId,boundHeaders}=ownerProof;
  // No provider public handler is returned/exposed; creation and read are
  // limited to this active session and fixed operation. Its private resource
  // config contains canonical solely to support the fixed managed link.
  let allowedId=existingId,creating=false;
  const authorized=async (user,session,requestHeaders)=>{
    await checkedGuard(guard,expected);
    return !!owner&&user?.id===owner&&session?.id===sessionId&&session.userId===owner&&
      requestHeaders.get('origin')===ORIGIN&&await ownerOnly(owner);
  };
  const auth=betterAuth({baseURL:ORIGIN,basePath:'/api/auth',secret:current.secret,database,emailAndPassword:{enabled:false},
    trustedOrigins:[ORIGIN],advanced:{useSecureCookies:true},logger:{disabled:true},
    plugins:[oauthProvider(providerOptions({
      grantTypes:['authorization_code'],scopes:[CANONICAL_CIMD_SCOPE],
      advertisedMetadata:{token_endpoint_auth_methods_supported:['client_secret_post'],scopes_supported:[CANONICAL_CIMD_SCOPE]},
      // Only the new resource can be seeded, after durable attempt marker.
      // Never overwrite an existing resource policy or seed legacy resources.
      resources:mode==='provision'?[{identifier:CANONICAL_MCP_RESOURCE,allowedScopes:[CANONICAL_CIMD_SCOPE],accessTokenTtl:300}]:[],resourceSeedMode:'insertOnly',
      clientRegistrationDefaultResources:mode==='provision'?[CANONICAL_MCP_RESOURCE]:[],
      clientPrivileges:async ({action,user,session,headers:requestHeaders,clientId})=>
        await authorized(user,session,requestHeaders)&&((mode==='provision'&&creating&&action==='create'&&!allowedId)||
          (action==='read'&&!!allowedId&&clientId===allowedId)),
      resourcePrivileges:async ({action,user,session,headers:requestHeaders,resourceId})=>
        mode==='provision'&&creating&&!allowedId&&action==='link'&&resourceId===CANONICAL_MCP_RESOURCE&&await authorized(user,session,requestHeaders)
    },true,true))]});
  async function recheckOwner(){
    await checkedGuard(guard,expected);
    const now=await auth.api.getSession({headers:boundHeaders});
    require(now?.user?.id===owner&&now?.session?.id===sessionId&&now.session.userId===owner&&await ownerOnly(owner));
  }
  async function verify(clientId,secret){
    require(id(clientId)&&id(secret,32)&&!current.legacy.includes(clientId)&&clientId!==CHATGPT_CIMD_ID&&clientId===allowedId);
    await recheckOwner();
    const readback=await auth.api.getOAuthClient({headers:boundHeaders,query:{client_id:clientId}});
    metadataMatches(readback,owner,clientId);require(readback.client_secret===undefined);
    // Supported maintained adapter inside the issuer; exactly one link for
    // this newly created identity, no other client/token/session/secret read.
    const adapter=(await auth.$context).adapter;
    const links=await adapter.findMany({model:'oauthClientResource',where:[{field:'clientId',value:clientId}],select:['clientId','resourceId'],limit:2});
    require(Array.isArray(links)&&links.length===1&&links[0].clientId===clientId&&links[0].resourceId===CANONICAL_MCP_RESOURCE);
    // Read only exact nonsecret policy projection, not stored client secret.
    const row=await adapter.findOne({model:'oauthClient',where:[{field:'clientId',value:clientId}],
      select:['clientId','userId','clientCredentialsScopes','clientDiscoveryId','disabled']});
    require(row?.clientId===clientId&&row.userId===owner&&row.disabled===false&&
      (row.clientCredentialsScopes==null||array(row.clientCredentialsScopes))&&row.clientDiscoveryId==null);
    const resource=await adapter.findOne({model:'oauthResource',where:[{field:'identifier',value:CANONICAL_MCP_RESOURCE}],
      select:['identifier','allowedScopes','accessTokenTtl','disabled']});
    require(resource?.identifier===CANONICAL_MCP_RESOURCE&&array(resource.allowedScopes,CANONICAL_CIMD_SCOPE)&&
      resource.accessTokenTtl===300&&resource.disabled===false);
    // Check credential authentication with a fresh locally invented non-token.
    // No user token or actual authorized read is required/consumed.
    const inactive=await auth.api.oauth2Introspect({body:{token:'invalid-'+randomBytes(32).toString('hex'),token_type_hint:'access_token',
      client_id:clientId,client_secret:secret}});
    require(inactive?.active===false);await recheckOwner();
  }
  return Object.freeze({subjectDigest:sha(owner),async create(){
    require(mode==='provision'&&!creating&&!allowedId);await recheckOwner();creating=true;
    let created;
    try{created=await auth.api.adminCreateOAuthClient({headers:boundHeaders,body:fixedMetadata()});}
    finally{creating=false;}
    require(id(created?.client_id)&&id(created?.client_secret,32)&&!current.legacy.includes(created.client_id)&&created.client_id!==CHATGPT_CIMD_ID);
    metadataMatches(created,owner,created.client_id);require(array(created.resources,CANONICAL_MCP_RESOURCE)&&array(created.client_credentials_scopes));
    allowedId=created.client_id;await verify(allowedId,created.client_secret);
    return Object.freeze({clientId:allowedId,clientSecret:created.client_secret});
  },verify,recheckOwner});
}
function marker(base,subjectDigest){return {profile:CANONICAL_INTROSPECTOR_PROFILE,phase:'started',protectedConfigSha256:base,ownerSubjectSha256:subjectDigest};}
function preparedRecord(value,base,subjectDigest,config){
  require(exactly(value,['profile','phase','protectedConfigSha256','ownerSubjectSha256','clientId','clientSecret'])&&
    value.profile===CANONICAL_INTROSPECTOR_PROFILE&&value.phase==='prepared'&&value.protectedConfigSha256===base&&
    value.ownerSubjectSha256===subjectDigest&&id(value.clientId)&&id(value.clientSecret,32)&&
    !protectedOffConfig(config).legacy.includes(value.clientId)&&value.clientId!==CHATGPT_CIMD_ID);
  return Object.freeze({...value});
}
export async function provisionCanonicalIntrospector({database,config,ownerAuth,ownerOnly,guard,headers,directory}){
  try{
    privateDirectory(directory);const base=await checkedGuard(guard);protectedOffConfig(config);
    // Authenticate against the existing OFF issuer before constructing the
    // maintenance provider (which can lazily seed a resource on initialization).
    const ownerProof=await currentOwnerProof({ownerAuth,ownerOnly,headers});
    require(!existsSync(join(directory,RECEIPT))&&!existsSync(join(directory,TEMP))&&!existsSync(join(directory,PLAN)));
    // A stale/previously seeded resource is not authority to recreate or
    // re-enroll. Query just the identifier via the current issuer adapter.
    const prior=await (await ownerAuth.$context).adapter.findOne({model:'oauthResource',
      where:[{field:'identifier',value:CANONICAL_MCP_RESOURCE}],select:['identifier']});
    require(prior===null);
    await checkedGuard(guard,base);
    const begun=marker(base,sha(ownerProof.owner));
    // Commit one-use attempt marker *before* even constructing the private
    // provider or seeding the new resource/creating its client.
    // Any error after this point is terminal/uncertain, never auto retry.
    privateWrite(directory,RECEIPT,begun);
    const provider=await createPrivateProvider({database,config,ownerOnly,guard,ownerProof,expected:base,mode:'provision'});
    const created=await provider.create();
    await checkedGuard(guard,base);
    const record={...begun,phase:'prepared',clientId:created.clientId,clientSecret:created.clientSecret};
    preparedRecord(record,base,provider.subjectDigest,config);
    const stageSha=privateWrite(directory,TEMP,record);
    await checkedGuard(guard,base);
    await provider.recheckOwner(); // final same-session/owner check after async maintenance guard
    require(privateRead(directory,RECEIPT).raw.equals(encode(begun))&&sha(privateRead(directory,TEMP).raw)===stageSha);
    // No await between exact predecessor/stage checks and final commit.
    renameSync(join(directory,TEMP),join(directory,RECEIPT));syncDir(directory);
    require(sha(privateRead(directory,RECEIPT).raw)===stageSha);
    // Never return client identifiers, secret, cookie or grant.
    return Object.freeze({prepared:true,receiptSha256:stageSha,canonicalActive:false});
  }catch{throw Error(DENIED);}
}
export async function prepareCanonicalActivationProposal({database,config,ownerAuth,ownerOnly,guard,headers,directory,reviewedReceiptSha256,ownerApprovedActivationProposal}){
  try{
    require(ownerApprovedActivationProposal===true&&digest(reviewedReceiptSha256));
    const base=await checkedGuard(guard);privateDirectory(directory);protectedOffConfig(config);
    const ownerProof=await currentOwnerProof({ownerAuth,ownerOnly,headers});
    require(!existsSync(join(directory,TEMP))&&!existsSync(join(directory,PLAN)));
    const receipt=privateRead(directory,RECEIPT);require(sha(receipt.raw)===reviewedReceiptSha256);
    const value=receipt.value;const record=preparedRecord(value,base,sha(ownerProof.owner),config);
    const provider=await createPrivateProvider({database,config,ownerOnly,guard,ownerProof,expected:base,mode:'readback',existingId:record.clientId});
    await provider.verify(record.clientId,record.clientSecret);
    await checkedGuard(guard,base);
    await provider.recheckOwner(); // fresh owner and same session after final async guard
    // Proposal only, not the actual backing settings. A separate reviewed
    // fixed atomic operator transaction must verify the provider, fresh OFF
    // preimage, durable consent topology and rollback before approval/apply.
    // Keep the generated client id/secret in the one protected receipt only;
    // the operator resolves these exact two fixed fields machine-locally
    // from the exact digest-bound receipt only during authorized activation.
    const plan={profile:CANONICAL_INTROSPECTOR_PROFILE,phase:'proposal-not-active',authorizedForLiveActivation:false,
      protectedConfigSha256:base,reviewedReceiptSha256,additions:{
      canonicalMcpEnabled:true,canonicalChatgptCimdEnabled:true,canonicalMcpClientId:CHATGPT_CIMD_ID,
      canonicalMcpRedirectURI:CHATGPT_CIMD_REDIRECT},privateAdditionsFromReceipt:{
      receipt:RECEIPT,fields:{canonicalCimdIntrospectionClientId:'clientId',canonicalCimdIntrospectionClientSecret:'clientSecret'}}};
    require(sha(privateRead(directory,RECEIPT).raw)===reviewedReceiptSha256);
    // No await between exact private receipt recheck and final proposal write.
    const planSha256=privateWrite(directory,PLAN,plan);
    return Object.freeze({proposalPrepared:true,proposalSha256:planSha256,canonicalActive:false,authorizedForLiveActivation:false});
  }catch{throw Error(DENIED);}
}
