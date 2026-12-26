// A selected, already authenticated library may include recorded plans in v2.
// This module validates display data only. It cannot authenticate, call a
// provider, save progress, schedule a review, or fetch a resource.
export type StudyState='not_started'|'in_progress'|'completed'|'unknown';
export type StudyStep={id:string;title:string;estimatedMinutes:number|null;state:StudyState;resourceIds:string[]};
export type StudyPlan={id:string;folderId:string;topic:string;outcome:string;version:number;steps:StudyStep[]};
export type StudyLibraryRefs={folders:ReadonlyArray<{id:string}>;items:ReadonlyArray<{id:string;folderId:string}>};
export type DraftStudyInput={topic:string;outcome:string;minutes:string;resourceTitle:string;resourceUrl:string};
export type DraftStudyPlan={topic:string;outcome:string;minutes:number;resources:ReadonlyArray<{title:string;url:string|null}>;steps:ReadonlyArray<{id:string;title:string;estimatedMinutes:number}>};
const record=(x:unknown):x is Record<string,unknown>=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x:unknown,keys:string[]):x is Record<string,unknown>=>record(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const opaque=(x:unknown):x is string=>typeof x==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(x);
const version=(x:unknown):x is number=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=0;
const estimatedMinutes=(x:unknown):x is number|null=>x===null||typeof x==='number'&&Number.isSafeInteger(x)&&x>=1&&x<=1440;
const state=(x:unknown):x is StudyState=>x==='not_started'||x==='in_progress'||x==='completed'||x==='unknown';
export function studyText(x:unknown,max:number):string|null{
  if(typeof x!=='string'||/[\u0000-\u001f\u007f-\u009f]/.test(x))return null;
  const s=x.trim();return s.length>0&&s.length<=max?s:null;
}
export function studyResourceUrl(x:unknown):string|null{
  if(typeof x!=='string')return null;
  const s=x.trim();
  // Display-only URL metadata. No credentials, raw query parameters, fragment,
  // external request or navigation. Real resource tokens never belong in UI.
  if(!/^https:\/\//i.test(s)||/[\s\u0000-\u001f\u007f-\u009f\\?#]/.test(s)||s.length>2048)return null;
  try{const u=new URL(s);return u.protocol==='https:'&&u.hostname&&!u.username&&!u.password?s:null}catch{return null}
}
export function decodeStudyPlans(raw:unknown,refs:StudyLibraryRefs):StudyPlan[]|null{
  if(!Array.isArray(raw)||raw.length>100)return null;
  const result:StudyPlan[]=[],ids=new Set<string>(),folders=new Set(refs.folders.map(f=>f.id));
  const itemFolders=new Map(refs.items.map(i=>[i.id,i.folderId]));
  let stepCount=0;
  for(const p of raw){
    if(!exact(p,['id','folderId','topic','outcome','version','steps'])||!opaque(p.id)||ids.has(p.id)||!opaque(p.folderId)||!folders.has(p.folderId)
        ||typeof p.topic!=='string'||studyText(p.topic,120)!==p.topic||typeof p.outcome!=='string'||studyText(p.outcome,240)!==p.outcome
        ||!version(p.version)||!Array.isArray(p.steps)||p.steps.length>40)return null;
    ids.add(p.id);stepCount+=p.steps.length;if(stepCount>500)return null;
    const stepIds=new Set<string>(),steps:StudyStep[]=[];
    for(const s of p.steps){
      if(!exact(s,['id','title','estimatedMinutes','state','resourceIds'])||!opaque(s.id)||stepIds.has(s.id)
          ||typeof s.title!=='string'||studyText(s.title,120)!==s.title||!estimatedMinutes(s.estimatedMinutes)||!state(s.state)
          ||!Array.isArray(s.resourceIds)||s.resourceIds.length>20)return null;
      const resourceIds:string[]=[],seen=new Set<string>();
      for(const id of s.resourceIds){
        if(!opaque(id)||seen.has(id)||itemFolders.get(id)!==p.folderId)return null;
        seen.add(id);resourceIds.push(id);
      }
      stepIds.add(s.id);steps.push({id:s.id,title:s.title,estimatedMinutes:s.estimatedMinutes,state:s.state,resourceIds});
    }
    result.push({id:p.id,folderId:p.folderId,topic:p.topic,outcome:p.outcome,version:p.version,steps});
  }
  return result;
}
export function studyProgress(steps:ReadonlyArray<Pick<StudyStep,'state'>>){
  const complete=steps.filter(s=>s.state==='completed').length;
  const unknown=steps.filter(s=>s.state==='unknown').length;
  const total=steps.length;
  // Unknown steps are not silently considered incomplete. Percentages are
  // withheld when not all recorded states are known, including an empty plan.
  return {complete,unknown,total,percent:total>0&&unknown===0?Math.round(100*complete/total):null};
}
export function createDraftStudyPlan(input:DraftStudyInput):DraftStudyPlan|null{
  const topic=studyText(input.topic,120),outcome=studyText(input.outcome,240);
  if(!topic||!outcome||!/^\d{1,3}$/.test(input.minutes.trim()))return null;
  const minutes=Number(input.minutes.trim());if(minutes<15||minutes>240)return null;
  const title=input.resourceTitle.trim()?studyText(input.resourceTitle,120):null;
  const url=input.resourceUrl.trim()?studyResourceUrl(input.resourceUrl):null;
  if(input.resourceTitle.trim()&&!title||input.resourceUrl.trim()&&(!url||!title))return null;
  const review=Math.floor(minutes*.4),practice=Math.floor(minutes*.4),check=minutes-review-practice;
  return {topic,outcome,minutes,resources:title?[{title,url}]:[],steps:[
    {id:'review',title:'Review material and identify key ideas',estimatedMinutes:review},
    {id:'practice',title:'Practice explaining or applying the ideas',estimatedMinutes:practice},
    {id:'check',title:'Check understanding and note the next question',estimatedMinutes:check}
  ]};
}
