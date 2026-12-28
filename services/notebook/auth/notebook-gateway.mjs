// Source-only owner browser gateway. Default disabled; no service startup or
// protected credential handling occurs unless reviewed server composition enables it.
import {createHash} from 'node:crypto';
import {createNotebookAdapter} from '../integrations/notebook/adapter.mjs';
import {createNotebookGrantStore} from './notebook-grant-store.mjs';
const ORIGIN='https://waypoint.403.wtf';
const PREFIX='/api/integrations/notebook/';
const TOKEN='https://oauth2.googleapis.com/token';
const API='https://notebook.googleapis.com/v1';
const RESOURCE_ID='[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}';
const SAFE_GET=new RegExp('^/v1/notebooks/'+RESOURCE_ID+'(?:/sources\\?pageSize=50)?$');
const ROUTES=new Map([[PREFIX+'connect','connect'],[PREFIX+'oauth/callback','complete'],[PREFIX+'oauth/result','result'],[PREFIX+'list-candidates','listCandidates'],[PREFIX+'select','select'],[PREFIX+'read-selected','readSelected'],[PREFIX+'disconnect','disconnect']]);
const PROTECTED=new Set(['WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_ID','WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_SECRET']);
const HEADERS={'cache-control':'private, no-store','referrer-policy':'no-referrer','x-content-type-options':'nosniff','x-frame-options':'DENY','content-security-policy':"default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const plain=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const exact=(v,k)=>plain(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.hasOwn(v,x));
const str=(v,n)=>typeof v==='string'&&v.length>0&&v.length<=n&&!/[\u0000-\u001f\u007f]/.test(v);
const opaque=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{43}$/.test(v);
const fail=()=>{throw Error('Notebook request unavailable')};
const requireThat=x=>{if(!x)fail()};
const answer=(code,body)=>body===undefined?new Response(null,{status:code,headers:HEADERS}):Response.json(body,{status:code,headers:HEADERS});
const disabled=()=>answer(404);
const unavailable=()=>answer(503,{schemaVersion:1,status:'unavailable'});
const redirectResult=()=>new Response(null,{status:303,headers:{...HEADERS,location:PREFIX+'oauth/result'}});

// Existing issuer owner-only relation and current server-side session. Only the
// actual Cookie header is sent to Better Auth; no client identity or bearer is accepted.
export function createNotebookOwnerSession(issuer,clock=Date.now){
 requireThat(typeof issuer?.auth?.api?.getSession==='function'&&typeof issuer.ownerOnly==='function'&&typeof issuer.resolveOwnerSubject==='function');
 return async request=>{try{
   const cookie=request.headers.get('cookie');if(!str(cookie,8192))return null;
   const session=await issuer.auth.api.getSession({headers:new Headers({cookie}),query:{disableCookieCache:true,disableRefresh:true}});
   const user=session?.user?.id,record=session?.session,expires=record?.expiresAt instanceof Date?record.expiresAt.getTime():Date.parse(record?.expiresAt);
   if(!str(user,256)||record?.userId!==user||!str(record?.id,256)||!Number.isFinite(expires)||expires<=clock())return null;
   if(await issuer.resolveOwnerSubject()!==user||await issuer.ownerOnly(user)!==true)return null;
   return Object.freeze({ownerId:user,sessionId:record.id});
 }catch{return null;}};
}

// Defense in depth: only documented OAuth token POST and exact read-only Notebook
// GETs. No redirects, dynamic URL, client headers, cookies, proxy or request logs.
function transportFor({fetcher,lease,operationDeadline,clock}){
 return async (raw,init)=>{
   lease.assertActive();const remaining=operationDeadline-clock();requireThat(Number.isSafeInteger(remaining)&&remaining>0);
   const url=new URL(raw);requireThat(url.href===raw&&!url.username&&!url.password&&!url.hash&&url.protocol==='https:');
   let method,headers,body;
   if(raw===TOKEN){requireThat(init.method==='POST'&&init.body instanceof URLSearchParams&&init.body.toString().length<=32768);method='POST';headers={'content-type':'application/x-www-form-urlencoded','accept':'application/json'};body=init.body;}
   else {requireThat(url.origin===new URL(API).origin&&init.method==='GET'&&((url.pathname+url.search)==='/v1/notebooks?pageSize=50'||SAFE_GET.test(url.pathname+url.search)));const auth=new Headers(init.headers).get('authorization');requireThat(str(auth,8200)&&auth.startsWith('Bearer '));method='GET';headers={authorization:auth,accept:'application/json'};}
   const deadline=AbortSignal.timeout(Math.min(remaining,10000));const signal=init.signal?AbortSignal.any([init.signal,deadline]):deadline;
   const response=await fetcher(url.href,{method,headers,...(body?{body}:{}),signal,redirect:'error',cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer'});
   lease.assertActive();requireThat(clock()<operationDeadline);return response;
 };
}
function rawSingle(values,expected){return Array.isArray(values)&&values.length===1&&values[0]===expected;}
function safeBoundary(request,context,action){
 const url=new URL(request.url);if(url.origin!==ORIGIN||url.pathname!==context?.rawPath||!ROUTES.has(context.rawPath))return false;
 if(!Array.isArray(context.authorizationValues)||context.authorizationValues.length!==0||request.headers.has('authorization')||!Array.isArray(context.cookieValues)||context.cookieValues.length!==1||!str(context.cookieValues[0],8192)||request.headers.get('cookie')!==context.cookieValues[0])return false;
 if(action==='complete'||action==='result'){
   if(request.method!=='GET'||context.bodyPresent===true||context.contentTypes?.length)return false;
   if(action==='result'&&url.search)return false;
   if(action==='complete'&&(url.search.length>8192||!url.search||request.headers.get('sec-fetch-mode')&&request.headers.get('sec-fetch-mode')!=='navigate'||request.headers.get('sec-fetch-dest')&&request.headers.get('sec-fetch-dest')!=='document'))return false;
   return true;
 }
 // Same-origin custom intent header plus verified cookie session. Non-simple
 // JSON POST, no CORS permissive response, no implicit GET/poll/iframe collection.
 const site=request.headers.get('sec-fetch-site');
 return request.method==='POST'&&!url.search&&rawSingle(context.originValues,ORIGIN)&&request.headers.get('origin')===ORIGIN&&
   rawSingle(context.contentTypes,'application/json')&&request.headers.get('content-type')==='application/json'&&
   rawSingle(context.intentValues,action)&&request.headers.get('x-waypoint-notebook-action')===action&&(!site||site==='same-origin');
}
function callbackQuery(url){
 const allowed=new Set(['state','code','scope','authuser','prompt','hd','error','error_description','error_uri']);
 const params=url.searchParams,seen=new Set();for(const [k,v] of params){if(!allowed.has(k)||seen.has(k)||!str(v,4096))return null;seen.add(k)}
 const state=params.get('state'),code=params.get('code'),error=params.get('error');if(!opaque(state)||!!code===!!error||code&&!str(code,4096))return null;
 return {state,code,error:!!error}; // Never reflect provider error text or query fields.
}
function resultPage(connected){const msg=connected?'Your Notebook connection is available. Return to Waypoint.':'Notebook is not connected. Return to Waypoint to try again.';return new Response('<!doctype html><html lang="en"><meta charset="utf-8"><title>Waypoint Notebook</title><main><h1>Waypoint Notebook</h1><p>'+msg+'</p></main></html>',{status:200,headers:{...HEADERS,'content-type':'text/html; charset=utf-8'}});}

export function createNotebookGateway({enabled=false,dedicatedClientApproved=false,issuer,database,storageKey,readProtected,fetcher=globalThis.fetch,clock=Date.now,grantTtlMs}={}){
 // No DB initialization, provider transport, credential access or issuer call on disabled default.
 if(enabled!==true||dedicatedClientApproved!==true)return disabled;
 requireThat(typeof readProtected==='function'&&typeof fetcher==='function'&&typeof clock==='function');
 const ownerSession=createNotebookOwnerSession(issuer,clock),store=createNotebookGrantStore({database,storageKey,clock,grantTtlMs});
 return async function notebookRequest(request,context={}){
  let lease;const action=ROUTES.get(context.rawPath);
  try{
   if(!action)return disabled();if(!safeBoundary(request,context,action))return action==='complete'&&request.method==='GET'?redirectResult():answer(403);
   const first=await ownerSession(request);if(!first)return action==='complete'?redirectResult():answer(403);
   let payload; if(action==='complete'){payload=callbackQuery(new URL(request.url));if(!payload)return redirectResult();}else if(action!=='result'){
    // http-adapter provides an already-bounded request; defensive bound when
    // used directly as an isolated gateway fixture.
    const raw=await request.text();if(raw.length>12000)return answer(400);try{payload=JSON.parse(raw)}catch{return answer(400)};
    if(action==='select'?!exact(payload,['notebooks'])||!Array.isArray(payload.notebooks):!exact(payload,[]))return answer(400);
   }
   lease=store.acquire(first.ownerId,action);if(!lease)return action==='complete'?redirectResult():answer(409,{schemaVersion:1,status:'unavailable'});
   const ctx=Object.freeze({}),started=clock(),operationDeadline=Math.min(started+11000,lease.deadline-500);
   const verify=async(contextToken,requestedAction)=>{try{if(contextToken!==ctx||requestedAction!==action||clock()>=operationDeadline)return null;lease.assertActive();const next=await ownerSession(request);if(next?.ownerId!==first.ownerId||next.sessionId!==first.sessionId)return null;lease.assertActive();return next;}catch{return null;}};
   if(!(await verify(ctx,action)))return action==='complete'?redirectResult():answer(403);
   if(action==='result')return resultPage(!!(await lease.vault.get(first.ownerId)));
   if(action==='complete'&&payload.error){await lease.pendingStore.consume(createHash('sha256').update(payload.state).digest('base64url'),first.ownerId,first.sessionId,clock());return redirectResult();}
   const adapter=createNotebookAdapter({enabled:true,authorizeOwner:verify,pendingStore:lease.pendingStore,vault:lease.vault,
     readProtected:async name=>{if(!PROTECTED.has(name)||!await verify(ctx,action))return null;return readProtected(name);},
     transport:transportFor({fetcher,lease,operationDeadline,clock}),clock});
   if(action==='complete'){
    // Always clear the OAuth callback URL from the address bar; no query/code
    // echoed, even if exchange is invalid or provider reports failure.
    await adapter.complete(ctx,{state:payload.state,code:payload.code});return redirectResult();
   }
   const result=action==='select'?await adapter.select(ctx,payload.notebooks):await adapter[action](ctx);
   if(!await verify(ctx,action))return answer(403);return answer(result.status==='unavailable'?503:200,result);
  }catch{return action==='complete'&&request.method==='GET'?redirectResult():unavailable();}finally{try{lease?.release()}catch{/* Lease expiry fences failures; no retry or log. */}}
 };
}
