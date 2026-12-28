// Independent optional owner-authored review, never calculated from other services.
export const lifeAreas=[['health','Health'],['mind','Mind'],['career','Career'],['money','Money'],['learning','Study'],['partner','Love'],['family','Family'],['friends','Friends'],['home','Home'],['rest','Rest'],['community','Community'],['purpose','Purpose']] as const;
export type AreaId=typeof lifeAreas[number][0];
export type Horizon='near'|'year'|'multi-year';
export type GoalPlan=Readonly<{goalId:number;areaId:AreaId|null;horizon:Horizon|null}>;
export type LifeReview=Readonly<{date:string;ratings:Readonly<Record<AreaId,number|null>>}>;
export type LifeProjection=Readonly<{review:LifeReview|null;plans:readonly GoalPlan[]}>;
export const areaLabel=(id:AreaId)=>lifeAreas.find(a=>a[0]===id)?.[1];
export const horizonLabel=(h:Horizon)=>h==='near'?'Near term':h==='year'?'This year':'Long term';
const exact=(v:unknown,keys:string[]):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const date=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
export function decodeLifeProjection(input:unknown):LifeProjection|null{
 if(!exact(input,['schemaVersion','kind','status','review','plans'])||input.schemaVersion!==1||input.kind!=='waypoint.goals.life-areas'||input.status!=='ready'||!Array.isArray(input.plans)||input.plans.length>120)return null;
 let review:LifeReview|null=null;
 if(input.review!==null){
  const r=input.review;if(!exact(r,['date','ratings'])||!date(r.date)||!exact(r.ratings,lifeAreas.map(a=>a[0])))return null;
  // Detach the validated snapshot from the transport object; an earlier
  // dated review must not change if the caller later mutates its input.
  const ratings={...r.ratings};
  if(!Object.values(ratings).some(v=>v!==null)||Object.values(ratings).some(v=>v!==null&&(typeof v!=='number'||!Number.isInteger(v)||v<1||v>10)))return null;
  review=Object.freeze({date:r.date,ratings:Object.freeze(ratings) as LifeReview['ratings']});
 }
 const ids=new Set<number>(),plans:GoalPlan[]=[];
 for(const p of input.plans){
  if(!exact(p,['goalId','areaId','horizon'])||typeof p.goalId!=='number'||!Number.isSafeInteger(p.goalId)||p.goalId<=0||ids.has(p.goalId)||(p.areaId!==null&&!lifeAreas.some(a=>a[0]===p.areaId))||!(p.horizon===null||p.horizon==='near'||p.horizon==='year'||p.horizon==='multi-year'))return null;
  ids.add(p.goalId);plans.push(Object.freeze({goalId:p.goalId,areaId:p.areaId as AreaId|null,horizon:p.horizon as Horizon|null}));
 }
 return Object.freeze({review,plans:Object.freeze(plans)});
}


// Pure projection only. No actual caller or access is enabled here: the future
// gateway must independently authorize the owner-selected read before passing
// this internal selection mode. The mode itself is not an authorization proof.
export function projectSelectedLifeAreas(input:unknown,mode:'off'|'owner-selected'='off'):LifeProjection|null{
 return mode==='owner-selected'?decodeLifeProjection(input):null;
}
// The actual radar consumes this model. Missing ratings remain null and an
// incomplete review draws only adjacent, explicitly rated edges.
export function lifeRadarModel(review:LifeReview|null){
 const values=lifeAreas.map(([id])=>review?.ratings[id]??null);
 return {values,complete:values.every(v=>v!==null),adjacent:values.map((v,i)=>v!==null&&values[(i+1)%values.length]!==null)};
}
