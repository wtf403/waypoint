// Parked first-party owner-selected Goals read seam; no route registration,
// storage access, provider client, bearer scope or credential provisioning.
import {randomBytes} from 'node:crypto';
import {performance} from 'node:perf_hooks';

const ORIGIN='https://waypoint.403.wtf',PREFIX='/api/integrations/goals/';
const SCOPE='goals.read',AUDIENCE='waypoint-goals-private-v1';
const MODE='owner-selected-readonly-v1',MAX_BYTES=240*1024;
const ACTIONS=Object.freeze({'read-goals':'goals','read-life-areas':'life-areas'});
const POLICY=['schemaVersion','mode','scope','audience','ownerRef','ownerReadApprovalRef','storageBindingRef','receiverReleaseRef','receiverLifecycleRef'];
const RECEIPT=[...POLICY,'ownerMappingVerified','ownerReadApprovalVerified','readOnlyViewVerified','dedicatedPeerVerified','observedAtMs'];
const AREAS=['health','mind','career','money','learning','partner','family','friends','home','rest','community','purpose'];
const HORIZONS=['near','year','multi-year'];
const HEADERS={'cache-control':'private, no-store','referrer-policy':'no-referrer','x-content-type-options':'nosniff','x-frame-options':'DENY','content-security-policy':"default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const denied=()=>new Response(null,{status:404,headers:HEADERS});
const unavailable=view=>Response.json(view==='goals'?{status:'unavailable',view:'goals'}:{schemaVersion:1,kind:'waypoint.goals.life-areas',status:'unavailable'},{status:503,headers:HEADERS});
const one=(values,value)=>Array.isArray(values)&&values.length===1&&values[0]===value;
const exact=(v,keys)=>v!==null&&typeof v==='object'&&Object.getPrototypeOf(v)===Object.prototype&&Reflect.ownKeys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const opaque=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{8,128}$/.test(v);
const id=v=>Number.isSafeInteger(v)&&v>0&&v<=2**52-1;
const count=v=>Number.isSafeInteger(v)&&v>=0&&v<=120;
const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&!v.startsWith('0000-')&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const nullableDay=v=>v===null||day(v);
const label=(v,max)=>typeof v==='string'&&v.length<=max&&v.trim().length>0&&!/[\p{Cc}\p{Cs}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u.test(v);
function detached(v,keys){
 if(!exact(v,keys))return null;
 const ds=Object.getOwnPropertyDescriptors(v);
 if(!keys.every(k=>ds[k]?.enumerable===true&&Object.hasOwn(ds[k],'value')))return null;
 return Object.freeze(Object.fromEntries(keys.map(k=>[k,ds[k].value])));
}
function validPolicy(p){return p!==null&&p.schemaVersion===1&&p.mode===MODE&&p.scope===SCOPE&&p.audience===AUDIENCE&&
 ['ownerRef','ownerReadApprovalRef','storageBindingRef','receiverReleaseRef','receiverLifecycleRef'].every(k=>opaque(p[k]));}
function freshReceipt(r,p,now){return r!==null&&POLICY.every(k=>r[k]===p[k])&&r.ownerMappingVerified===true&&r.ownerReadApprovalVerified===true&&
 r.readOnlyViewVerified===true&&r.dedicatedPeerVerified===true&&Number.isSafeInteger(r.observedAtMs)&&r.observedAtMs>0&&r.observedAtMs<=now&&now-r.observedAtMs<30000;}
function safeRequest(req,ctx){
 const url=new URL(req.url),raw=ctx.rawPath,cookie=req.headers.get('cookie');
 if(url.origin!==ORIGIN||url.pathname!==raw||url.search||url.hash||req.method!=='POST'||typeof raw!=='string'||!raw.startsWith(PREFIX))return null;
 const action=raw.slice(PREFIX.length);
 if(!Object.hasOwn(ACTIONS,action)||!one(ctx.originValues,ORIGIN)||req.headers.get('origin')!==ORIGIN||
 !one(ctx.contentTypes,'application/json')||req.headers.get('content-type')!=='application/json'||!one(ctx.intentValues,action)||req.headers.get('x-waypoint-goals-action')!==action||
 !Array.isArray(ctx.authorizationValues)||ctx.authorizationValues.length!==0||req.headers.has('authorization')||
 !cookie||cookie.length>8192||/[\u0000-\u001f\u007f]/.test(cookie)||!one(ctx.cookieValues,cookie)||ctx.bodyBytes!==2||
 (req.headers.has('sec-fetch-site')&&req.headers.get('sec-fetch-site')!=='same-origin'))return null;
 return Object.freeze({action,view:ACTIONS[action],cookie});
}
// Existing goal/life-area schemas, only exact fields; don't expose owner/session,
// editing/confirmation metadata, raw store rows or extra upstream properties.
function milestone(v){return exact(v,['id','title','completionCriterion','done','dueDate'])&&id(v.id)&&label(v.title,120)&&label(v.completionCriterion,160)&&typeof v.done==='boolean'&&nullableDay(v.dueDate);}
function goal(v){
 if(!exact(v,['id','title','status','targetDate','milestones'])||!id(v.id)||!label(v.title,160)||v.status!=='active'||!nullableDay(v.targetDate))return false;
 const m=v.milestones;
 if(!exact(m,['done','total','percent','items','nextId','canComplete'])||!count(m.done)||!count(m.total)||m.done>m.total||
 m.percent!==(m.total?Math.floor(100*m.done/m.total):0)||m.canComplete!==false||!Array.isArray(m.items)||m.items.length!==Math.min(30,m.total)||!m.items.every(milestone)||new Set(m.items.map(x=>x.id)).size!==m.items.length)return false;
 const pending=m.items.filter(x=>!x.done),allPending=m.total-m.done;
 return pending.length===Math.min(allPending,30)&&m.items.every((x,i)=>x.done===(i>=pending.length))&&m.nextId===(pending[0]?.id??null);
}
function exactResult(v,view){
 if(view==='goals'){
  if(exact(v,['status','view'])&&v.view==='goals'&&['disconnected','unavailable'].includes(v.status))return true;
  return exact(v,['status','schemaVersion','view','day','timeZone','data'])&&v.status==='ready'&&v.schemaVersion===2&&v.view==='goals'&&day(v.day)&&
   typeof v.timeZone==='string'&&v.timeZone.length>0&&v.timeZone.length<=100&&!/[\p{Cc}\p{Cs}]/u.test(v.timeZone)&&exact(v.data,['items','truncated'])&&typeof v.data.truncated==='boolean'&&
   Array.isArray(v.data.items)&&v.data.items.length<=30&&v.data.items.every(goal)&&new Set(v.data.items.map(x=>x.id)).size===v.data.items.length;
 }
 if(exact(v,['schemaVersion','kind','status'])&&v.schemaVersion===1&&v.kind==='waypoint.goals.life-areas'&&['disconnected','unavailable'].includes(v.status))return true;
 if(!exact(v,['schemaVersion','kind','status','review','plans'])||v.schemaVersion!==1||v.kind!=='waypoint.goals.life-areas'||v.status!=='ready'||!Array.isArray(v.plans)||v.plans.length>120)return false;
 const r=v.review;
 return (r===null||exact(r,['date','ratings'])&&day(r.date)&&exact(r.ratings,AREAS)&&Object.values(r.ratings).some(x=>x!==null)&&Object.values(r.ratings).every(x=>x===null||Number.isInteger(x)&&x>=1&&x<=10))&&
 v.plans.every(p=>exact(p,['goalId','areaId','horizon'])&&id(p.goalId)&&(p.areaId===null||AREAS.includes(p.areaId))&&(p.horizon===null||HORIZONS.includes(p.horizon)))&&new Set(v.plans.map(x=>x.goalId)).size===v.plans.length;
}
function decode(bytes,view){
 if(!Buffer.isBuffer(bytes)||bytes.length<1||bytes.length>MAX_BYTES)return null;
 const raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes),v=JSON.parse(raw);
 // Transport's verified receiver emits compact UTF-8 canonical JSON. Reject
 // duplicate/ambiguous fields and output extra keys rather than projecting them.
 return raw===JSON.stringify(v)&&exactResult(v,view)?v:null;
}
async function bounded(signal,ms,invoke){
 const deadline=AbortSignal.any([signal,AbortSignal.timeout(ms)]);
 if(deadline.aborted)return null;
 let aborted;const limit=new Promise(resolve=>{aborted=()=>resolve(null);deadline.addEventListener('abort',aborted,{once:true});});
 try{return await Promise.race([invoke(deadline),limit]);}finally{deadline.removeEventListener('abort',aborted);}
}
/** Only the future protected auth-service composition may call this. `receiver`
 * is a separately reviewed authenticated dedicated Goals read transport, NOT a
 * generic API, HTTP request or user-supplied callback. Actual verifier, storage
 * and transport are absent, so this cannot currently be activated. */
export function createGoalsOwnerReadGateway({enabled=false,enrollmentEnabled=true,policy,issuer,receiver,lifecycleSignal,clock=Date.now}={}){
 const off=()=>Object.freeze({configured:false,route:denied,close:()=>{}});
 if(enabled!==true||enrollmentEnabled!==false)return off();
 let fixed;
 try{fixed=detached(policy,POLICY);}catch{return off();}
 if(!validPolicy(fixed)||!(lifecycleSignal instanceof AbortSignal)||lifecycleSignal.aborted||typeof clock!=='function'||
 typeof issuer?.auth?.api?.getSession!=='function'||typeof issuer.resolveOwnerSubject!=='function'||typeof issuer.ownerOnly!=='function'||
 typeof receiver?.verifyReadiness!=='function'||typeof receiver.readSelected!=='function')return off();
 const shutdown=new AbortController(),signal=AbortSignal.any([lifecycleSignal,shutdown.signal]);
 let busy=false,wallHighWater=0;
 const now=()=>{const t=clock();if(!Number.isSafeInteger(t)||t<=0||t<wallHighWater){shutdown.abort();return 0;}wallHighWater=t;return t;};
 // Every deadline has separate immutable wall and monotonic bounds. A
 // stopped wall clock cannot extend a local wait or an admitted action.
 function remaining(wallLimit,monoLimit){
  const wall=now(),mono=performance.now();
  return signal.aborted||!wall||!Number.isFinite(mono)||!Number.isSafeInteger(wallLimit)||!Number.isFinite(monoLimit)?0:Math.max(0,Math.floor(Math.min(wallLimit-wall,monoLimit-mono)));
 }
 async function owner(cookie,guard,anchor){
  if(!guard())return null;
  const current=await issuer.auth.api.getSession({headers:new Headers({cookie}),query:{disableCookieCache:true,disableRefresh:true}});
  const ownerRef=current?.user?.id,record=current?.session,expiresAt=record?.expiresAt instanceof Date?record.expiresAt.getTime():Date.parse(record?.expiresAt);
  const wall=now(),mono=performance.now();
  if(!guard()||!wall||!Number.isFinite(mono)||ownerRef!==fixed.ownerRef||!opaque(record?.id)||record?.userId!==ownerRef||!Number.isSafeInteger(expiresAt)||expiresAt<=wall)return null;
  const monoExpiresAt=Math.min(mono+expiresAt-wall,anchor.mono+expiresAt-anchor.wall),sessionGuard=()=>guard()&&remaining(expiresAt,monoExpiresAt)>0;
  if(!sessionGuard()||await issuer.resolveOwnerSubject()!==ownerRef||!sessionGuard()||await issuer.ownerOnly(ownerRef)!==true||!sessionGuard())return null;
  return Object.freeze({ownerRef,sessionRef:record.id,expiresAt,monoExpiresAt});
 }
 return Object.freeze({get configured(){return !signal.aborted;}, // NOT evidence of live storage or authorization
  close:()=>shutdown.abort(),
  route:async(req,ctx={})=>{
   if(signal.aborted)return denied();
   let selected;try{selected=safeRequest(req,ctx);if(!selected||await req.text()!=='{}')return denied();}catch{return denied();}
   if(busy||signal.aborted)return unavailable(selected.view);
   busy=true;let admitted=false;
   try{
    const anchor=Object.freeze({wall:now(),mono:performance.now()});if(!anchor.wall||!Number.isFinite(anchor.mono))return denied();
    const r=detached(await bounded(signal,3000,deadline=>receiver.verifyReadiness(fixed,deadline)),RECEIPT),wall=now();
    if(signal.aborted||!wall||!freshReceipt(r,fixed,wall))return unavailable(selected.view);
    const start=performance.now(),expiry=r.observedAtMs+30000,monoExpiry=Math.min(start+expiry-wall,anchor.mono+expiry-anchor.wall);
    const guard=()=>remaining(expiry,monoExpiry)>0&&freshReceipt(r,fixed,now());
    const initialWait=Math.min(3000,remaining(expiry,monoExpiry));if(!initialWait||!guard())return denied();
    const first=await bounded(signal,initialWait,deadline=>owner(selected.cookie,()=>!deadline.aborted&&guard(),anchor));
    if(!first||!guard())return denied();
    // One exact explicit same-origin action per request. No caller-supplied
    // IDs, path, scope, authority boolean, token or selection proof. The
    // reviewed transport must bind this server-issued request to its verified
    // receiver and independently verify it before constructing Python context.
    const actionWall=now(),actionMono=performance.now();if(!actionWall||!Number.isFinite(actionMono)||!guard())return denied();
    const expiresAtMs=Math.min(expiry,first.expiresAt,actionWall+10000),actionMonoExpiry=Math.min(monoExpiry,first.monoExpiresAt,actionMono+10000,actionMono+expiresAtMs-actionWall);
    const actionRemaining=()=>guard()?remaining(expiresAtMs,actionMonoExpiry):0;
    if(!actionRemaining())return denied();
    const requestId=randomBytes(32).toString('base64url');
    const selection=Object.freeze({schemaVersion:1,mode:MODE,audience:AUDIENCE,scope:SCOPE,ownerRef:first.ownerRef,sessionRef:first.sessionRef,
      ownerReadApprovalRef:fixed.ownerReadApprovalRef,storageBindingRef:fixed.storageBindingRef,receiverReleaseRef:fixed.receiverReleaseRef,receiverLifecycleRef:fixed.receiverLifecycleRef,
      action:selected.action,requestId,expiresAtMs});
    const readWait=actionRemaining();if(!readWait)return denied();
    const result=detached(await bounded(signal,readWait,deadline=>{if(!actionRemaining()||deadline.aborted)return null;admitted=true;return receiver.readSelected(selection,deadline);}),['requestId','action','body']);
    // Exact independent response correlation; the transport must authenticate
    // the peer/response. An admitted but ambiguous call is never retried here.
    if(!actionRemaining()||result===null||result.requestId!==requestId||result.action!==selected.action){if(admitted)shutdown.abort();return unavailable(selected.view);}
    const value=decode(result.body,selected.view);if(!value){shutdown.abort();return unavailable(selected.view);}
    const finalWait=Math.min(3000,actionRemaining());if(!finalWait){shutdown.abort();return denied();}
    const current=await bounded(signal,finalWait,deadline=>owner(selected.cookie,()=>!deadline.aborted&&actionRemaining()>0,anchor));
    const finalGuard=()=>current&&current.ownerRef===first.ownerRef&&current.sessionRef===first.sessionRef&&actionRemaining()>0&&remaining(current.expiresAt,current.monoExpiresAt)>0;
    if(!finalGuard()){shutdown.abort();return denied();}
    const response=Response.json(value,{headers:HEADERS});
    // Never return a late result even if final owner verification or
    // response construction crossed the original action/session bound.
    if(!finalGuard()){shutdown.abort();return denied();}
    return response;
   }catch{if(admitted)shutdown.abort();return unavailable(selected.view);}
   finally{busy=false;}
  }});
}
