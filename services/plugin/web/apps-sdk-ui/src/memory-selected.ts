// This UI gate is not a grant. Leave off until the reviewed, app-only,
// owner-bound point-reader and metadata selection are registered together.
export const MEMORY_PREVIEWS_ENABLED = false;
export type PreviewRow = Readonly<{id:string;text:string}>;
export type ReadSelection = (ids:readonly string[])=>Promise<readonly PreviewRow[]|null>;
const rowId = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const record=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const exact=(v:unknown,keys:string[]):v is Record<string,unknown>=>record(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function validSelection(ids:readonly string[]){
 return Array.isArray(ids)&&ids.length>0&&ids.length<=5&&new Set(ids).size===ids.length&&ids.every(i=>typeof i==='string'&&i.length===36&&rowId.test(i));
}
// Excerpts are accepted only in the actual selected-reader UI-only envelope.
// Never extract them from a model-visible text/structured payload, or log it.
export function decodePrivateRows(result:unknown,ids:readonly string[]):readonly PreviewRow[]|null{
 if(!validSelection(ids)||!record(result)||(Object.hasOwn(result,'isError')&&result.isError!==false)
  ||!Array.isArray(result.content)||result.content.length||!exact(result.structuredContent,['status','count'])
  ||result.structuredContent.status!=='ready'||result.structuredContent.count!==ids.length
  ||!record(result._meta)||!Array.isArray(result._meta.memoryPreviews)||result._meta.memoryPreviews.length!==ids.length)return null;
 const out:PreviewRow[]=[];
 for(const [ix,r] of result._meta.memoryPreviews.entries()){
  if(!exact(r,['id','text'])||r.id!==ids[ix]||typeof r.text!=='string'||!r.text.trim()
     ||Array.from(r.text).length>180||/\p{C}/u.test(r.text))return null;
  out.push({id:ids[ix],text:r.text});
 }
 return out;
}

// Recent-window metadata has an independent, deliberately disabled host gate.
// It is not derived from the existing selected-ID metadata or from Result.
export const MEMORY_RECENT_ENABLED = false;
export const MEMORY_CAPTURE_ENABLED = false;
export type DatedPreviewRow=Readonly<{id:string;text:string;createdAt:string|null}>;
export type DisplayPreviewRow=PreviewRow|DatedPreviewRow;
export type RecentMemory=Readonly<{
 rows:readonly DatedPreviewRow[]; observedAt:string; windowDays:7|30|90;
 coverage:'selected-owner-namespace-eligible-dated-window';
}>;
export type ReadRecent=()=>Promise<RecentMemory|null>;
// Independent first-party owner-browser result, not an MCP envelope or a grant.
// The owner gateway deliberately omits point IDs; never invent or recover them.
export const MEMORY_OWNER_BROWSER_RECENT_ENABLED=false;
export type OwnerBrowserMemoryWindow=7|30|90;
export type OwnerBrowserMemoryRow=Readonly<{createdAt:string;text:string}>;
export type OwnerBrowserRecentMemory=Readonly<{
 status:'ready';windowDays:OwnerBrowserMemoryWindow;observedAt:string;rows:readonly OwnerBrowserMemoryRow[];
}>;
type MemoryTextRow=DisplayPreviewRow|OwnerBrowserMemoryRow;

const utcStamp=(value:unknown):value is string=>typeof value==='string'&&
 /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(value)&&Number.isFinite(Date.parse(value))&&
 new Date(Date.parse(value)).toISOString().slice(0,19)===value.slice(0,19);
const safeText=(value:unknown):value is string=>typeof value==='string'&&!!value.trim()&&Array.from(value).length<=180&&!/\p{C}/u.test(value);
const safeId=(value:unknown):value is string=>typeof value==='string'&&value.length===36&&rowId.test(value);
export function validDisplayRow(value:unknown):value is DisplayPreviewRow{
 if(!record(value)||!safeId(value.id)||!safeText(value.text))return false;
 if(Object.keys(value).length===2&&Object.hasOwn(value,'id')&&Object.hasOwn(value,'text'))return true;
 return Object.keys(value).length===3&&Object.hasOwn(value,'createdAt')&&(value.createdAt===null||utcStamp(value.createdAt));
}
// Dated selection is deliberately a distinct envelope, never an inferred date.
export function decodePrivateDatedRows(result:unknown,ids:readonly string[],now=Date.now()):readonly DatedPreviewRow[]|null{
 if(!validSelection(ids)||!record(result)||(Object.hasOwn(result,'isError')&&result.isError!==false)
  ||!Array.isArray(result.content)||result.content.length||!exact(result.structuredContent,['status','count'])
  ||result.structuredContent.status!=='ready'||result.structuredContent.count!==ids.length
  ||!record(result._meta)||!Array.isArray(result._meta.memoryPreviewRowsV2)||result._meta.memoryPreviewRowsV2.length!==ids.length)return null;
 const out:DatedPreviewRow[]=[];
 for(const [i,row] of result._meta.memoryPreviewRowsV2.entries()){
  if(!exact(row,['id','text','createdAt'])||row.id!==ids[i]||!safeText(row.text)
    ||(row.createdAt!==null&&(!utcStamp(row.createdAt)||Date.parse(row.createdAt)>now+1000)))return null;
  out.push({id:ids[i],text:row.text,createdAt:row.createdAt as string|null});
 }
 return out;
}
export function validRecentMemory(value:unknown,now=Date.now()):value is RecentMemory{
 if(!exact(value,['rows','observedAt','windowDays','coverage'])||!Array.isArray(value.rows)||value.rows.length>5
    ||!utcStamp(value.observedAt)||![7,30,90].includes(value.windowDays as number)||
    value.coverage!=='selected-owner-namespace-eligible-dated-window')return false;
 const observed=Date.parse(value.observedAt),window=value.windowDays as number;
 if(observed>now+1000||observed<now-30000)return false;
 let last=observed;const lower=observed-window*86400000,ids=new Set<string>();
 for(const row of value.rows){
  if(!exact(row,['id','createdAt','text'])||!safeId(row.id)||!safeText(row.text)||!utcStamp(row.createdAt)||ids.has(row.id))return false;
  const t=Date.parse(row.createdAt);
  if(t<lower||t>last)return false;
  ids.add(row.id);last=t;
 }
 return true;
}
export function decodePrivateRecentRows(result:unknown,now=Date.now()):RecentMemory|null{
 if(!record(result)||(Object.hasOwn(result,'isError')&&result.isError!==false)
  ||!Array.isArray(result.content)||result.content.length||!exact(result.structuredContent,['status','count'])
  ||result.structuredContent.status!=='ready'||!Number.isInteger(result.structuredContent.count)
  ||!record(result._meta)||!Array.isArray(result._meta.memoryRecentRowsV1)
  ||result._meta.memoryRecentRowsV1.length!==result.structuredContent.count)return null;
 const candidate={rows:result._meta.memoryRecentRowsV1,observedAt:result._meta.observedAt,windowDays:result._meta.windowDays,coverage:result._meta.coverage};
 if(!validRecentMemory(candidate,now))return null;
 return {...candidate,rows:candidate.rows.map(row=>({id:row.id,text:row.text,createdAt:row.createdAt}))};
}
// Accept only the exact body from an independently authorized first-party
// owner-browser read. The caller supplies the window from its verified lease;
// this pure decoder does not authorize a read or enable any transport.
export function decodeOwnerBrowserRecentRows(value:unknown,approvedWindow:OwnerBrowserMemoryWindow,now=Date.now()):OwnerBrowserRecentMemory|null{
 if(!Number.isFinite(now)||![7,30,90].includes(approvedWindow)||
    !exact(value,['status','windowDays','observedAt','rows'])||value.status!=='ready'||value.windowDays!==approvedWindow||
    !utcStamp(value.observedAt)||!Array.isArray(value.rows)||value.rows.length>5)return null;
 const observed=Date.parse(value.observedAt);
 if(observed>now+1000||now-observed>=30000)return null;
 const lower=observed-approvedWindow*86400000;
 const rows:OwnerBrowserMemoryRow[]=[];let last=observed;
 for(const row of value.rows){
  if(!exact(row,['createdAt','text'])||!utcStamp(row.createdAt)||!safeText(row.text))return null;
  const t=Date.parse(row.createdAt);if(t<lower||t>last)return null;
  rows.push({createdAt:row.createdAt,text:row.text});last=t;
 }
 return {status:'ready',windowDays:approvedWindow,observedAt:value.observedAt,rows};
}
export function rowDate(row:MemoryTextRow,locale?:string):string{
 if(!('createdAt'in row)||!row.createdAt)return 'Date unknown';
 const date=new Date(row.createdAt);
 return Number.isFinite(date.getTime())?new Intl.DateTimeFormat(locale,{month:'short',day:'numeric',...(date.getFullYear()!==new Date().getFullYear()?{year:'numeric'}:{})}).format(date):'Date unknown';
}
// Local, visible-snapshot-only search; no provider request, raw IDs, or hidden records.
export function filterMemoryRows<T extends MemoryTextRow>(rows:readonly T[],query:string,locale?:string){
 const terms=query.slice(0,120).trim().toLocaleLowerCase(locale).split(/\s+/u).filter(Boolean);
 if(!terms.length)return rows;
 return rows.filter(row=>{
  const hay=(rowDate(row,locale)+' '+row.text).toLocaleLowerCase(locale);
  return terms.every(term=>hay.includes(term));
 });
}

// Explicit capture contract mirrors the separately reviewed pure first-party
// drop preparation boundary. Drafts remain local; no upload/fetch/save or
// authority is inferred. The future trusted server computes the actual digest.
export type MemoryDraft=Readonly<{kind:'text'|'text_file'|'link_reference';text:string;sourceLabel:string|null}>;
export const CAPTURE_MAX_BYTES=2048;
const filenamePattern=/^[A-Za-z0-9][A-Za-z0-9_. -]{0,75}\.(?:txt|md)$/i;
const domainPattern=/^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
const obviousCredential=new RegExp('-----'+'BEGIN '+'(?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----|\\b(?:gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{30,}|GOCSPX-[A-Za-z0-9_-]{14,})','i');
const byteCount=(s:string)=>new TextEncoder().encode(s).length;
const plainCapture=(s:string)=>s.length<=CAPTURE_MAX_BYTES&&!!s.trim()&&byteCount(s)<=CAPTURE_MAX_BYTES&&!/\p{C}/u.test(s.replace(/[\r\n\t]/g,''))&&!obviousCredential.test(s);
export function linkCapture(value:string):MemoryDraft|null{
 if(!value||value.length>512||/[^\x21-\x7e]|[\\%?#]/.test(value))return null;
 const match=/^https:\/\/([^/]+)(\/.*)?$/.exec(value);if(!match)return null;
 const domain=match[1].toLowerCase();if(!domainPattern.test(domain)||/\.(?:local|localhost|internal|test|invalid)$/.test(domain))return null;
 const normalized='Link reference (content not fetched): https://'+domain+(match[2]||'/');
 return plainCapture(normalized)?{kind:'link_reference',text:normalized,sourceLabel:null}:null;
}
export function prepareMemoryText(value:string):MemoryDraft|null{
 if(typeof value!=='string'||!plainCapture(value))return null;
 // A single URL is a reference, never a document retrieval or arbitrary URI.
 const single=value.trim();
 if(/^[a-z][a-z0-9+.-]*:\/\//i.test(single))return linkCapture(single);
 return {kind:'text',text:value,sourceLabel:null};
}
export function acceptedMemoryFile(file:Pick<File,'name'|'type'|'size'>):boolean{
 if(!file||typeof file.name!=='string'||!filenamePattern.test(file.name)||!Number.isInteger(file.size)||file.size<1||file.size>CAPTURE_MAX_BYTES)return false;
 return file.type===(file.name.toLowerCase().endsWith('.md')?'text/markdown':'text/plain');
}
export function prepareMemoryFile(file:Pick<File,'name'|'type'|'size'>,bytes:Uint8Array):MemoryDraft|null{
 if(!acceptedMemoryFile(file)||!(bytes instanceof Uint8Array)||bytes.byteLength!==file.size)return null;
 try{
  const value=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
  return plainCapture(value)?{kind:'text_file',text:value,sourceLabel:file.name}:null;
 }catch{return null;}
}
