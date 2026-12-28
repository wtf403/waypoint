// Fictional standalone example only; no owner, provider or transport writes.
import {decode,type Result} from './contracts';
import {decodeLifeProjection,lifeAreas,type AreaId,type Horizon,type LifeReview,type LifeProjection} from './goals-life';
import type {Milestone} from './goals-contract';
import type {TileSummary} from './home-overview';
export type DemoGoal={id:number;title:string;targetDate:string|null;areaId:AreaId|null;horizon:Horizon|null;milestones:Milestone[]};
export type DemoGoalsState={version:1;review:LifeReview;goals:DemoGoal[]};
const ms=(id:number,title:string,completionCriterion:string,done=false):Milestone=>({id,title,completionCriterion,done,dueDate:null});
export function initialDemoGoals():DemoGoalsState{return {version:1,review:{date:'2026-12-25',ratings:{health:7,mind:6,career:8,money:5,learning:8,partner:6,family:7,friends:5,home:8,rest:4,community:6,purpose:7}},goals:[
 {id:1,title:'Learn conversational Spanish',targetDate:'2028-06-30',areaId:'learning',horizon:'multi-year',milestones:[ms(11,'Finish a beginner course','Complete the selected lessons',true),ms(12,'Read a short book','Finish a first graded reader',true),ms(13,'Hold a conversation','Complete a 15-minute practice conversation'),ms(14,'Pass a proficiency check','Complete a personal assessment')]},
 {id:2,title:'Build a research portfolio',targetDate:'2029-03-31',areaId:'career',horizon:'multi-year',milestones:[ms(21,'Choose a research question','Write a one-page outline',true),ms(22,'Build a prototype','Publish a documented local demo'),ms(23,'Write a case study','Summarize evidence and limitations')]},
 {id:3,title:'Plan a weekend hike',targetDate:'2027-01-31',areaId:'rest',horizon:'near',milestones:[ms(31,'Pick a trail','Choose a route',true),ms(32,'Set a day','Confirm a date with the group')]},
 {id:4,title:'Build an emergency fund',targetDate:'2027-12-31',areaId:'money',horizon:'year',milestones:[ms(41,'Set a savings target','Record the budget',true),ms(42,'Make monthly deposits','Review documented savings'),ms(43,'Review the balance','Compare with the target')]},
 {id:5,title:'Write a short story',targetDate:'2027-09-01',areaId:'purpose',horizon:'year',milestones:[ms(51,'Outline the story','Write a scene plan',true),ms(52,'Complete the first draft','Save a draft',true),ms(53,'Revise and finish','Save the final version')]}
 ]}}
