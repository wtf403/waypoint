// Normal first-party owner browser only. Source-only optional review+save.
// No MCP registration, public tool, host iframe or autonomous capture.
import {createHash,randomBytes} from 'node:crypto';
import {SCOPE,captureResult} from './write_bridge.mjs';
export const ORIGIN='https://waypoint.403.wtf';
export const PAGE='/auth/integrations/memory/capture';
export const PREFIX='/api/integrations/memory/capture/';
const PAGE_PATHS=new Set([PAGE,PAGE+'/browser.js']);
export const CAPTURE_PATHS=Object.freeze([PAGE,PAGE+'/browser.js',...['proposal','save','cancel'].map(x=>PREFIX+x)]);
const ACTIONS=new Set(['proposal','save','cancel']);
const exact=(v,k)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.hasOwn(v,x));
const opaque=x=>typeof x==='string'&&/^[-A-Za-z0-9_.:]{1,128}$/.test(x);
const nonce=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{43}$/.test(x);
const one=(x,v)=>Array.isArray(x)&&x.length===1&&x[0]===v;
const headers={'cache-control':'private, no-store','referrer-policy':'no-referrer','x-content-type-options':'nosniff','x-frame-options':'DENY',
 'content-security-policy':"default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const answer=(code,v)=>v===undefined?new Response(null,{status:code,headers}):Response.json(v,{status:code,headers});
const unavailable=()=>answer(503,{status:'unavailable',count:0});
const uncertain=()=>answer(503,{status:'uncertain',count:0});
const disabled=()=>Object.freeze({available:false,route:undefined,close:()=>{}});
const denied=()=>answer(403);
const same=(a,b)=>a?.ownerRef===b?.ownerRef&&a?.sessionRef===b?.sessionRef;
function cookieBoundary(req,ctx){
 const u=new URL(req.url);
 return u.origin===ORIGIN&&u.pathname===ctx.rawPath&&!u.search&&
     Array.isArray(ctx.authorizationValues)&&ctx.authorizationValues.length===0&&!req.headers.has('authorization')&&
     Array.isArray(ctx.cookieValues)&&ctx.cookieValues.length===1&&typeof ctx.cookieValues[0]==='string'&&ctx.cookieValues[0].length<=8192&&
     ctx.cookieValues[0]===req.headers.get('cookie');
}
function pageOK(req,ctx){return cookieBoundary(req,ctx)&&PAGE_PATHS.has(ctx.rawPath)&&req.method==='GET'&&ctx.bodyPresent===false&&Array.isArray(ctx.contentTypes)&&ctx.contentTypes.length===0}
function actionOK(req,ctx,action){
 return cookieBoundary(req,ctx)&&ctx.rawPath===PREFIX+action&&req.method==='POST'&&ctx.bodyPresent===true&&
  one(ctx.originValues,ORIGIN)&&req.headers.get('origin')===ORIGIN&&one(ctx.contentTypes,'application/json')&&req.headers.get('content-type')==='application/json'&&
  one(ctx.intentValues,action)&&req.headers.get('x-waypoint-memory-capture-action')===action&&
  (!req.headers.has('sec-fetch-site')||req.headers.get('sec-fetch-site')==='same-origin');
}
export function textDraft(text){
 if(typeof text!=='string'||!text.trim()||Buffer.byteLength(text,'utf8')>2048||
    [...text].some(c=>/\p{C}/u.test(c)&&!['\n','\r','\t'].includes(c))||
    /-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{30,}|GOCSPX-[A-Za-z0-9_-]{14,})/i.test(text))return null;
 // Match provider normalized canonical kind/text/sourceLabel digest exactly.
 const digest=createHash('sha256').update(JSON.stringify({kind:'text',sourceLabel:null,text}),'utf8').digest('hex');
 return {text,digest};
}
const HTML=`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Waypoint · Save a memory</title>
<main><h1>Save one memory</h1><p>Paste or type one short note you want to keep. Links are saved literally as text; they aren't opened. Do not paste passwords or keys.</p>
<label for="note">Memory draft</label><textarea id="note" rows="5" maxlength="2048"></textarea><p><button id="review" type="button">Review memory</button></p>
<section id="confirmation" hidden><h2>Review exact text</h2><pre id="exact"></pre><p>This saves one note to your verified private Mem0 namespace, using the local embedding engine. No cloud model is used, and other memories are not automatically read.</p>
<button id="save" type="button">Confirm and save</button> <button id="cancel" type="button">Cancel</button></section><p id="status" role="status" aria-live="polite"></p>
</main><script type="module" src="${PAGE}/browser.js"></script></html>`;
const SCRIPT=`const api=${JSON.stringify(PREFIX)};
const el=id=>document.getElementById(id);let pending=null,busy=false;
const message=x=>el('status').textContent=x;
const clear=()=>{pending=null;el('exact').textContent='';el('confirmation').hidden=true;};
async function post(action,body){
 const r=await fetch(api+action,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer',headers:{'Content-Type':'application/json','X-Waypoint-Memory-Capture-Action':action},body:JSON.stringify(body)});
 const v=await r.json().catch(()=>null);if(!v)throw Error('Unavailable');return v;
}
el('note').addEventListener('input',()=>{clear();message('Local draft. Review again before saving.');});
el('review').addEventListener('click',async e=>{
 if(!e.isTrusted||busy)return;
 busy=true;clear();
 const text=el('note').value;try{
  const r=await post('proposal',{text});if(r.status!=='approval_required'||r.text!==text||el('note').value!==text)throw Error();
  pending=r.proposalId;el('exact').textContent=r.text;el('confirmation').hidden=false;message('Review and confirm within two minutes.');
 }catch{message('Draft unavailable; check size or sign in and try again.');}finally{busy=false;}
});
el('save').addEventListener('click',async e=>{
 if(!e.isTrusted||busy||!pending)return;
 const proposalId=pending;busy=true;clear();el('note').disabled=true;message('Saving once…');
 try{const r=await post('save',{proposalId,confirm:true});
  if(r.status==='saved'&&r.count===1){el('note').value='';message('Memory saved.');}
  else if(r.status==='uncertain')message('Save outcome uncertain. Resolve before saving this note again.');
  else message('Memory not confirmed saved. Review before any new action.');
 }catch{message('Save outcome uncertain. Resolve before saving this note again.');}
 finally{el('note').disabled=false;busy=false;}
});
el('cancel').addEventListener('click',async e=>{if(!e.isTrusted||busy||!pending)return;const proposalId=pending;clear();try{await post('cancel',{proposalId});message('Draft cancelled.');}catch{message('Draft no longer selected.');}});
`;
export function createOwnerCaptureGateway({enabled=false,policy,issuer,ownerSessionFactory,write,clock=Date.now,issue=()=>randomBytes(32).toString('base64url')}={}){
 if(enabled!==true)return disabled();
 if(!exact(policy,['schemaVersion','mode','scope','accountRef','bindingRef','localProcessingApproved'])||
    policy.schemaVersion!==1||policy.mode!=='owner-explicit-text-v1'||policy.scope!==SCOPE||!opaque(policy.accountRef)||!opaque(policy.bindingRef)||policy.localProcessingApproved!==true||
    typeof ownerSessionFactory!=='function'||typeof write!=='function'||typeof clock!=='function'||typeof issue!=='function')return disabled();
 // Factory must be the same trusted normal Waypoint issuer ownerSession used
 // for recent browser control (not a cookie decoded here or MCP identity).
 let verify;try{verify=ownerSessionFactory(issuer,clock)}catch{return disabled();}
 if(typeof verify!=='function')return disabled();
 const fixed=Object.freeze({...policy});let pending=null,busy=false,closed=false;
 const current=async req=>{const owner=await verify(req);return owner&&owner.ownerRef===fixed.accountRef&&opaque(owner.sessionRef)?owner:null;};
 return Object.freeze({available:true,close:()=>{closed=true;pending=null;},
 route:async(req,ctx={})=>{try{
  if(closed)return answer(404);
  const path=ctx.rawPath;
  if(PAGE_PATHS.has(path)){
   if(!pageOK(req,ctx)||!await current(req)||closed)return denied();
   return new Response(path===PAGE?HTML:SCRIPT,{status:200,headers:{...headers,'content-type':path===PAGE?'text/html; charset=utf-8':'text/javascript; charset=utf-8'}});
  }
  const a=typeof path==='string'&&path.startsWith(PREFIX)?path.slice(PREFIX.length):'';
  if(!ACTIONS.has(a))return answer(404);
  if(!actionOK(req,ctx,a))return denied();
  const first=await current(req);if(!first||closed)return denied();
  const raw=await req.text();if(Buffer.byteLength(raw,'utf8')>8192)return answer(400);
  let body;try{body=JSON.parse(raw);if(JSON.stringify(body)!==raw)return answer(400)}catch{return answer(400)}
  if(a==='proposal'?!exact(body,['text']):a==='save'?(!exact(body,['proposalId','confirm'])||body.confirm!==true||!nonce(body.proposalId)):(!exact(body,['proposalId'])||!nonce(body.proposalId)))return answer(400);
  if(busy)return answer(409,{status:'unavailable',count:0});
  busy=true;
  try{
   if(!same(first,await current(req))||closed)return denied();
   if(a==='proposal'){
    pending=null;const draft=textDraft(body.text);const id=issue();
    if(!draft||!nonce(id))return answer(400);pending=Object.freeze({...first,proposalId:id,expiresAt:clock()+120000,...draft});
    return answer(200,{status:'approval_required',proposalId:id,text:draft.text,digest:draft.digest,expiresInSeconds:120});
   }
   const p=pending;pending=null; // exact proposal consumed once, no replay
   if(!p||!same(first,p)||clock()>=p.expiresAt||p.proposalId!==body.proposalId)return denied();
   if(a==='cancel')return answer(200,{status:'cancelled',count:0});
   if(!same(first,await current(req))||closed)return denied();
   const requestId=issue(),consentRef=issue();if(!nonce(requestId)||!nonce(consentRef)||requestId===consentRef)return unavailable();
   let result;try{result=captureResult(await write(Object.freeze({accountRef:fixed.accountRef,bindingRef:fixed.bindingRef,sessionRef:first.sessionRef,
       consentRef,requestId,scope:SCOPE,digest:p.digest,text:p.text,decisionAt:clock()})));}catch{return uncertain();}
   // Owners can't cancel an already dispatched write. If current identity
   // changed after dispatch, do not expose success or promise no commit.
   try{if(closed||!same(first,await current(req)))return uncertain();}catch{return uncertain();}
   return answer(result.status==='saved'?200:result.status==='denied'?403:503,result);
  }finally{busy=false;}
 }catch{return unavailable();}}
 });
}
