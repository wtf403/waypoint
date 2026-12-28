// Source-only producer adjacent to the existing private Node Notebook adapter.
// Reduce its exact selected-read result *inside the provider service*, before
// any private bridge crossing. No fetch, provider read, credentials, or route.
import {createHash} from 'node:crypto';
const PROVIDER_SCOPE='https://www.googleapis.com/auth/notebook.readonly';
const MODE='owner-selected-learning-read-v1';
const KIND='waypoint.notebook.learning.materialized';
const HEX=/^[0-9a-f]{64}$/;
const ID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const UTC=/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;
const exact=(x,keys)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const ref=x=>typeof x==='string'&&HEX.test(x);
const num=(x,min=0,max=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
const need=ok=>{if(!ok)throw Error('Notebook Learning projection unavailable')};
const hash=x=>createHash('sha256').update(x).digest('hex');
const iso=x=>{need(typeof x==='string'&&UTC.test(x));const t=Date.parse(x);need(Number.isSafeInteger(t)&&new Date(t).toISOString()===x);return t;};
const label=x=>{if(x===null)return null;need(typeof x==='string'&&x.length<=500&&!/[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/u.test(x));need(!/[\uD800-\uDFFF]/u.test(x));return x.trim()?x:null;};
function link(v,id){if(v===null)return null;need(typeof v==='string'&&v.length<=2048&&!/[\s\\?#\u0000-\u001f\u007f]/u.test(v));const u=new URL(v);need(u.protocol==='https:'&&!u.port&&!u.username&&!u.password&&!u.search&&!u.hash&&['notebook.google.com','notebooklm.google.com'].includes(u.hostname)&&u.pathname.toLowerCase()==='/notebook/'+id&&v===u.href);return v;}
function current(v,now){
 need(exact(v,['ownerRef','clientRef','providerGrantRef','selectionRevision','providerExpiresAtMs','selected','shareRef','shareRevision','shareExpiresAtMs','shareMode','providerScope','verified','approved'])&&
      ref(v.ownerRef)&&ref(v.clientRef)&&ref(v.providerGrantRef)&&ref(v.shareRef)&&num(v.selectionRevision)&&num(v.shareRevision)&&
      num(v.providerExpiresAtMs,now+1)&&num(v.shareExpiresAtMs,now+1)&&v.shareMode===MODE&&v.providerScope===PROVIDER_SCOPE&&v.verified===true&&v.approved===true&&Array.isArray(v.selected)&&v.selected.length<=12);
 const seen=new Set();const selected=v.selected.map(r=>{need(exact(r,['notebookId','approvedOpenUrl'])&&typeof r.notebookId==='string'&&ID.test(r.notebookId)&&!seen.has(r.notebookId));seen.add(r.notebookId);return [r.notebookId,link(r.approvedOpenUrl,r.notebookId)];});
 return {ownerRef:v.ownerRef,clientRef:v.clientRef,providerGrantRef:v.providerGrantRef,selectionRevision:v.selectionRevision,providerExpiresAtMs:v.providerExpiresAtMs,selected,shareRef:v.shareRef,shareRevision:v.shareRevision,shareExpiresAtMs:v.shareExpiresAtMs};
}
function authority(v,now){
 need(exact(v,['ownerRef','browserSessionRef','current','issuedAtMs','expiresAtMs','authenticated','requestBound','explicitSelectedRead','explicitLearningShare','provenance'])&&
      ref(v.ownerRef)&&ref(v.browserSessionRef)&&num(v.issuedAtMs,1,now)&&num(v.expiresAtMs,now+1)&&v.expiresAtMs-v.issuedAtMs<=30000&&
      v.authenticated===true&&v.requestBound===true&&v.explicitSelectedRead===true&&v.explicitLearningShare===true&&v.provenance==='owner-browser-selected-read-v1');
 const share=current(v.current,now);need(share.ownerRef===v.ownerRef);
 return {ownerRef:v.ownerRef,browserSessionRef:v.browserSessionRef,issuedAtMs:v.issuedAtMs,expiresAtMs:v.expiresAtMs,share};
}
const rowId=(s,id)=>hash('waypoint-notebook-learning-row-v1\0'+s.ownerRef+'\0'+s.providerGrantRef+'\0'+id);
function project(snapshot,a,now){
 const s=a.share;
 need(exact(snapshot,['schemaVersion','status','observedAt','expiresInMs','notebooks'])&&snapshot.schemaVersion===1&&snapshot.status==='ready'&&num(snapshot.expiresInMs,1,300000)&&Array.isArray(snapshot.notebooks)&&snapshot.notebooks.length===s.selected.length);
 const observed=iso(snapshot.observedAt);const expiresAtMs=Math.min(observed+snapshot.expiresInMs,s.providerExpiresAtMs,s.shareExpiresAtMs);need(observed<=now&&now<expiresAtMs);
 const courses=snapshot.notebooks.map((r,index)=>{const [id,open]=s.selected[index];
  need(exact(r,['id','title','createdAt','openUrl','sourceCount','sourceCountTruncated','sources'])&&r.id===id&&r.openUrl===open&&num(r.sourceCount,0,50)&&typeof r.sourceCountTruncated==='boolean'&&Array.isArray(r.sources)&&r.sources.length===r.sourceCount);
  // Validate the source row shape only. Its titles, URLs and IDs must never
  // cross the private projection bridge or enter the materialized cache.
  for(const source of r.sources)need(exact(source,['id','title','mimeType','state','createdAt','originalUrl']));
  if(r.createdAt!==null)iso(r.createdAt);
  return {id:rowId(s,id),kind:'notebook',provider:'gemini-notebook',title:label(r.title),createdAt:r.createdAt,sourceCount:r.sourceCount,sourceCountTruncated:r.sourceCountTruncated,openUrl:open,thumbnailKind:'notebook-placeholder'};
 });
 return {schemaVersion:1,kind:KIND,ownerRef:s.ownerRef,clientRef:s.clientRef,providerGrantRef:s.providerGrantRef,selectionRevision:s.selectionRevision,shareRef:s.shareRef,shareRevision:s.shareRevision,selectionDigest:hash(JSON.stringify(s.selected)),observedAt:snapshot.observedAt,expiresAtMs,courses};
}
// Composition must construct and verify the browser owner + explicit share
// receipt; never accept shape from public JSON. The snapshot is the same local
// owner-selected adapter result, not a parameter exposed to a route/MCP tool.
// Returns private minimized envelope or null; the reviewed local receiver must
// recheck current state before admitting it. No source rows, provider/session
// tokens, browser owner identity or arbitrary resource fetch in output.
export function createNotebookLearningProducer({enabled=false,authorizePublisher,clock=Date.now}={}){
 const active=enabled===true&&typeof authorizePublisher==='function'&&typeof clock==='function';
 return async (ctx,selectedSnapshot)=>{if(!active)return null;try{
  const now=clock();need(num(now,1));const initial=authority(await authorizePublisher(ctx),now);const encoded=project(selectedSnapshot,initial,now);
  const later=clock();need(num(later,now)&&later<encoded.expiresAtMs);const fresh=authority(await authorizePublisher(ctx),later);
  need(JSON.stringify(fresh)===JSON.stringify(initial));return encoded;
 }catch{return null;}};
}
