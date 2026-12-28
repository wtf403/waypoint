// Optional selected Notebook metadata, never credentials, sources, scores, or a
// provider call. The host must separately authorize and supply the exact
// notebook.learning.selected app-only tool response; no mount-time request.
// Build-time feature stays off until separately reviewed owner-share and app-only tool grant.
export const NOTEBOOK_LEARNING_ENABLED:boolean = false;
export type ReadSelectedNotebooks=()=>Promise<NotebookLearningProjection>;
export type NotebookCourse={id:string;title:string|null;createdAt:string|null;sourceCount:number;sourceCountTruncated:boolean;openUrl:string|null};
export type NotebookLearningProjection=
 | {status:'disconnected'|'unavailable'}
 | {status:'ready';observedAt:string;expiresAt:number;courses:NotebookCourse[]};
const object=(x:unknown):x is Record<string,unknown>=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x:unknown,keys:string[]):x is Record<string,unknown>=>object(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const boundedInt=(v:unknown,min:number,max:number):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const iso=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
const title=(v:unknown):v is string|null=>v===null||typeof v==='string'&&v.trim().length>0&&v.length<=500&&!/[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/.test(v);
const notebookLink=(v:unknown):v is string|null=>v===null||typeof v==='string'&&/^https:\/\/(?:notebook|notebooklm)\.google\.com\/notebook\/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(v)&&/^https:\/\/(?:notebook|notebooklm)\.google\.com\//.test(v);
export function decodeNotebookLearning(raw:unknown,receivedAt:number):NotebookLearningProjection{
 const unavailable:NotebookLearningProjection={status:'unavailable'};
 if(!object(raw)||raw.schemaVersion!==1||raw.kind!=='waypoint.notebook.learning')return unavailable;
 if(exact(raw,['schemaVersion','kind','status'])&&(raw.status==='disconnected'||raw.status==='unavailable'))return {status:raw.status};
 if(!exact(raw,['schemaVersion','kind','status','observedAt','expiresInMs','courses'])||raw.status!=='ready'||!iso(raw.observedAt)||!Number.isFinite(receivedAt)||!boundedInt(raw.expiresInMs,1,300000)||!Array.isArray(raw.courses)||raw.courses.length>12)return unavailable;
 const courses:NotebookCourse[]=[],ids=new Set<string>();
 for(const c of raw.courses){
   if(!exact(c,['id','kind','provider','title','createdAt','sourceCount','sourceCountTruncated','openUrl','thumbnailKind'])||typeof c.id!=='string'||!/^[a-f0-9]{64}$/.test(c.id)||ids.has(c.id)||c.kind!=='notebook'||c.provider!=='gemini-notebook'||c.thumbnailKind!=='notebook-placeholder'||!title(c.title)||!(c.createdAt===null||iso(c.createdAt))||!boundedInt(c.sourceCount,0,50)||typeof c.sourceCountTruncated!=='boolean'||!notebookLink(c.openUrl))return unavailable;
   ids.add(c.id);courses.push({id:c.id,title:c.title,createdAt:c.createdAt,sourceCount:c.sourceCount,sourceCountTruncated:c.sourceCountTruncated,openUrl:c.openUrl});
 }
 return {status:'ready',observedAt:raw.observedAt,expiresAt:receivedAt+raw.expiresInMs,courses};
}
// The actual host adapter never accepts title/date/link rows from the model
// channel. Only the explicitly authorized private app metadata envelope.
export function decodePrivateNotebookResult(result:unknown,startedAt:number,now=performance.now()):NotebookLearningProjection{
 const unavailable:NotebookLearningProjection={status:'unavailable'};
 if(!object(result)||(Object.hasOwn(result,'isError')&&result.isError!==false)||
    !Array.isArray(result.content)||result.content.length!==0||
    !exact(result.structuredContent,['status','count'])||!['ready','disconnected','unavailable'].includes(result.structuredContent.status as string)||
    !boundedInt(result.structuredContent.count,0,12)||!exact(result._meta,['notebookLearningV1'])||
    !Number.isFinite(startedAt)||startedAt<0||!Number.isFinite(now)||now<startedAt)return unavailable;
 const p=decodeNotebookLearning(result._meta.notebookLearningV1,startedAt);
 if(p.status!==result.structuredContent.status)return unavailable;
 if(p.status==='ready')return p.courses.length===result.structuredContent.count&&p.expiresAt>now?p:unavailable;
 return result.structuredContent.count===0?p:unavailable;
}
export function notebookCoursesByDate(courses:readonly NotebookCourse[]){
 // Only verified creation time gives a recency order; undated records last.
 return [...courses].sort((a,b)=>a.createdAt===null?(b.createdAt===null?0:1):b.createdAt===null?-1:Date.parse(b.createdAt)-Date.parse(a.createdAt));
}
export function displayLearningDate(value:string){
  const date=new Date(value);
  return Number.isFinite(date.getTime())?new Intl.DateTimeFormat(undefined,{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'}).format(date):null;
}
export function isDriveLink(url:string){
  try{return ['drive.google.com','docs.google.com'].includes(new URL(url).hostname)}catch{return false;}
}
