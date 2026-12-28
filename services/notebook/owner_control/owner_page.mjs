// Parked first-party owner controls only. No provider client, OAuth server,
// credential/store access or runtime import. Only the existing dedicated
// Notebook gateway may execute the explicitly selected owner action.
const ORIGIN='https://waypoint.403.wtf';
const PATH='/auth/integrations/notebook';
const SCRIPT=PATH+'/browser.js';
const API='/api/integrations/notebook/';
const HEADERS={'cache-control':'private, no-store','referrer-policy':'no-referrer',
 'x-content-type-options':'nosniff','x-frame-options':'DENY',
 'content-security-policy':"default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const denied=code=>new Response(null,{status:code,headers:HEADERS});

// Pure browser decoder. This does not authorize any operation or grant. The
// first-party gateway's current owner/session is the only authority. Return
// detached bounded metadata, never a source row or provider credential.
export function createOwnerNotebookDecoder(){
 const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 const id=v=>typeof v==='string'&&/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(v);
 const iso=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
 const title=v=>v===null||typeof v==='string'&&v.length<=500&&!/[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]|[\uD800-\uDFFF]/u.test(v);
 const base=v=>id(v.id)&&title(v.title)&&(v.createdAt===null||iso(v.createdAt));
 const text=v=>v===null||!v.trim()?null:v;
 const link=(v,nid)=>{
  if(v===null)return true;
  try{const u=new URL(v);return typeof v==='string'&&v.length<=2048&&u.href===v&&u.protocol==='https:'&&
   !u.port&&!u.username&&!u.password&&!u.search&&!u.hash&&['notebook.google.com','notebooklm.google.com'].includes(u.hostname)&&u.pathname.toLowerCase()==='/notebook/'+nid;}
  catch{return false;}
 };
 const status=(v,s)=>exact(v,['schemaVersion','status'])&&v.schemaVersion===1&&v.status===s;
 const candidates=v=>{
  if(!exact(v,['schemaVersion','status','notebooks','truncated'])||v.schemaVersion!==1||v.status!=='ready'||
     typeof v.truncated!=='boolean'||!Array.isArray(v.notebooks)||v.notebooks.length>50)return null;
  const seen=new Set(),rows=[];
  for(const n of v.notebooks){if(!exact(n,['id','title','createdAt'])||!base(n)||seen.has(n.id))return null;
   seen.add(n.id);rows.push(Object.freeze({id:n.id,title:text(n.title),createdAt:n.createdAt}));}
  return Object.freeze({rows:Object.freeze(rows),truncated:v.truncated});
 };
 const summary=(v,wall=Date.now())=>{
  if(!Number.isFinite(wall)||!exact(v,['schemaVersion','status','observedAt','expiresInMs','notebooks'])||v.schemaVersion!==1||v.status!=='ready'||!iso(v.observedAt)||
     !Number.isInteger(v.expiresInMs)||v.expiresInMs<1||v.expiresInMs>300000||!Array.isArray(v.notebooks)||v.notebooks.length>12)return null;
  const observed=Date.parse(v.observedAt),wallUntil=observed+v.expiresInMs;
  if(observed>wall||wallUntil<=wall)return null;
  const seen=new Set(),rows=[];
  for(const n of v.notebooks){
   if(!exact(n,['id','title','createdAt','openUrl','sourceCount','sourceCountTruncated','sources'])||!base(n)||seen.has(n.id)||!link(n.openUrl,n.id)||
      !Number.isInteger(n.sourceCount)||n.sourceCount<0||n.sourceCount>50||typeof n.sourceCountTruncated!=='boolean'||
      !Array.isArray(n.sources)||n.sources.length!==n.sourceCount||!n.sources.every(s=>exact(s,['id','title','mimeType','state','createdAt','originalUrl'])))return null;
   seen.add(n.id);
   // The existing owner API carries bounded source metadata; never keep or
   // render any of it, raw notebook ID, or an unneeded external link.
   rows.push(Object.freeze({title:text(n.title),createdAt:n.createdAt,sourceCount:n.sourceCount,sourceCountTruncated:n.sourceCountTruncated}));
  }
  return Object.freeze({wallUntil,expiresInMs:v.expiresInMs,rows:Object.freeze(rows)});
 };
 const authorization=v=>{
  if(!exact(v,['schemaVersion','status','authorizationUrl'])||v.schemaVersion!==1||v.status!=='consent-required'||typeof v.authorizationUrl!=='string'||v.authorizationUrl.length>8192)return null;
  try{const u=new URL(v.authorizationUrl),q=u.searchParams,keys=['client_id','redirect_uri','response_type','scope','access_type','include_granted_scopes','prompt','state','code_challenge','code_challenge_method'];
   if(u.href!==v.authorizationUrl||u.origin!=='https://accounts.google.com'||u.pathname!=='/o/oauth2/v2/auth'||u.username||u.password||u.hash||
      [...q.keys()].length!==keys.length||!keys.every(k=>q.getAll(k).length===1)||
      !/^\d+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com$/.test(q.get('client_id')??'')||
      q.get('redirect_uri')!=='https://waypoint.403.wtf/api/integrations/notebook/oauth/callback'||q.get('response_type')!=='code'||
      q.get('scope')!=='https://www.googleapis.com/auth/notebook.readonly'||q.get('access_type')!=='offline'||q.get('include_granted_scopes')!=='false'||
      q.get('prompt')!=='consent'||q.get('code_challenge_method')!=='S256'||!['state','code_challenge'].every(k=>/^[A-Za-z0-9_-]{43}$/.test(q.get(k)??'')))return null;
   return u.href;
  }catch{return null}
 };
 const selected=(v,count)=>exact(v,['schemaVersion','status','count'])&&v.schemaVersion===1&&v.status==='selected'&&v.count===count;
 return Object.freeze({status,candidates,summary,authorization,selected});
}

const HTML=`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Waypoint · NotebookLM</title><main><h1>NotebookLM</h1><p>Connect your personal Google Notebook account using read-only consent. Browse and deliberately choose up to 12 notebooks; show only titles, recorded creation dates and source counts. No source contents, study progress or background synchronization.</p>
<p><a href="/">Return to Waypoint</a> · <a href="/auth/sign-in">Waypoint owner sign-in</a></p>
<button id="connect" type="button">Connect / reconnect</button><button id="browse" type="button">Browse notebooks</button><button id="show" type="button">Show selected notebooks</button><button id="disconnect" type="button">Disconnect</button>
<p>Replacing the selection replaces prior saved choices and optional confirmed links. Neither browsing nor selection automatically reads the selected metadata. After normal Google consent, return here manually.</p>
<fieldset id="selection" hidden><legend>Select up to 12 notebooks</legend><div id="candidates"></div><button id="apply" type="button" disabled>Replace selected notebooks</button></fieldset>
<p id="status" role="status" aria-live="polite"></p><ul id="rows"></ul></main><script type="module" src="${SCRIPT}"></script></html>`;
const BROWSER=`const decode=(${createOwnerNotebookDecoder.toString()})();
const byId=id=>document.getElementById(id),visible=()=>document.visibilityState==='visible';
const paths={connect:'connect',listCandidates:'list-candidates',select:'select',readSelected:'read-selected',disconnect:'disconnect'};
let generation=0,busy=false,candidate=null,chosen=new Set(),timer;
const message=s=>{byId('status').textContent=s;};
const clock=()=>({wall:Date.now(),mono:performance.now()});
const watermarks=new WeakMap();
function deadline(start,duration,wallLimit=Number.MAX_SAFE_INTEGER){
 if(![start.wall,start.mono,duration,wallLimit].every(Number.isFinite)||duration<=0||wallLimit<=start.wall)return null;
 const bounded=Math.min(duration,wallLimit-start.wall),b=Object.freeze({wall:start.wall+bounded,mono:start.mono+bounded});
 watermarks.set(b,{wall:start.wall,mono:start.mono,valid:true});return b;
}
function remaining(bound){const prior=bound&&watermarks.get(bound);if(!prior?.valid)return 0;
 const now=clock(),ms=Math.min(bound.wall-now.wall,bound.mono-now.mono);
 if(!Number.isFinite(ms)||ms<=0||now.wall<prior.wall||now.mono<prior.mono){prior.valid=false;return 0;}
 prior.wall=now.wall;prior.mono=now.mono;return ms;
}
function buttons(){for(const id of ['connect','browse','show','disconnect'])byId(id).disabled=busy;byId('apply').disabled=busy||!candidate||remaining(candidate.until)<=0||!chosen.size;}
function wipe(){generation++;busy=false;candidate=null;chosen.clear();clearTimeout(timer);timer=undefined;byId('candidates').replaceChildren();byId('selection').hidden=true;byId('rows').replaceChildren();buttons();}
function begin(e){if(!e.isTrusted||busy||!visible())return null;wipe();busy=true;buttons();return generation;}
const active=g=>g===generation&&visible();
function finish(g){if(active(g)){busy=false;buttons();}}
function failure(g){if(active(g)){wipe();message('Notebook access unavailable. No automatic retry.');}}
async function post(action,body={}){
 if(!Object.hasOwn(paths,action))throw Error();
 const r=await fetch(${JSON.stringify(API)}+paths[action],{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',
 headers:{'content-type':'application/json','x-waypoint-notebook-action':action},body:JSON.stringify(body)});
 if(!r.ok||r.headers.get('content-type')?.split(';')[0].trim()!=='application/json'||!r.body)throw Error();
 const reader=r.body.getReader(),bytes=new Uint8Array(1048576);let size=0;
 try{while(true){const {done,value}=await reader.read();if(done)break;if(size+value.byteLength>bytes.byteLength)throw Error();bytes.set(value,size);size+=value.byteLength;}
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,size)));}
 finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
byId('connect').addEventListener('click',async e=>{const g=begin(e);if(g===null)return;try{
 const v=await post('connect'),url=decode.authorization(v);if(!active(g))return;if(!url||window.parent!==window)throw Error();
 // Normal top-level Google consent, only from a deliberate verified owner POST.
 location.assign(url);
}catch{failure(g)}finally{finish(g)}});
byId('browse').addEventListener('click',async e=>{const g=begin(e);if(g===null)return;const until=deadline(clock(),120000);try{
 const v=await post('listCandidates');if(!active(g))return;if(decode.status(v,'disconnected')){message('Connect Notebook first.');return;}
 const result=decode.candidates(v);if(!result||remaining(until)<=0)throw Error();candidate=Object.freeze({rows:result.rows,until});
 const fragment=document.createDocumentFragment();
 for(const row of result.rows){const label=document.createElement('label'),checkbox=document.createElement('input'),br=document.createElement('br');checkbox.type='checkbox';
  checkbox.addEventListener('change',ev=>{if(!ev.isTrusted||!active(g)||!candidate||remaining(until)<=0){checkbox.checked=false;return;}
   if(checkbox.checked){if(chosen.size>=12){checkbox.checked=false;return;}chosen.add(row.id);}else chosen.delete(row.id);buttons();});
  label.append(checkbox,document.createTextNode((row.title??'Title unavailable')+' · '+(row.createdAt?.slice(0,10)??'Date unknown')));fragment.append(label,br);}
 if(remaining(until)<=0)throw Error();byId('candidates').append(fragment);byId('selection').hidden=false;
 timer=setTimeout(()=>{if(active(g)){wipe();message('Selection preview expired. Browse again.');}},remaining(until));
 message(result.truncated?'First 50 available notebooks only. Choose explicitly.':result.rows.length?'Choose notebooks explicitly.':'No available notebooks in this page.');
}catch{failure(g)}finally{finish(g)}});
byId('apply').addEventListener('click',async e=>{if(!e.isTrusted||busy||!visible()||!candidate||remaining(candidate.until)<=0)return;
 const ids=candidate.rows.filter(row=>chosen.has(row.id)).map(row=>({id:row.id}));if(ids.length<1||ids.length>12||ids.length!==chosen.size)return;
 const g=begin(e);if(g===null)return;try{const v=await post('select',{notebooks:ids});if(!active(g))return;if(!decode.selected(v,ids.length))throw Error();
  message('Selection saved. Choose Show selected notebooks to read metadata.');
 }catch{failure(g)}finally{finish(g)}});
byId('show').addEventListener('click',async e=>{const g=begin(e);if(g===null)return;const start=clock();try{
 const v=await post('readSelected');if(!active(g))return;if(decode.status(v,'disconnected')){message('Connect Notebook first.');return;}
 const now=clock(),summary=decode.summary(v,now.wall);if(!summary)throw Error();
 const requestBudget=remaining(deadline(start,summary.expiresInMs,summary.wallUntil)),display=deadline(now,Math.min(30000,requestBudget),summary.wallUntil);
 if(remaining(display)<=0)throw Error();
 const fragment=document.createDocumentFragment();for(const row of summary.rows){const li=document.createElement('li');
 li.textContent=(row.title??'Title unavailable')+' · '+(row.createdAt?.slice(0,10)??'Date unknown')+' · '+(row.sourceCountTruncated?'At least ':'')+row.sourceCount+' source(s)';fragment.append(li);}
 if(!active(g)||remaining(display)<=0)throw Error();byId('rows').append(fragment);
 const displayRemaining=remaining(display);if(displayRemaining<=0)throw Error();
 timer=setTimeout(()=>{if(active(g)){wipe();message('Notebook metadata hidden. Show again to read.');}},displayRemaining);
 message(summary.rows.length?'':'No selected notebooks.');
}catch{failure(g)}finally{finish(g)}});
byId('disconnect').addEventListener('click',async e=>{const g=begin(e);if(g===null)return;try{const v=await post('disconnect');if(!active(g))return;if(!decode.status(v,'disconnected'))throw Error();
 message('Disconnected from Waypoint. Revoke the dedicated Google grant separately in Google Account if desired.');
}catch{failure(g)}finally{finish(g)}});
// Local-only teardown and expiry. No mount-time request, auto refresh, polling,
// storage, background consent or account request on any lifecycle event.
function resume(){const had=busy||candidate!==null||byId('rows').childElementCount>0;wipe();if(had)message('Notebook metadata hidden. Choose an explicit action again.');}
document.addEventListener('visibilitychange',resume);document.addEventListener('resume',resume);window.addEventListener('focus',resume);window.addEventListener('pageshow',resume);window.addEventListener('pagehide',wipe);
`;

// Future trusted composition must explicitly inject the existing verified
// createNotebookOwnerSession(issuer) and the actual independently enabled
// gateway's availability. No browser-supplied enable flags. Not mounted here.
export function createNotebookOwnerControlPage({enabled=false,gatewayAvailable=false,verifyOwner}={}){
 if(enabled!==true||gatewayAvailable!==true||typeof verifyOwner!=='function')return async()=>denied(404);
 return async (request,context={})=>{try{
  const url=new URL(request.url),path=context.rawPath;
  if(request.method!=='GET'||url.origin!==ORIGIN||url.pathname!==path||url.search||url.hash||(path!==PATH&&path!==SCRIPT))return denied(404);
  const cookies=context.cookieValues,auth=context.authorizationValues,cookie=request.headers.get('cookie');
  if(!Array.isArray(auth)||auth.length!==0||request.headers.has('authorization')||!Array.isArray(cookies)||cookies.length!==1||
     typeof cookie!=='string'||!cookie.length||cookie.length>8192||cookie!==cookies[0])return denied(403);
  const dest=request.headers.get('sec-fetch-dest'),site=request.headers.get('sec-fetch-site');
  if(path===PATH&&dest&&dest!=='document'||path===SCRIPT&&(dest&&dest!=='script'||site&&site!=='same-origin'))return denied(403);
  const verified=await verifyOwner(request);
  const opaque=x=>typeof x==='string'&&x.length>0&&x.length<=256&&!/[\u0000-\u001f\u007f]/.test(x);
  if(!verified||Object.keys(verified).length!==2||!Object.hasOwn(verified,'ownerId')||!Object.hasOwn(verified,'sessionId')||!opaque(verified.ownerId)||!opaque(verified.sessionId))return denied(403);
  return new Response(path===PATH?HTML:BROWSER,{headers:{...HEADERS,'content-type':path===PATH?'text/html; charset=utf-8':'text/javascript; charset=utf-8'}});
 }catch{return denied(503);}};
}
