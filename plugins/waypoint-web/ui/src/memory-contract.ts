// Only the narrow consented selected-preview contract. No provider IDs or content fixtures.
export type MemorySnapshot = Readonly<{ids:readonly string[];receivedAt:number;expiresAt?:number}>;
export type MemoryPreview = Readonly<{id:string;text:string}>;
export type MemoryPreviewResult = Readonly<{rows:readonly MemoryPreview[];expiresAt:number}>;
export const MEMORY_MAX_SELECTED=5;
const MAX_TTL=60000;
const memoryId=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
type Obj=Record<string,unknown>;
const object=(x:unknown):x is Obj=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x:unknown,keys:string[]):x is Obj=>object(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const ttl=(x:unknown):x is number=>typeof x==='number'&&Number.isSafeInteger(x)&&x>0&&x<=MAX_TTL;
export type MemoryMetadata={status:'disconnected'|'unavailable'}|{status:'ready';memory:MemorySnapshot};
export function decodeMemoryMetadata(x:unknown,startedAt:number,now=performance.now()):MemoryMetadata {
 if(exact(x,['state'])&&x.state==='disconnected')return {status:'disconnected'};
 if(exact(x,['state'])&&x.state==='unavailable')return {status:'unavailable'};
 const v2=exact(x,['state','schemaVersion','items','expiresInMs'])&&x.schemaVersion===2;
 if(!v2&&(!exact(x,['state','schemaVersion','items'])||x.schemaVersion!==1))return {status:'unavailable'};
 if(!object(x)||x.state!=='ready'||!Array.isArray(x.items)||x.items.length>(v2?MEMORY_MAX_SELECTED:30))return {status:'unavailable'};
 const ids=new Set<string>();
 for(const item of x.items){if(!exact(item,['id'])||typeof item.id!=='string'||!memoryId.test(item.id)||ids.has(item.id))return {status:'unavailable'};ids.add(item.id)}
 if(v2){if(!ttl(x.expiresInMs)||!Number.isFinite(startedAt)||startedAt>now||startedAt+x.expiresInMs<=now)return {status:'unavailable'};
  return {status:'ready',memory:{ids:[...ids],receivedAt:Date.now(),expiresAt:startedAt+x.expiresInMs}};
 }
 // Legacy metadata can be shown as a count, but never enables text requests.
 return {status:'ready',memory:{ids:[...ids],receivedAt:Date.now()}};
}
// The exact v0.2.7 backend returned this disconnected sentinel as text.
// Only recognize that literal when structuredContent is absent; never parse
// arbitrary content or extract record data from the model-facing channel.
export function memoryMetadataPayload(result:unknown):unknown {
 if(!object(result))return undefined;
 if(Object.hasOwn(result,'structuredContent'))return result.structuredContent;
 const c=result.content;
 if(Array.isArray(c)&&c.length===1&&exact(c[0],['type','text'])&&c[0].type==='text'&&c[0].text==='{"state":"disconnected"}')return {state:'disconnected'};
 return undefined;
}
export function allowedSelection(snapshot:MemorySnapshot|undefined,ids:unknown,now=performance.now()):ids is readonly string[] {
 return !!snapshot&&typeof snapshot.expiresAt==='number'&&snapshot.expiresAt>now&&Array.isArray(ids)&&ids.length>=1&&ids.length<=MEMORY_MAX_SELECTED&&new Set(ids).size===ids.length&&ids.every(id=>typeof id==='string'&&memoryId.test(id)&&snapshot.ids.includes(id));
}
export function decodeMemoryPreview(snapshot:MemorySnapshot,ids:readonly string[],result:unknown,startedAt:number,now=performance.now()):MemoryPreviewResult|undefined {
 if(!allowedSelection(snapshot,ids,now)||!object(result)||result.isError||!exact(result.structuredContent,['status','count','expiresInMs']))return;
 const s=result.structuredContent;
 if(s.status!=='ready'||s.count!==ids.length||!ttl(s.expiresInMs)||!Number.isFinite(startedAt)||startedAt>now)return;
 const expiresAt=Math.min(snapshot.expiresAt!,startedAt+s.expiresInMs);if(expiresAt<=now)return;
 if(!exact(result._meta,['memoryPreviews'])||!Array.isArray(result._meta.memoryPreviews)||result._meta.memoryPreviews.length!==ids.length)return;
 const rows:MemoryPreview[]=[];
 for(let i=0;i<ids.length;i++){
  const row=result._meta.memoryPreviews[i];
  if(!exact(row,['id','text'])||row.id!==ids[i]||typeof row.text!=='string'||!row.text.trim()||Array.from(row.text).length>180||/\p{C}/u.test(row.text))return;
  rows.push({id:ids[i],text:row.text});
 }
 return {rows,expiresAt};
}