const exact=(v:unknown,keys:string[]):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const id=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>0&&v<=1_000_000;
const label=(v:unknown,max:number):v is string=>typeof v==='string'&&v.length<=max&&v.trim().length>0;
const date=(v:unknown):v is string|null=>v===null||typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const area=(v:unknown):v is AreaId|null=>v===null||lifeAreas.some(a=>a[0]===v);
const horizon=(v:unknown):v is Horizon|null=>v===null||v==='near'||v==='year'||v==='multi-year';
export const counts=(g:DemoGoal)=>{const done=g.milestones.filter(m=>m.done).length,total=g.milestones.length;return {done,total,percent:total?Math.floor(100*done/total):0}};
export function demoGoalResult(s:DemoGoalsState):Result{
 const items=s.goals.map(g=>({...{id:g.id,title:g.title,targetDate:g.targetDate,status:'active'},milestones:{...counts(g),items:g.milestones,nextId:g.milestones.find(m=>!m.done)?.id??null,canComplete:false}}));
 return decode('goals',{status:'ready',schemaVersion:2,view:'goals',day:s.review.date,timeZone:'UTC',data:{items,truncated:false}});
}
export function demoGoalLife(s:DemoGoalsState):LifeProjection{
 return {review:s.review,plans:s.goals.map(g=>({goalId:g.id,areaId:g.areaId,horizon:g.horizon}))};
}
export function demoGoalTile(s:DemoGoalsState, now=performance.now()):TileSummary{
 return {value:s.goals.length+' active',detail:'Fictional goals',expiresAt:now+900000,items:s.goals.map(g=>{const c=counts(g);return {title:g.title,detail:c.total?c.done+' / '+c.total+' milestones':'No milestones',...(c.total?{progress:c.percent}:{})}})};
}
export function decodeDemoGoals(input:unknown):DemoGoalsState|null{
 if(!exact(input,['version','review','goals'])||input.version!==1||!Array.isArray(input.goals)||input.goals.length>30)return null;
 const seen=new Set<number>(),msIds=new Set<number>(),goals:DemoGoal[]=[];
 for(const g of input.goals){
  if(!exact(g,['id','title','targetDate','areaId','horizon','milestones'])||!id(g.id)||seen.has(g.id)||!label(g.title,120)||!date(g.targetDate)||!area(g.areaId)||!horizon(g.horizon)||!Array.isArray(g.milestones)||g.milestones.length>30)return null;
  seen.add(g.id);const milestones:Milestone[]=[];
  for(const m of g.milestones){
   if(!exact(m,['id','title','completionCriterion','done','dueDate'])||!id(m.id)||msIds.has(m.id)||!label(m.title,120)||!label(m.completionCriterion,160)||typeof m.done!=='boolean'||!date(m.dueDate))return null;
   msIds.add(m.id);milestones.push({id:m.id,title:m.title.trim(),completionCriterion:m.completionCriterion.trim(),done:m.done,dueDate:m.dueDate});
  }
  goals.push({id:g.id,title:g.title.trim(),targetDate:g.targetDate,areaId:g.areaId,horizon:g.horizon,milestones});
 }
 const life=decodeLifeProjection({schemaVersion:1,kind:'waypoint.goals.life-areas',status:'ready',review:input.review,plans:goals.map(g=>({goalId:g.id,areaId:g.areaId,horizon:g.horizon}))});
 if(!life?.review)return null;
 const state:DemoGoalsState={version:1,review:life.review,goals};
 return demoGoalResult(state).status==='ready'?state:null;
}
const nextID=(values:number[])=>Math.max(0,...values)+1;
export function addDemoGoal(s:DemoGoalsState,title:string,first=''):DemoGoalsState|null{
 const g:DemoGoal={id:nextID(s.goals.map(x=>x.id)),title:title.trim(),targetDate:null,areaId:null,horizon:null,milestones:first.trim()?[ms(nextID(s.goals.flatMap(x=>x.milestones.map(m=>m.id))),first.trim().slice(0,120),first.trim().slice(0,160))]:[]};
 return decodeDemoGoals({...s,goals:[g,...s.goals]});
}
export function replaceDemoGoal(s:DemoGoalsState,g:DemoGoal):DemoGoalsState|null{
 if(!s.goals.some(x=>x.id===g.id))return null;
 return decodeDemoGoals({...s,goals:s.goals.map(x=>x.id===g.id?g:x)});
}
export function newDemoMilestone(s:DemoGoalsState,g:DemoGoal,title:string,criterion:string):DemoGoal|null{
 if(!label(title.trim(),120)||!label(criterion.trim(),160)||g.milestones.length>=30)return null;
 return {...g,milestones:[...g.milestones,ms(nextID([...s.goals.flatMap(x=>x.milestones.map(m=>m.id)),...g.milestones.map(m=>m.id)]),title.trim(),criterion.trim())]};
}
export function rateDemoArea(s:DemoGoalsState,areaId:AreaId,value:number):DemoGoalsState|null{
 if(!area(areaId)||areaId===null||!Number.isInteger(value)||value<1||value>10)return null;
 return decodeDemoGoals({...s,review:{...s.review,ratings:{...s.review.ratings,[areaId]:value}}});
}
