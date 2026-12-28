// Parked owner-browser composition. Not imported by the auth service, HTTP
// adapter, legacy runtime or SDK. No registration, credential-file loading,
// socket creation, provider calls, capture or bearer authorization here.
import {timingSafeEqual} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {createMemoryRecentOwnerGateway, SCOPE, PREFIX, ORIGIN} from './browser_gateway.mjs';
import {createMemoryRecentOwnerPage} from './owner_page.mjs';
import {createRecentBridge} from '../transport/bridge.mjs';

const DIRECTORY='/run/mem0-recent';
const PAGE='/auth/integrations/memory/recent';
const PAGES=new Set([PAGE,PAGE+'/browser.js']);
const ACTIONS=new Set(['status','proposal','approve','read','disconnect'].map(x=>PREFIX+x));
const HEADERS={'cache-control':'private, no-store','referrer-policy':'no-referrer',
 'x-content-type-options':'nosniff','x-frame-options':'DENY',
 'content-security-policy':"default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const notFound=()=>new Response(null,{status:404,headers:HEADERS});
const disabled=()=>Object.freeze({available:false,route:notFound,close:async()=>{}});
const exact=(v,keys)=>v!==null&&typeof v==='object'&&Object.getPrototypeOf(v)===Object.prototype&&
 Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const opaque=x=>typeof x==='string'&&/^[-A-Za-z0-9_.:]{1,128}$/.test(x);
const id=x=>Number.isSafeInteger(x)&&x>0;
const key=x=>Buffer.isBuffer(x)&&x.length===32;
const one=(values,value)=>Array.isArray(values)&&values.length===1&&values[0]===value;
const MAX_READY_MS=30000, MAX_PROBE_MS=3000;
const OWNER_FIELDS=['schemaVersion','mode','scope','bindingRef','accountRef'];
const BRIDGE_FIELDS=['directory','providerUid','bridgeGid','authUid','authGid','accountRef','bindingRef'];
const LIFE_FIELDS=['providerReleaseRef','authReleaseRef','providerLifecycleRef','authLifecycleRef'];
const READINESS_FIELDS=['schemaVersion','mode','scope','directory','controlSocket','readSocket',
 'providerUid','providerGid','bridgeGid','authUid','authGid','accountRef','bindingRef',
 'ownerMappingVerified','dedicatedLifecycleVerified','observedAtMs',...LIFE_FIELDS];
// Only detached own enumerable data properties of the exact expected shape.
function detached(v,keys){
 if(!exact(v,keys)||Reflect.ownKeys(v).length!==keys.length)return null;
 const descriptors=Object.getOwnPropertyDescriptors(v);
 if(!keys.every(k=>descriptors[k]?.enumerable===true&&Object.hasOwn(descriptors[k],'value')))return null;
 return Object.freeze(Object.fromEntries(keys.map(k=>[k,descriptors[k].value])));
}

function validOwnerPolicy(p){
 return exact(p,OWNER_FIELDS)&&p.schemaVersion===1&&
  p.mode==='owner-recent-readonly-v1'&&p.scope===SCOPE&&opaque(p.bindingRef)&&opaque(p.accountRef);
}
function validBridgePolicy(p,owner){
 return exact(p,BRIDGE_FIELDS)&&
  p.directory===DIRECTORY&&p.accountRef===owner.accountRef&&p.bindingRef===owner.bindingRef&&
  [p.providerUid,p.bridgeGid,p.authUid,p.authGid].every(id)&&p.providerUid!==p.authUid&&p.bridgeGid!==p.authGid&&
  typeof process.geteuid==='function'&&typeof process.getegid==='function'&&
  process.geteuid()===p.authUid&&process.getegid()===p.authGid;
}

// This is a contract for a separately reviewed service-manager readiness
// verifier, NOT an implemented host probe and NOT a boolean supplied by HTTP
// or stored client state. The verified mapping, actual dedicated peer/group,
// both listener identities, lifecycle and current release must be established
// independently without reading memory. An absent, failed, stale or
// mismatched result cannot make either the page or API available.
function validReadiness(r,p,lifecycle,now){
 return exact(r,READINESS_FIELDS)&&LIFE_FIELDS.every(k=>r[k]===lifecycle[k])&&
  r.schemaVersion===1&&r.mode==='owner-recent-readonly-v1'&&r.scope===SCOPE&&r.directory===DIRECTORY&&
  r.controlSocket===DIRECTORY+'/recent-control.sock'&&r.readSocket===DIRECTORY+'/recent-read.sock'&&
  r.providerUid===p.providerUid&&id(r.providerGid)&&r.providerGid!==p.bridgeGid&&r.providerGid!==p.authGid&&
  r.bridgeGid===p.bridgeGid&&r.authUid===p.authUid&&r.authGid===p.authGid&&
  r.accountRef===p.accountRef&&r.bindingRef===p.bindingRef&&
  r.ownerMappingVerified===true&&r.dedicatedLifecycleVerified===true&&
  id(r.observedAtMs)&&Number.isFinite(now)&&now>0&&r.observedAtMs<=now&&now-r.observedAtMs<MAX_READY_MS;
}

/**
 * Future caller: only the authenticated owner authority, under separately
 * reviewed original protected service-manager configuration (not merged
 * enrollment/client state), with a verified dedicated read/control binding.
 * No production readiness verifier or credentials are supplied by this slice.
 * No request can enable it. No provider call on composition, page GET, status
 * or proposal; approve/revoke are separate existing metadata-only controls,
 * read is the existing explicitly consented short-lived action. `available`
 * means that the injected reviewed readiness gate passed, not a live read.
 */
export async function createActivatedMemoryRecent(options={}){
 if(options?.approved!==true||options.enrollmentEnabled!==false)return disabled();
 let bridge,gateway,closing,timer,signal;
 let closed=false,accepting=true;
 function stop(){
  closed=true;accepting=false;clearTimeout(timer);
  signal?.removeEventListener('abort',invalidate);
  // On invalid evidence, never send a revoke to an unverified listener.
  // Wipe bridge keys first; existing short provider lease expires independently.
  bridge?.close();
 }
 function invalidate(){
  stop();
  if(!closing)closing=Promise.resolve().then(()=>gateway?.close()).catch(()=>{});
  return false;
 }
 try{
  const {policy,bridgePolicy,lifecyclePolicy,lifecycleSignal,issuer,verifyBridgeReadiness,controlKey,readKey,clock=Date.now}=options;
  const ownerPolicy=detached(policy,OWNER_FIELDS),binding=detached(bridgePolicy,BRIDGE_FIELDS);
  if(!validOwnerPolicy(ownerPolicy)||!validBridgePolicy(binding,ownerPolicy)||
     typeof verifyBridgeReadiness!=='function'||typeof clock!=='function'||
     typeof issuer?.auth?.api?.getSession!=='function'||typeof issuer.ownerOnly!=='function'||
     typeof issuer.resolveOwnerSubject!=='function'||!key(controlKey)||!key(readKey)||timingSafeEqual(controlKey,readKey))return disabled();
  const lifecycle=detached(lifecyclePolicy,LIFE_FIELDS);
  if(!lifecycle||!LIFE_FIELDS.every(k=>opaque(lifecycle[k]))||
     !(lifecycleSignal instanceof AbortSignal)||lifecycleSignal.aborted)return disabled();
  // This trusted signal is independent of the request and must be aborted by
  // service-manager lifecycle/release/ownership invalidation. No caller here
  // can set up or simulate that infrastructure. A fresh typed receipt also
  // bounds availability if lifecycle notifications are delayed or absent.
  signal=lifecycleSignal;signal.addEventListener('abort',invalidate,{once:true});
  let ready=null,refreshing,wallHighWater=0;
  function now(){
   const wall=clock(),mono=performance.now();
   if(!id(wall)||!Number.isFinite(mono)||wall<wallHighWater)return null;
   wallHighWater=wall;return {wall,mono};
  }
  function guard(){
   if(closed)return false;
   try{
    const t=now();
    if(signal.aborted||!t||!ready||!validBridgePolicy(binding,ownerPolicy)||
       !validReadiness(ready.value,binding,lifecycle,t.wall)||t.mono>=ready.monoExpiry)return invalidate();
    return true;
   }catch{return invalidate();}
  }
  function arm(t){
   clearTimeout(timer);
   const remaining=Math.min(ready.value.observedAtMs+MAX_READY_MS-t.wall,ready.monoExpiry-t.mono);
   // Local one-shot expiry only: no polling, owner lookup or socket operation.
   timer=setTimeout(invalidate,Math.max(0,remaining));timer.unref?.();
  }
  async function probe(){
   const deadline=AbortSignal.any([signal,AbortSignal.timeout(MAX_PROBE_MS)]);
   if(deadline.aborted||closed)return null;
   let aborted;
   const expiry=new Promise(resolve=>{aborted=()=>resolve(null);deadline.addEventListener('abort',aborted,{once:true});});
   try{return await Promise.race([verifyBridgeReadiness(binding,lifecycle,deadline),expiry]);}
   finally{deadline.removeEventListener('abort',aborted);}
  }
  async function observe(initial=false){
   if(closed||signal.aborted||(!initial&&!guard()))return false;
   try{
    // Require a fresh detached metadata-only receipt before any owner lookup.
    // In-flight invalidation or past evidence expiry cannot be resurrected.
    const value=detached(await probe(),READINESS_FIELDS);
    if(closed||signal.aborted||(!initial&&!guard()))return invalidate();
    const t=now();
    if(!t||!validReadiness(value,binding,lifecycle,t.wall)||
       (ready&&value.observedAtMs<ready.value.observedAtMs))return invalidate();
    const expiry=t.mono+(value.observedAtMs+MAX_READY_MS-t.wall);
    ready=Object.freeze({value,monoExpiry:ready&&value.observedAtMs===ready.value.observedAtMs?
      Math.min(ready.monoExpiry,expiry):expiry});
    arm(t);return guard();
   }catch{return invalidate();}
  }
  async function refresh(){
   if(!refreshing)refreshing=observe().finally(()=>{refreshing=null;});
   return refreshing;
  }
  if(!await observe(true))return disabled();
  // Recheck the same detached receipt before each awaited owner operation and
  // again before constructing the bridge. Invalid/null/stale metadata invokes
  // no owner dependency. An ownership mismatch is terminal for this instance.
  if(!guard()||await issuer.resolveOwnerSubject()!==ownerPolicy.accountRef||!guard()||
     await issuer.ownerOnly(ownerPolicy.accountRef)!==true||!guard()){
   invalidate();return disabled();
  }
  bridge=createRecentBridge({approved:true,policy:binding,controlKey,readKey,clock});
  if(bridge.available!==true||!guard()){invalidate();return disabled();}
  // Guard every actual owner/socket callback as well as the outer API boundary.
  // Readiness may expire or be invalidated during awaited gateway work; deny
  // the response and start no new owner/socket operation after that boundary.
  const ownerCall=async(fn,args,denied)=>{
   if(!accepting||!guard())return denied;
   const result=await fn(...args);return accepting&&guard()?result:denied;
  };
  const guardedIssuer={auth:{api:{getSession:(...args)=>ownerCall(issuer.auth.api.getSession.bind(issuer.auth.api),args,null)}},
   resolveOwnerSubject:async()=>{
    const owner=await ownerCall(issuer.resolveOwnerSubject.bind(issuer),[],null);
    if(owner!==ownerPolicy.accountRef){invalidate();return null;}return owner;
   },
   ownerOnly:async owner=>{
    if(owner!==ownerPolicy.accountRef)return false;
    const allowed=await ownerCall(issuer.ownerOnly.bind(issuer),[owner],false);
    if(allowed!==true)return invalidate();return true;
   }};
  const unavailable=()=>({status:'unavailable'});
  const control=Object.freeze({
   approve:async grant=>{
    if(!accepting||!guard())return false;
    const approved=await bridge.control.approve(grant);return accepting&&guard()&&approved===true;
   },
   revoke:async grant=>{
    // Also permit explicit orderly shutdown revocation, only while evidence
    // still passes. Invalid shutdown has already destroyed the bridge keys.
    if(!guard())return false;
    const revoked=await bridge.control.revoke(grant);return guard()&&revoked===true;
   }});
  const read=async grant=>{
   if(!accepting||!guard())return unavailable();
   const result=await bridge.read(grant);return accepting&&guard()?result:unavailable();
  };
  gateway=createMemoryRecentOwnerGateway({enabled:true,policy:ownerPolicy,issuer:guardedIssuer,control,read,clock});
  const page=createMemoryRecentOwnerPage({enabled:true});
  return Object.freeze({get available(){return accepting&&guard();},
   route:async(request,ctx={})=>{
    if(!accepting||!guard())return notFound();
    try{
     const url=new URL(request.url),path=ctx.rawPath;
     if(url.origin!==ORIGIN||url.pathname!==path||url.search||url.hash||
        !Array.isArray(ctx.authorizationValues)||ctx.authorizationValues.length!==0||request.headers.has('authorization'))return notFound();
     // Static page/script is free of owner identifiers, state or memory.
     // No metadata renewal, owner lookup, provider or grant on page mount.
     if(PAGES.has(path))return request.method==='GET'?page(request,ctx):notFound();
     if(!ACTIONS.has(path)||request.method!=='POST')return notFound();
     // Reject obvious invalid/ambiguous action headers before renewal. The
     // existing gateway still performs every original strict validation.
     const action=path.slice(PREFIX.length),cookie=request.headers.get('cookie');
     if(!one(ctx.originValues,ORIGIN)||request.headers.get('origin')!==ORIGIN||
        !one(ctx.contentTypes,'application/json')||request.headers.get('content-type')!=='application/json'||
        !one(ctx.intentValues,action)||request.headers.get('x-waypoint-memory-action')!==action||
        !cookie||cookie.length>8192||!one(ctx.cookieValues,cookie)||
        (request.headers.has('sec-fetch-site')&&request.headers.get('sec-fetch-site')!=='same-origin'))return notFound();
     if(!await refresh()||!accepting||!guard())return notFound();
     const response=await gateway.route(request,ctx);
     return accepting&&guard()?response:notFound();
    }catch{return notFound();}
   },
   close:()=>{
    if(!closing){
     accepting=false;
     // Normal close attempts the existing ephemeral revoke only while the
     // verified channel is still current. Invalidation closes it immediately;
     // no failed or skipped revoke is asserted successful.
     closing=Promise.resolve().then(()=>gateway.close()).finally(stop);
    }
    return closing;
   }});
 }catch{invalidate();return disabled();}
}
