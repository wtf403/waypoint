import {decodeStudyPlans,studyResourceUrl,type StudyPlan} from './learning-study-contract';
// Learning is an owner-scoped library. URLs are opaque link metadata, never
// fetched here. Assessment can later reference a course item by stable ID.
export type LearningFolder = {id:string;title:string;version:number};
export type LearningItemKind = 'course'|'link';
export type LearningItem = {id:string;folderId:string;kind:LearningItemKind;title:string;url:string;version:number};
export type LearningLibrary = {folders:LearningFolder[];items:LearningItem[]};
export type LearningSnapshot = LearningLibrary & {observedAt:string;expiresAt:number;plans?:StudyPlan[]};
// Reserved relationship only; no assessment execution, score, UI or write API.
export type FutureAssessmentReference = {courseItemId:string;assessmentId:string};

const object=(x:unknown):x is Record<string,unknown>=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x:unknown,keys:string[]):x is Record<string,unknown>=>object(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const opaque=(x:unknown):x is string=>typeof x==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(x);
const revision=(x:unknown):x is number=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=0;
const kind=(x:unknown):x is LearningItemKind=>x==='course'||x==='link';
export function learningTitle(value:unknown,max=120):string|null{
  if(typeof value!=='string'||/[\u0000-\u001f\u007f-\u009f]/.test(value))return null;
  const s=value.trim();return s.length>0&&s.length<=max?s:null;
}
export function learningUrl(value:unknown):string|null{
  if(typeof value!=='string'||/[\u0000-\u0020\u007f]/.test(value.trim()))return null;
  const s=value.trim();if(!/^https:\/\//i.test(s)||s.includes('\\')||s.length>2048)return null;
  try{
    const url=new URL(s);
    // Never resolve, fetch, crawl, preview, redirect, interpolate or download this URL.
    // Reject credentials embedded in the link and arbitrary URI schemes.
    if(url.protocol!=='https:'||!url.hostname||url.username||url.password)return null;
    const sensitive=new Set(['password','access_token','refresh_token','id_token','client_secret','api_key','apikey','signature','x-amz-signature','authorization','auth','token']);
    if([...url.searchParams.keys()].some(k=>sensitive.has(k.toLowerCase())))return null;
    return s;
  }catch{return null;}
}
export function linkHost(url:string):string{
  // Pure local display, no DNS resolution.
  try{return new URL(url).hostname}catch{return 'Link';}
}
// A future authenticated, selected-account transport will supply these bytes.
// No such transport is wired into the v0.2.7 baseline. A malformed snapshot fails closed.
export function decodeLearningSnapshot(raw:unknown,receivedAt:number):LearningSnapshot|null{
  if(!object(raw))return null;
  const hasPlans=raw.schemaVersion===2;
  const fields=['schemaVersion','status','observedAt','expiresInMs','folders','items'];
  if(!exact(raw,hasPlans?[...fields,'plans']:fields)
      ||(!hasPlans&&raw.schemaVersion!==1)||raw.status!=='ready'||typeof raw.observedAt!=='string'
      ||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$/.test(raw.observedAt)
      ||!Number.isFinite(Date.parse(raw.observedAt))||!Number.isFinite(receivedAt)
      ||!revision(raw.expiresInMs)||raw.expiresInMs<=0||raw.expiresInMs>900000
      ||!Array.isArray(raw.folders)||raw.folders.length>100
      ||!Array.isArray(raw.items)||raw.items.length>500)return null;
  const folders:LearningFolder[]=[],items:LearningItem[]=[];
  const folderIds=new Set<string>(),itemIds=new Set<string>();
  for(const f of raw.folders){
    if(!exact(f,['id','title','version'])||!opaque(f.id)||folderIds.has(f.id)||typeof f.title!=='string'||learningTitle(f.title,80)!==f.title||!revision(f.version))return null;
    folderIds.add(f.id);folders.push({id:f.id,title:f.title as string,version:f.version});
  }
  for(const i of raw.items){
    if(!exact(i,['id','folderId','kind','title','url','version'])||!opaque(i.id)||itemIds.has(i.id)||!opaque(i.folderId)
      ||!folderIds.has(i.folderId)||!kind(i.kind)||typeof i.title!=='string'||learningTitle(i.title)!==i.title||typeof i.url!=='string'||learningUrl(i.url)!==i.url||(hasPlans&&studyResourceUrl(i.url)!==i.url)||!revision(i.version))return null;
    itemIds.add(i.id);items.push({id:i.id,folderId:i.folderId,kind:i.kind,title:i.title as string,url:i.url as string,version:i.version});
  }
  const plans=hasPlans?decodeStudyPlans(raw.plans,{folders,items}):undefined;
  if(plans===null)return null;
  const expiresAt=receivedAt+raw.expiresInMs;
  if(!Number.isFinite(expiresAt)||receivedAt<0)return null;
  return {folders,items,observedAt:raw.observedAt,expiresAt,...(plans===undefined?{}:{plans})};
}

export function fictionalLearningLibrary():LearningLibrary{
  return {
    folders:[
      {id:'example-design',title:'Design & development',version:0},
      {id:'example-languages',title:'Languages',version:0},
      {id:'example-reading',title:'Reading list',version:0},
    ],
    items:[
      {id:'example-course-1',folderId:'example-design',kind:'course',title:'Foundations of product design',url:'https://example.com/courses/product-design',version:0},
      {id:'example-link-1',folderId:'example-design',kind:'link',title:'Course notes & exercises',url:'https://example.com/course-notes',version:0},
      {id:'example-course-2',folderId:'example-languages',kind:'course',title:'Spanish essentials',url:'https://example.com/courses/spanish',version:0},
      {id:'example-link-2',folderId:'example-reading',kind:'link',title:'Introduction to distributed systems',url:'https://example.com/reading/distributed-systems',version:0},
    ],
  };
}
