// Optional first-party top-level owner consent page, not an MCP app resource.
// No content is embedded; the page never automatically reads memory.
const PATH='/auth/integrations/memory/recent';
const SCRIPT=PATH+'/browser.js';
const API='/api/integrations/memory/recent/';
const ORIGIN='https://waypoint.403.wtf';
const headers={'cache-control':'private, no-store','referrer-policy':'no-referrer','x-content-type-options':'nosniff',
 'x-frame-options':'DENY','content-security-policy':"default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const HTML=`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Waypoint · Recent Memory</title><main><h1>Recent memories</h1>
<p>Show no more than five newest dated memories in your verified private Mem0 namespace. This separate read-only selection includes their recorded creation dates and short text. Nothing is saved and no semantic search is performed.</p>
<p>Use your existing <a href="/auth/sign-in">Waypoint owner sign-in</a> first if needed, then return to this page.</p>
<fieldset><legend>Lookback</legend><label><input type="radio" name="window" value="7">7 days</label>
<label><input type="radio" name="window" value="30" checked>30 days</label><label><input type="radio" name="window" value="90">90 days</label></fieldset>
<button id="review" type="button">Review access</button>
<section id="approval" hidden><p id="decision"></p><button id="approve" type="button">Allow recent previews for 5 minutes</button></section>
<button id="read" type="button" disabled>Show recent memories</button>
<button id="disconnect" type="button">Disconnect</button>
<p id="status" role="status" aria-live="polite"></p><ol id="rows"></ol></main>
<script type="module" src="${SCRIPT}"></script></html>`;
// Defense in depth for the optional first-party browser boundary only. This
// consumes the already owner-verified read response, not a grant or an MCP
// result; never infer IDs, accept extra fields, or recover rejected records.
export function decodeOwnerRecentSnapshot(value,approvedWindow,now=Date.now()){
 const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 const utc=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(x)&&Number.isFinite(Date.parse(x))&&
  new Date(Date.parse(x)).toISOString().slice(0,19)===x.slice(0,19);
 if(!Number.isFinite(now)||![7,30,90].includes(approvedWindow)||
    !exact(value,['status','windowDays','observedAt','rows'])||value.status!=='ready'||value.windowDays!==approvedWindow||
    !utc(value.observedAt)||!Array.isArray(value.rows)||value.rows.length>5)return null;
 const observed=Date.parse(value.observedAt);
 if(observed>now+1000||now-observed>=30000)return null;
 const lower=observed-approvedWindow*86400000,rows=[];let last=observed;
 for(const row of value.rows){
  if(!exact(row,['createdAt','text'])||!utc(row.createdAt)||typeof row.text!=='string'||!row.text.trim()||[...row.text].length>180||/\p{C}/u.test(row.text))return null;
  const t=Date.parse(row.createdAt);if(t<lower||t>last)return null;
  rows.push(Object.freeze({createdAt:row.createdAt,text:row.text}));last=t;
 }
 return Object.freeze({status:'ready',windowDays:approvedWindow,observedAt:value.observedAt,rows:Object.freeze(rows)});
}
// A suspended monotonic clock must not extend a private display or lease.
// Capture both clocks before each action; either expiry/rollback fails closed.
export function ownerRecentDeadline(wallStart,monoStart,maxMs,wallLimit=Number.MAX_SAFE_INTEGER){
 if(![wallStart,monoStart,maxMs,wallLimit].every(Number.isFinite)||maxMs<=0||wallLimit<=wallStart)return null;
 const duration=Math.min(maxMs,wallLimit-wallStart);
 return Object.freeze({wallStart,monoStart,wallUntil:wallStart+duration,monoUntil:monoStart+duration});
}
export function ownerRecentRemaining(deadline,wallNow=Date.now(),monoNow=performance.now()){
 if(!deadline||![wallNow,monoNow,deadline.wallStart,deadline.monoStart,deadline.wallUntil,deadline.monoUntil].every(Number.isFinite)||wallNow<deadline.wallStart||monoNow<deadline.monoStart)return 0;
 return Math.max(0,Math.min(deadline.wallUntil-wallNow,deadline.monoUntil-monoNow));
}
const BROWSER=`const api=${JSON.stringify(API)};
const decode=${decodeOwnerRecentSnapshot.toString()};
const deadline=${ownerRecentDeadline.toString()};
const remaining=${ownerRecentRemaining.toString()};
const byId=id=>document.getElementById(id);
const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const selected=()=>Number(document.querySelector('input[name="window"]:checked')?.value);
const visible=()=>document.visibilityState==='visible';
let proposal=null,lease=null,generation=0,busy=false,leaseTimer,rowsTimer;
async function post(action,body={}){
 const r=await fetch(api+action,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',
   headers:{'content-type':'application/json','x-waypoint-memory-action':action},body:JSON.stringify(body)});
 if(!r.ok||r.headers.get('content-type')?.split(';')[0].trim()!=='application/json'||!r.body)throw Error('Unavailable.');
 const reader=r.body.getReader(),bytes=new Uint8Array(8192);let size=0;
 try{while(true){const {done,value}=await reader.read();if(done)break;
  if(size+value.byteLength>bytes.byteLength)throw Error('Unavailable.');bytes.set(value,size);size+=value.byteLength;
 }return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,size)));}
 finally{await reader.cancel().catch(()=>{});}
}
function message(s){byId('status').textContent=s;}
function clear(){clearTimeout(rowsTimer);rowsTimer=undefined;byId('rows').replaceChildren();}
function stop(){generation++;proposal=null;lease=null;busy=false;clearTimeout(leaseTimer);leaseTimer=undefined;
 byId('approval').hidden=true;byId('read').disabled=true;clear();}
