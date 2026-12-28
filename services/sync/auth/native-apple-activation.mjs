// Native Apple activation wrapper: no public administrative endpoint; legacy OAuth unchanged.
import {readFileSync,openSync,closeSync,fstatSync,lstatSync,constants} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {createNativeAppleComposition} from './native-apple-composition.mjs';
import {APPLE_ISSUER} from './native-apple-policy.mjs';
const TEAM='3H3FXM3VSF';
const STORAGE_DIR='/var/lib/waypoint-auth/native-apple';
const DB=STORAGE_DIR+'/state.sqlite';
const APPROVAL_DIR='/etc/waypoint-native-approval';
const APPROVAL=APPROVAL_DIR+'/confirmed-request.json';
const V2='/api/native/apple/v2/';
const PATHS=new Set(['challenge','exchange','refresh','revoke'].map(x=>V2+x));
const limits=Object.freeze({WAYPOINT_APPLE_SIGN_IN_P8:16384,WAYPOINT_APPLE_SIGN_IN_KEY_ID:64,WAYPOINT_NATIVE_STORAGE_KEY:64});
const now=()=>Math.floor(Date.now()/1000);
function unavailable(){throw Error('Native Apple activation unavailable');}
const opaque=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{43,128}$/.test(x);
function sameMode(st,uid,gid,mode){return st.uid===uid&&st.gid===gid&&(st.mode&0o7777)===mode;}
function validTime(t){return Number.isSafeInteger(t)&&t>0;}
export function validateApprovalMarker(value,t){
 if(!value||Object.getPrototypeOf(value)!==Object.prototype||Object.keys(value).sort().join(',')!=='expiresAt,requestId'||!opaque(value.requestId)||!validTime(t)||!validTime(value.expiresAt)||value.expiresAt<=t||value.expiresAt>t+600)return null;
 return Object.freeze({requestId:value.requestId,expiresAt:value.expiresAt});
}
// Only the already-authorized local operator can write this root-owned read-only marker.
// No HTTP-supplied data, user/cookie context, or client headers are owner authority.
function readLocalApproval(){
 let fd;
 try{
  const dir=lstatSync(APPROVAL_DIR);
  if(!dir.isDirectory()||!sameMode(dir,0,process.getgid(),0o750))return null;
  fd=openSync(APPROVAL,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
  const st=fstatSync(fd);
  if(!st.isFile()||!sameMode(st,0,process.getgid(),0o640)||st.nlink!==1||st.size<1||st.size>512)return null;
  return JSON.parse(readFileSync(fd,'utf8'));
 }catch{return null;}finally{if(fd!==undefined)closeSync(fd);}
}
// Sealed in-process authority is usable only for the currently verified, exact, unexpired
// root marker AND existing owner relation. No inspection/disable/revoke/admin authority.
export function createLocalOwnerApproval({ownerSubject,verifyOwnerActive,readMarker=readLocalApproval,clock=now}){
 if(typeof ownerSubject!=='string'||!ownerSubject||typeof verifyOwnerActive!=='function'||typeof readMarker!=='function')unavailable();
 const authority=Symbol('local-user-confirmed-request');
 const eligible=()=>validateApprovalMarker(readMarker(),clock());
 async function authorizeOwnerApproval(proof,details){
  try{
   if(proof!==authority||details?.ownerSubject!==ownerSubject||details.action!=='approve-link')return false;
   const marker=eligible();
   if(!marker||details.requestId!==marker.requestId||await verifyOwnerActive(ownerSubject)!==true)return false;
   // Re-read after asynchronous owner validation; never authorize a replaced/expired marker.
   const confirmed=eligible();
   return confirmed?.requestId===marker.requestId&&confirmed.expiresAt===marker.expiresAt;
  }catch{return false;}
 }
 async function applyConfirmedRequest(adapters){
  try{
   const marker=eligible();if(!marker)return false;
   return await adapters.approvePendingOwnerLink(marker.requestId,authority)===true;
  }catch{return false;}
 }
 return Object.freeze({authorizeOwnerApproval,applyConfirmedRequest});
}
// Only exact, fixed Apple HTTPS endpoints; no request-chosen host, proxy, headers, or redirects.
export function createRestrictedAppleTransport(fetcher=globalThis.fetch){
 if(typeof fetcher!=='function')unavailable();
 return async(url,init)=>{
  if(![APPLE_ISSUER+'/auth/token',APPLE_ISSUER+'/auth/revoke'].includes(url)||init?.method!=='POST'||init.redirect!=='error'||typeof init.body!=='string'||init.body.length>32768)unavailable();
  return fetcher(url,{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded','accept':'application/json'},body:init.body,redirect:'error',cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(10000)});
 };
}
function openNativeDatabase(){
 const dir=lstatSync(STORAGE_DIR),uid=process.getuid(),gid=process.getgid();
 if(!dir.isDirectory()||!sameMode(dir,uid,gid,0o700))unavailable();
 let fd;
 try{fd=openSync(DB,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);}
 catch(e){if(e?.code!=='EEXIST')unavailable();}
 finally{if(fd!==undefined)closeSync(fd);}
 const st=lstatSync(DB);
 if(!st.isFile()||!sameMode(st,uid,gid,0o600)||st.nlink!==1)unavailable();
 const database=new DatabaseSync(DB);
 try{database.exec('PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON; PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL; PRAGMA trusted_schema=OFF;');}
 catch{database.close();unavailable();}
 return database;
}
const unavailableRoute=()=>new Response(null,{status:404,headers:{'cache-control':'private, no-store','x-content-type-options':'nosniff'}});
// Dependency injection exists only for fictional source tests; production service supplies its
// existing issuer and service-manager credential reader, not environment/HTTP flags.
export async function createActivatedNativeApple({issuer,readCredential,openDatabase=openNativeDatabase,readMarker=readLocalApproval,transport=createRestrictedAppleTransport(),keys,clock=now}={}){
 let database;
 try{
  if(typeof issuer?.resolveOwnerSubject!=='function'||typeof issuer.ownerOnly!=='function'||typeof readCredential!=='function')unavailable();
  const owner=await issuer.resolveOwnerSubject();
  const verifyOwnerActive=async subject=>{try{return subject===owner&&await issuer.ownerOnly(subject)===true;}catch{return false;}};
  if(typeof owner!=='string'||!owner||await verifyOwnerActive(owner)!==true)unavailable();
  const gate=createLocalOwnerApproval({ownerSubject:owner,verifyOwnerActive,readMarker,clock});
  const readProtected=async name=>{if(!Object.hasOwn(limits,name))unavailable();const value=readCredential(name,limits[name]);if(typeof value!=='string')unavailable();return value.trimEnd();};
  // Native-only DB, separate from existing GitHub OAuth database and schema.
  database=openDatabase();
  const composition=await createNativeAppleComposition({enabled:true,renewalEnabled:true,database,ownerSubject:owner,teamId:TEAM,readProtected,authorizeOwnerApproval:gate.authorizeOwnerApproval,verifyOwnerActive,transport,keys,clock});
  return Object.freeze({available:true,verifyNativeSession:composition.verifyNativeSession,close:()=>database.close(),route:async(request,context)=>{
    if(!PATHS.has(context?.rawPath))return unavailableRoute();
    // Owner can submit the explicit root marker after the first verified Apple sign-in
    // attempt, then retry normally. Applying a marker does not grant a resource token;
    // the reviewed atomic store still requires the matching Apple subject on a fresh exchange.
    if(context.rawPath===V2+'exchange'&&request.method==='POST')await gate.applyConfirmedRequest(composition.adapters);
    return composition.route(request,context);
  }});
 }catch{
  try{database?.close();}catch{}
  // Existing OAuth/MCP/legacy widget service remains available if ONLY native activation fails.
  return Object.freeze({available:false,verifyNativeSession:async()=>null,close:()=>{},route:unavailableRoute});
 }
}
