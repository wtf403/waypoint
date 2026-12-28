// Source-only first-party owner consent boundary, default off.
// No provider query/mutation/credential access here: trust-injected dedicated
// control and read callbacks must implement the separately reviewed transport.
import {randomBytes} from 'node:crypto';

export const SCOPE='memory.preview_recent_selected';
export const ORIGIN='https://waypoint.403.wtf';
export const PREFIX='/api/integrations/memory/recent/';
const ROUTES=new Set(['status','proposal','approve','read','disconnect']);
const DAYS=new Set([7,30,90]);
const HEADERS={'cache-control':'private, no-store','referrer-policy':'no-referrer',
 'x-content-type-options':'nosniff','x-frame-options':'DENY',
 'content-security-policy':"default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const answer=(code,value)=>value===undefined?new Response(null,{status:code,headers:HEADERS}):Response.json(value,{status:code,headers:HEADERS});
const disabled=()=>answer(404);
const unavailable=()=>answer(503,{status:'unavailable'});
const exact=(obj,keys)=>obj!==null&&typeof obj==='object'&&!Array.isArray(obj)&&Object.keys(obj).length===keys.length&&keys.every(k=>Object.hasOwn(obj,k));
const opaque=x=>typeof x==='string'&&/^[-A-Za-z0-9_.:]{1,128}$/.test(x);
const nonce=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{43}$/.test(x);
const bounded=(x,n)=>typeof x==='string'&&x.length>0&&x.length<=n&&!/[\u0000-\u001f\u007f]/.test(x);
const one=(x,v)=>Array.isArray(x)&&x.length===1&&x[0]===v;
function safe(request,ctx,action){
 const url=new URL(request.url);
 return url.origin===ORIGIN&&url.pathname===ctx.rawPath&&ctx.rawPath===PREFIX+action&&
   request.method==='POST'&&!url.search&&one(ctx.originValues,ORIGIN)&&request.headers.get('origin')===ORIGIN&&
   one(ctx.contentTypes,'application/json')&&request.headers.get('content-type')==='application/json'&&
   one(ctx.intentValues,action)&&request.headers.get('x-waypoint-memory-action')===action&&
   Array.isArray(ctx.authorizationValues)&&ctx.authorizationValues.length===0&&!request.headers.has('authorization')&&
   Array.isArray(ctx.cookieValues)&&ctx.cookieValues.length===1&&bounded(ctx.cookieValues[0],8192)&&request.headers.get('cookie')===ctx.cookieValues[0]&&
   (!request.headers.has('sec-fetch-site')||request.headers.get('sec-fetch-site')==='same-origin');
}
export function ownerSession(issuer,clock=Date.now){
 return async request=>{try{
   const cookie=request.headers.get('cookie');if(!bounded(cookie,8192))return null;
   const s=await issuer.auth.api.getSession({headers:new Headers({cookie}),query:{disableCookieCache:true,disableRefresh:true}});
   const owner=s?.user?.id,record=s?.session;
   const expires=record?.expiresAt instanceof Date?record.expiresAt.getTime():Date.parse(record?.expiresAt);
   if(!opaque(owner)||!opaque(record?.id)||record?.userId!==owner||!Number.isFinite(expires)||expires<=clock()||
      await issuer.resolveOwnerSubject()!==owner||await issuer.ownerOnly(owner)!==true)return null;
   return Object.freeze({ownerRef:owner,sessionRef:record.id});
 }catch{return null;}};
}
// Dedicated policy comes ONLY from original protected service-manager config,
// verified against provider's own owner mapping. No arbitrary namespace IDs
// from browser/host and no current general Mem0 route/credentials.
function policyValid(policy){
 return exact(policy,['schemaVersion','mode','scope','bindingRef','accountRef'])&&policy.schemaVersion===1&&
  policy.mode==='owner-recent-readonly-v1'&&policy.scope===SCOPE&&opaque(policy.bindingRef)&&opaque(policy.accountRef);
}
function parseRead(result,windowDays,now){
 if(!exact(result,['status','rows','observedAt','windowDays'])||result.status!=='ready'||result.windowDays!==windowDays||
    !Array.isArray(result.rows)||result.rows.length>5||typeof result.observedAt!=='string')return null;
 const utc=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(x)&&Number.isFinite(Date.parse(x));
 if(!utc(result.observedAt)||Date.parse(result.observedAt)>now+1000||Date.parse(result.observedAt)<now-5000)return null;
 let last=Date.parse(result.observedAt),lo=last-windowDays*86400000;
 const rows=[],seen=new Set();
 for(const row of result.rows){
   if(!exact(row,['id','createdAt','text'])||typeof row.id!=='string'||!/^([a-f0-9]{8})(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(row.id)||seen.has(row.id)||
      !utc(row.createdAt)||Date.parse(row.createdAt)<lo||Date.parse(row.createdAt)>last||typeof row.text!=='string'||
      !row.text.trim()||[...row.text].length>180||/\p{C}/u.test(row.text))return null;
   seen.add(row.id);last=Date.parse(row.createdAt);
   rows.push({createdAt:row.createdAt,text:row.text}); // no point IDs to browser
 }
 return {status:'ready',windowDays,observedAt:result.observedAt,rows};
}
export function createMemoryRecentOwnerGateway({enabled=false,policy,issuer,control,read,clock=Date.now,issue=()=>randomBytes(32).toString('base64url')}={}){
 if(enabled!==true||!policyValid(policy))return Object.freeze({route:disabled,close:()=>{}});
 if(typeof issuer?.auth?.api?.getSession!=='function'||typeof issuer?.ownerOnly!=='function'||typeof issuer?.resolveOwnerSubject!=='function'||
    typeof control?.approve!=='function'||typeof control?.revoke!=='function'||typeof read!=='function')return Object.freeze({route:disabled,close:()=>{}});
 const verify=ownerSession(issuer,clock);
 let pending=null,current=null,closed=false,busy=false,lastRead=0,epoch=0;
 const same=(a,b)=>a?.ownerRef===b?.ownerRef&&a?.sessionRef===b?.sessionRef;
 const valid=()=>current&&clock()<current.expiresAt;
 async function clearCurrent(){
   const old=current;current=null;
   if(!old)return true;
   try{return await control.revoke(old)===true;}catch{return false;} // provider expires if transport fails
 }
 return Object.freeze({close:async()=>{closed=true;pending=null;await clearCurrent();},
  route:async(request,ctx={})=>{
   const action=typeof ctx.rawPath==='string'&&ctx.rawPath.startsWith(PREFIX)?ctx.rawPath.slice(PREFIX.length):'';
   if(closed||!ROUTES.has(action))return disabled();
   if(!safe(request,ctx,action))return answer(403);
   try{
    const first=await verify(request);
    if(!first||first.ownerRef!==policy.accountRef)return answer(403);
    const raw=await request.text();if(raw.length>512)return answer(400);
    let body;try{body=JSON.parse(raw)}catch{return answer(400)}
    // This dedicated first-party form sends exactly JSON.stringify(payload).
    // Reject duplicate/ambiguous fields and noncanonical raw representations.
    if(raw!==JSON.stringify(body))return answer(400);
    if(action==='proposal'?(!exact(body,['windowDays'])||!DAYS.has(body.windowDays)):
       action==='approve'?(!exact(body,['proposalId','consent'])||!nonce(body.proposalId)||body.consent!==true):
       !exact(body,[]))return answer(400);
    // Explicit owner disconnect may invalidate a read or approval in flight.
    // The provider independently checks its current grant between point reads.
    if(action==='disconnect'){
      if(!same(first,await verify(request)))return answer(403);
      epoch++;pending=null;const revoked=await clearCurrent();return revoked?answer(200,{status:'disconnected'}):unavailable();
    }
    if(busy)return answer(409,{status:'unavailable'});
    const generation=epoch;busy=true;
    try{
     if(!same(first,await verify(request))||generation!==epoch)return answer(403);
     if(action==='status')return answer(200,{status:valid()&&same(first,current)?'approved':'disconnected',
       ...(valid()&&same(first,current)?{windowDays:current.windowDays}:{}),scope:SCOPE});
     if(action==='proposal'){
       // Show exact scope/window to human, no grant or read yet.
       const id=issue();if(!nonce(id))return unavailable();
       pending=Object.freeze({...first,proposalId:id,windowDays:body.windowDays,expiresAt:clock()+120000});
       return answer(200,{status:'approval_required',proposalId:id,windowDays:body.windowDays,maxRows:5,
         scope:SCOPE,fields:['recorded creation date','short memory text'],
         namespace:'Your verified private Mem0 owner namespace',expiresInSeconds:120});
     }
     if(action==='approve'){
       const p=pending;pending=null; // consumed, never replay
       if(!p||!same(first,p)||clock()>=p.expiresAt||p.proposalId!==body.proposalId)return answer(403);
       if(!await clearCurrent())return unavailable();
       const consentRef=issue(),now=clock();if(!nonce(consentRef))return unavailable();
       const grant=Object.freeze({...first,bindingRef:policy.bindingRef,scope:SCOPE,
         consentRef,windowDays:p.windowDays,issuedAt:now,expiresAt:now+300000});
       // Provider receives no browser-supplied owner/namespace, only verified
       // account+session+fixed binding and a scoped explicit decision.
       try{
        if(await control.approve(grant)!==true||!same(first,await verify(request))||clock()>=grant.expiresAt||closed||generation!==epoch){
          try{await control.revoke(grant)}catch{}return unavailable();
        }
       }catch{try{await control.revoke(grant)}catch{}return unavailable();}
       current=grant;lastRead=0;
       return answer(200,{status:'approved',windowDays:grant.windowDays,expiresInSeconds:300});
     }
     // Explicit single deliberate read, separate from approve. No background
     // polling; rate limit and fail closed on issue/reauthorization.
     if(!valid()||!same(first,current)||clock()-lastRead<2000)return answer(403);
     const grant=current,now=clock(),requestId=issue();
     if(!nonce(requestId))return unavailable();lastRead=now;
     const result=await read(Object.freeze({...grant,requestId,proofIssuedAt:now,proofExpiresAt:Math.min(now+30000,grant.expiresAt)}));
     if(closed||current!==grant||generation!==epoch||!valid()||!same(first,await verify(request)))return unavailable();
     const projected=parseRead(result,grant.windowDays,clock());
     return projected?answer(200,projected):unavailable();
    }finally{busy=false;}
   }catch{return unavailable();}
  }});
}