function usable(current=lease){return visible()&&current!==null&&current===lease&&current.windowDays===selected()&&remaining(current.deadline)>0;}
function expire(){stop();message('Access expired. Review access again.');}
byId('review').addEventListener('click',async e=>{if(!e.isTrusted||!visible())return;stop();const epoch=generation,until=deadline(Date.now(),performance.now(),120000);try{
 const windowDays=selected();if(![7,30,90].includes(windowDays))throw Error();
 const p=await post('proposal',{windowDays});if(epoch!==generation||!visible())return;
 if(!exact(p,['status','proposalId','windowDays','maxRows','scope','fields','namespace','expiresInSeconds'])||
    p.status!=='approval_required'||typeof p.proposalId!=='string'||!/^[A-Za-z0-9_-]{43}$/.test(p.proposalId)||p.windowDays!==windowDays||p.maxRows!==5||
    p.scope!=='memory.preview_recent_selected'||p.expiresInSeconds!==120||p.namespace!=='Your verified private Mem0 owner namespace'||
    !Array.isArray(p.fields)||p.fields.length!==2||p.fields[0]!=='recorded creation date'||p.fields[1]!=='short memory text'||
    remaining(until)<=0)throw Error();
 proposal=Object.freeze({id:p.proposalId,windowDays,deadline:until});
 byId('decision').textContent='Allow up to five newest dated memories from your verified namespace over the last '+windowDays+' days. Short text and recorded dates only.';
 byId('approval').hidden=false;message('');
}catch{if(epoch===generation){stop();message('Access unavailable. Sign in as the Waypoint owner and try again.');}}});
byId('approve').addEventListener('click',async e=>{if(!e.isTrusted||!visible())return;const p=proposal,epoch=generation,until=deadline(Date.now(),performance.now(),300000);proposal=null;byId('approval').hidden=true;try{
 if(!p||p.windowDays!==selected()||remaining(p.deadline)<=0||remaining(until)<=0)throw Error();
 const r=await post('approve',{proposalId:p.id,consent:true});if(epoch!==generation||!visible())return;
 if(!exact(r,['status','windowDays','expiresInSeconds'])||r.status!=='approved'||r.windowDays!==p.windowDays||r.expiresInSeconds!==300||remaining(until)<=0)throw Error();
 // Both display deadlines begin before the request, not after a delayed
 // response. Neither bound is server consent, or authority to extend it.
 lease=Object.freeze({windowDays:p.windowDays,deadline:until});
 leaseTimer=setTimeout(expire,remaining(until));
 byId('read').disabled=false;message('Recent previews allowed for five minutes. Select Show recent memories.');
}catch{if(epoch===generation){stop();message('Access was not approved. Review access again.');}}});
byId('read').addEventListener('click',async e=>{if(!e.isTrusted||busy||!visible())return;if(!usable()){expire();return;}
 clear();const epoch=generation,current=lease;busy=true;byId('read').disabled=true;try{
 const result=await post('read');if(epoch!==generation||!usable(current))return;
 const wall=Date.now(),mono=performance.now(),snapshot=decode(result,current.windowDays,wall);if(!snapshot)throw Error();
 const display=deadline(wall,mono,Math.min(30000,remaining(current.deadline,wall,mono)),Date.parse(snapshot.observedAt)+30000);
 if(remaining(display)<=0)throw Error();
 if(!snapshot.rows.length){message('No eligible dated memories in the selected window.');return;}
 const fragment=document.createDocumentFragment();
 for(const row of snapshot.rows){const li=document.createElement('li'),date=document.createElement('time'),text=document.createElement('p');
 date.dateTime=row.createdAt;date.textContent=new Date(row.createdAt).toLocaleDateString();text.textContent=row.text;
 li.append(date,text);fragment.append(li);}
 if(epoch!==generation||!usable(current)||remaining(display)<=0)throw Error();
 byId('rows').append(fragment);
 const displayRemaining=remaining(display);if(displayRemaining<=0)throw Error();
 rowsTimer=setTimeout(()=>{if(epoch===generation){clear();message('Recent memories hidden. Select Show recent memories to read again.');}},displayRemaining);
 message('');
}catch{if(epoch===generation){stop();message('Recent memories unavailable. Review access and try again.');}}
finally{if(epoch===generation){busy=false;byId('read').disabled=!usable(current);if(!usable(current))clear();}}});
byId('disconnect').addEventListener('click',async e=>{if(!e.isTrusted||!visible())return;stop();const epoch=generation;try{const r=await post('disconnect');
 if(epoch!==generation)return;if(!exact(r,['status'])||r.status!=='disconnected')throw Error();message('Disconnected.');
}catch{if(epoch===generation)message('Access will expire. Disconnect again if available.');}});
for(const radio of document.querySelectorAll('input[name="window"]'))radio.addEventListener('change',()=>{stop();message('Review access for this window.');});
// Focus/resume/pageshow may be the first event after system sleep or bfcache
// restore. Drop the entire local lease and pending results conservatively,
// irrespective of a timer's state; require a fresh explicit Review/Show.
// Always invalidate the generation, including a proposal/approval in flight.
function resume(){const had=proposal!==null||lease!==null||busy;stop();if(had)message('Recent memories hidden. Review access again.');}
document.addEventListener('visibilitychange',()=>{if(!visible()){stop();message('Recent memories hidden. Review access again.');}else resume();});
document.addEventListener('resume',resume);
window.addEventListener('focus',resume);
window.addEventListener('pageshow',resume);
window.addEventListener('pagehide',stop);
// No mount read, automatic network timer, polling, browser storage or save.
// Local one-shot timers only erase displayed content and expire the UI lease.
`;
export function createMemoryRecentOwnerPage({enabled=false}={}){
 return (request,{rawPath}={})=>{
   const url=new URL(request.url);
   if(enabled!==true||request.method!=='GET'||url.origin!==ORIGIN||url.pathname!==rawPath||url.search)
     return new Response(null,{status:404,headers});
   if(rawPath===PATH)return new Response(HTML,{headers:{...headers,'content-type':'text/html; charset=utf-8'}});
   if(rawPath===SCRIPT)return new Response(BROWSER,{headers:{...headers,'content-type':'text/javascript; charset=utf-8'}});
   return new Response(null,{status:404,headers});
 };
}
