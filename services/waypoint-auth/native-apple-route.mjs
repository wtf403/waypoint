// Native-only, explicitly disabled until all verified persistent adapters are provisioned.
// This module never accepts GitHub/MCP credentials, forwards a request to Apple by itself,
// or obtains identity or owner authority from a user-controlled header/body.
import {createAppleVerifier,createNativeAppleChallenge,createNativeAppleExchange,NATIVE_SCOPE} from './native-apple-policy.mjs';
const ORIGIN='https://waypoint.403.wtf';
const CHALLENGE='/api/native/apple/challenge',EXCHANGE='/api/native/apple/exchange';
const V2='/api/native/apple/v2/',C2=V2+'challenge',E2=V2+'exchange',REFRESH=V2+'refresh',REVOKE=V2+'revoke';
const COOKIE='__Host-waypoint-native';
const base={'cache-control':'private, no-store','x-content-type-options':'nosniff'};
const empty=(status,extra={})=>new Response(null,{status,headers:{...base,...extra}});
const json=(value,headers={},status=200)=>Response.json(value,{status,headers:{...base,...headers}});
const permittedCookie=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{43,128}$/.test(x);
const record=x=>x!==null&&typeof x==='object'&&[Object.prototype,null].includes(Object.getPrototypeOf(x));
function readCookie(values){
 if(!Array.isArray(values)||values.length>1)throw Error('invalid pre-auth context');
 if(!values.length)return null;
 const m=new RegExp('^'+COOKIE+'=([A-Za-z0-9_-]{43,128})$').exec(String(values[0]).trim());
 if(!m)throw Error('invalid pre-auth context');
 return m[1];
}
function cookie(value,age=300){if(!permittedCookie(value))throw Error('invalid pre-auth cookie');return `${COOKIE}=${value}; Path=/; Max-Age=${age}; Secure; HttpOnly; SameSite=Strict`;}
const clearCookie=`${COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict`;
const deny=(status=401,clear=false)=>empty(status,clear?{'set-cookie':clearCookie}:{});
export function createNativeAppleRoute({enabled=false,renewalEnabled=false,audience,keys,adapters,clock=()=>Math.floor(Date.now()/1000)}={}) {
 // Absolute disabled behavior. Importing the module only does not provision or connect anything.
 if(enabled!==true)return async()=>empty(404);
 const required=['beginContext','resolveContext','admitPreAuth','insertChallenge','loadChallenge','consumeChallenge','exchangeAndStage','commitOwnerBindingAndSession','abortStage'];
 if(typeof keys!=='function'||!record(adapters)||required.some(k=>typeof adapters[k]!=='function'))throw Error('native Apple adapters not provisioned');
 const verifier=createAppleVerifier({audience,keys,clock});
 const challenge=createNativeAppleChallenge({audience,clock,admitPreAuth:adapters.admitPreAuth,insertChallenge:adapters.insertChallenge});
 const makeExchange=renewable=>createNativeAppleExchange({audience,clock,renewable,verify:verifier,loadChallenge:adapters.loadChallenge,consumeChallenge:adapters.consumeChallenge,
   exchangeAndStage:adapters.exchangeAndStage,commitOwnerBindingAndSession:adapters.commitOwnerBindingAndSession,abortStage:adapters.abortStage});
 const exchange=makeExchange(false),exchangeV2=renewalEnabled===true?makeExchange(true):null;
 if(renewalEnabled===true&&['rotateNativeRefresh','revokeNativeRefresh'].some(k=>typeof adapters[k]!=='function'))throw Error('renewal adapters not provisioned');
 return async(request,{rawPath,authorizationValues,cookieValues,contentTypes}={})=>{
  const u=new URL(request.url);
  if(request.url!==ORIGIN+rawPath||u.origin!==ORIGIN||u.pathname!==rawPath||u.search||u.hash||![CHALLENGE,EXCHANGE,...(renewalEnabled===true?[C2,E2,REFRESH,REVOKE]:[])].includes(rawPath))return empty(404);
  if(request.method!=='POST')return empty(405,{allow:'POST'});
  // Native UI uses its own ephemeral cookie session; refuse ambient bearer and cross-site context.
  // The trusted HTTP adapter supplies raw header cardinality, not a collapsed user-controlled list.
  if(!Array.isArray(authorizationValues)||authorizationValues.length!==0||
     !Array.isArray(contentTypes)||contentTypes.length!==1||!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(contentTypes[0])||
     ![null,ORIGIN].includes(request.headers.get('origin'))||![null,'same-origin','none'].includes(request.headers.get('sec-fetch-site')))return empty(400);
  let body,priorCookie;
  try{
   priorCookie=readCookie(cookieValues);const t=await request.text();
   if(Buffer.byteLength(t,'utf8')>16384)return empty(400);
   body=JSON.parse(t);if(!record(body))return empty(400);
  }catch{return empty(400);}
  if(rawPath===REFRESH||rawPath===REVOKE){
   if(priorCookie||Object.keys(body).join(',')!=='refreshToken'||typeof body.refreshToken!=='string'||!/^wpr_[A-Za-z0-9_-]{43}$/.test(body.refreshToken))return empty(400);
   try{if(rawPath===REVOKE)return await adapters.revokeNativeRefresh(body.refreshToken)?empty(204):deny();
    const rotated=await adapters.rotateNativeRefresh(body.refreshToken);return rotated?json(rotated):deny();}catch{return deny();}
  }
  const renewable=rawPath===C2||rawPath===E2;
  if(rawPath===CHALLENGE||rawPath===C2){
   if(Object.keys(body).length!==0)return empty(400);
   try{
    // beginContext performs rate limiting, stores a new server-side context, and returns a fresh
    // unpredictable cookie value bound to it. This context does NOT prove owner identity.
    const p=await adapters.beginContext({priorCookie,renewable});
    if(!record(p)||!p.context||!permittedCookie(p.cookieValue)||p.cookieValue===priorCookie)return deny();
    const result=await challenge(p.context);return json(result,{'set-cookie':cookie(p.cookieValue)});
   }catch{return deny();}
  }
  if(!priorCookie)return deny(401,true);
  if(Object.keys(body).sort().join(',')!=='authorizationCode,challengeId,identityToken,state,user')return deny(400,true);
  try{
   // resolveContext must check the opaque cookie against an unexpired persistent pre-auth session.
   const context=await adapters.resolveContext({cookieValue:priorCookie,renewable});if(!context)return deny(401,true);
   const result=await (renewable?exchangeV2:exchange)(body,context);
   if(renewable&&result?.error==='owner_link_required')return json(result,{'set-cookie':clearCookie},409);
   if(result.scope!==NATIVE_SCOPE)return deny(401,true);
   return json(result,{'set-cookie':clearCookie});
  }catch{return deny(401,true);}
 };
}
