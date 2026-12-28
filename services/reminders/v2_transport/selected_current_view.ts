// Parked source-only decoder for CurrentSelectedListReader/project_current_view.
// Deliberately NOT a V1 tasks/habits decoder, V3 account reader, tool registration,
// write adapter or authorization check. The future reviewed app composition
// must supply independently authorized, exact selected-list aliases and zone.
export type RecordGroup='overdue'|'today'|'upcoming'|'undated';
export type Repeat=Readonly<{kind:'linked-rule';frequency:'daily'|'weekly'|'monthly'|'yearly'|'hourly';interval:number}>;
type CurrentRecord=Readonly<{
  key:string;title:string;dueDate:string|null;dueSource:'provider-record'|'unavailable';
  recordGroup:RecordGroup;recordCompleted:boolean;recordCompletedAt:string|null;
  completionSource:'provider-record-only';recurrence:Repeat|null;
}>;
export type CurrentNode=Readonly<CurrentRecord&{parentKey:string|null}>;
export type CurrentRow=Readonly<CurrentRecord&{listKey:string;listTitle:string}>;
export type CurrentList=Readonly<{key:string;title:string;nodes:readonly CurrentNode[]}>;
export type CurrentTree=Readonly<{schemaVersion:2;kind:'verified-selected-list-current-record-graph';observation:'current-provider-records';coverage:'unknown';occurrenceCoverage:'unknown';lists:readonly CurrentList[]}>;
type CurrentReady=Readonly<{
  status:'ready';observedAt:string;timeZone:string;day:string;expiresAt:number;
  receivedAt:number;receivedWallAt:number;wallExpiresAt:number;
  observation:'current-provider-records';coverage:'unknown';occurrenceCoverage:'unknown';
  rows:readonly CurrentRow[];truncated:boolean;tree?:CurrentTree;
}>;
export type CurrentView=Readonly<{status:'unavailable'|'stale'}>|CurrentReady;
const UNAVAILABLE=Object.freeze({status:'unavailable'} as const);
const STALE=Object.freeze({status:'stale'} as const);
// The frozen detached object is the lease identity. Watermarks are private
// numbers only, not caller-controlled fields or persisted record data.
const leases=new WeakMap<CurrentReady,{mono:number;wall:number;valid:boolean}>();
export type CurrentViewContext={
  selectedScope:readonly string[];homeTimeZone:string;
  // startedAt and receivedAt MUST be the same monotonic clock used by the
  // actual app request; wallNow is current Unix epoch milliseconds.
  startedAt:number;receivedAt:number;wallNow:number;
};
type Obj=Record<string,unknown>;
const obj=(x:unknown):x is Obj=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x:unknown,fields:readonly string[]):x is Obj=>obj(x)&&Object.keys(x).length===fields.length&&fields.every(k=>Object.hasOwn(x,k));
const listAlias=(x:unknown):x is string=>typeof x==='string'&&/^list-[0-9a-f]{64}$/.test(x);
const taskAlias=(x:unknown):x is string=>typeof x==='string'&&/^task-[0-9a-f]{64}$/.test(x);
const text=(x:unknown):x is string=>typeof x==='string'&&x.length>0&&x.length<=256&&!/[\u0000-\u001f\u007f]/.test(x);
const civil=(x:unknown):x is string=>{
  if(typeof x!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(x)||x.startsWith('0000'))return false;
  const d=new Date(x+'T00:00:00Z');
  return Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===x;
};
const stamp=(x:unknown):x is string=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(x)&&civil(x.slice(0,10))&&Number(x.slice(11,13))<24&&Number(x.slice(14,16))<60&&Number(x.slice(17,19))<60&&Number.isFinite(Date.parse(x));
function homeDay(time:number,zone:string):string|null{
  if(!Number.isFinite(time)||typeof zone!=='string'||!zone.length||zone.length>80)return null;
  try{
    const parts=new Intl.DateTimeFormat('en-US',{timeZone:zone,calendar:'gregory',numberingSystem:'latn',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(time));
    const get=(k:string)=>parts.find(x=>x.type===k)?.value;
    const y=get('year'),m=get('month'),d=get('day');
    if(y===undefined||m===undefined||d===undefined)return null;
    const day=y.padStart(4,'0')+'-'+m+'-'+d;
    return civil(day)?day:null;
  }catch{return null}
}
function repeat(x:unknown):Repeat|null|undefined{
  if(x===null)return null;
  if(!exact(x,['kind','frequency','interval'])||x.kind!=='linked-rule'||
    !(x.frequency==='daily'||x.frequency==='weekly'||x.frequency==='monthly'||x.frequency==='yearly'||x.frequency==='hourly')||
    typeof x.interval!=='number'||!Number.isInteger(x.interval)||x.interval<1||x.interval>10000)return;
  return Object.freeze({kind:'linked-rule',frequency:x.frequency,interval:x.interval});
}
const RECORD=['key','title','dueDate','dueSource','recordGroup','recordCompleted','recordCompletedAt','completionSource','recurrence'] as const;
function record(raw:Obj,day:string):CurrentRecord|null{
  if(!taskAlias(raw.key)||!text(raw.title)||!(raw.dueDate===null||civil(raw.dueDate))||typeof raw.recordCompleted!=='boolean'||
    !(raw.recordCompletedAt===null||raw.recordCompleted&&stamp(raw.recordCompletedAt))||raw.completionSource!=='provider-record-only')return null;
  const dueDate=raw.dueDate as string|null;
  const group:RecordGroup=dueDate===null?'undated':dueDate<day?'overdue':dueDate===day?'today':'upcoming';
  const dueSource=dueDate===null?'unavailable':'provider-record';
  if(raw.recordGroup!==group||raw.dueSource!==dueSource)return null;
  const recurrence=repeat(raw.recurrence);if(recurrence===undefined)return null;
  return Object.freeze({key:raw.key,title:raw.title,dueDate,dueSource,recordGroup:group,recordCompleted:raw.recordCompleted,
    recordCompletedAt:raw.recordCompletedAt as string|null,completionSource:'provider-record-only',recurrence});
}
// Match Python's Unicode code-point ordering; do not use localeCompare or
// infer any occurrence from recurrence labels.
function lexical(a:string,b:string):number{
  const aa=Array.from(a),bb=Array.from(b);
  for(let i=0;i<Math.min(aa.length,bb.length);i++){
    const x=aa[i].codePointAt(0)!,y=bb[i].codePointAt(0)!;
    if(x!==y)return x-y;
  }
  return aa.length-bb.length;
}
const rank:Record<RecordGroup,number>={overdue:0,today:1,upcoming:2,undated:3};
function order(a:CurrentRow,b:CurrentRow):number{
  return rank[a.recordGroup]-rank[b.recordGroup]||lexical(a.dueDate??'',b.dueDate??'')||
    lexical(a.listTitle,b.listTitle)||lexical(a.title,b.title)||lexical(a.key,b.key);
}
function equalRow(a:CurrentRow,b:CurrentRow):boolean{
  return a.key===b.key&&a.title===b.title&&a.dueDate===b.dueDate&&a.dueSource===b.dueSource&&a.recordGroup===b.recordGroup&&
    a.recordCompleted===b.recordCompleted&&a.recordCompletedAt===b.recordCompletedAt&&a.completionSource===b.completionSource&&
    a.listKey===b.listKey&&a.listTitle===b.listTitle&&(a.recurrence===null?b.recurrence===null:
      b.recurrence!==null&&a.recurrence.kind===b.recurrence.kind&&a.recurrence.frequency===b.recurrence.frequency&&a.recurrence.interval===b.recurrence.interval);
}
// Exact equivalent of the reviewed backend's json.dumps(...,ensure_ascii=True)
// byte length for the validated JSON-only structure (including separators).
function asciiSize(value:unknown):number{
  if(typeof value==='string'){const encoded=JSON.stringify(value);return typeof encoded==='string'?encoded.replace(/[\u007f-\uffff]/g,'\\u0000').length:Number.POSITIVE_INFINITY;}
  if(Array.isArray(value))return 2+Math.max(0,value.length-1)*2+value.reduce((sum,x)=>sum+asciiSize(x),0);
  if(obj(value)){
    const entries=Object.entries(value);
    return 2+Math.max(0,entries.length-1)*2+entries.reduce((sum,[k,v])=>sum+asciiSize(k)+2+asciiSize(v),0);
  }
  const encoded=JSON.stringify(value);return typeof encoded==='string'?encoded.length:Number.POSITIVE_INFINITY;
}
function decodeTree(value:unknown,scope:Set<string>,day:string,flat:CurrentRow[],truncated:boolean):CurrentTree|null{
  if(!exact(value,['schemaVersion','kind','observation','coverage','occurrenceCoverage','lists'])||
    value.schemaVersion!==2||value.kind!=='verified-selected-list-current-record-graph'||value.observation!=='current-provider-records'||
    value.coverage!=='unknown'||value.occurrenceCoverage!=='unknown'||!Array.isArray(value.lists)||value.lists.length!==scope.size||scope.size>30)return null;
  const lists:CurrentList[]=[],listKeys=new Set<string>(),taskKeys=new Set<string>(),open:CurrentRow[]=[];
  for(const list of value.lists){
    if(!exact(list,['key','title','nodes'])||!listAlias(list.key)||!scope.has(list.key)||listKeys.has(list.key)||!text(list.title)||
      !Array.isArray(list.nodes)||list.nodes.length>120)return null;
    listKeys.add(list.key);
    const nodes:CurrentNode[]=[],byKey=new Map<string,CurrentNode>();
    for(const raw of list.nodes){
      if(!exact(raw,[...RECORD,'parentKey'])||!(raw.parentKey===null||taskAlias(raw.parentKey)))return null;
      const node=record(raw,day);if(node===null||taskKeys.has(node.key)||taskKeys.size>=120)return null;
      const next:CurrentNode=Object.freeze({...node,parentKey:raw.parentKey as string|null});
      taskKeys.add(next.key);byKey.set(next.key,next);nodes.push(next);
      if(!next.recordCompleted)open.push({...node,listKey:list.key,listTitle:list.title});
    }
    for(const node of nodes){
      const seen=new Set([node.key]);let parent=node.parentKey;
      while(parent!==null){
        if(seen.size>8||seen.has(parent))return null;
        const p=byKey.get(parent);if(p===undefined)return null;seen.add(parent);parent=p.parentKey;
      }
    }
    lists.push(Object.freeze({key:list.key,title:list.title,nodes:Object.freeze(nodes)}));
  }
  open.sort(order);
  if(truncated!==(open.length>30)||flat.length!==Math.min(open.length,30)||flat.some((row,i)=>!equalRow(row,open[i])))return null;
  // The backend omits oversized/partial graphs instead of claiming they are complete.
  const graph:CurrentTree=Object.freeze({schemaVersion:2,kind:'verified-selected-list-current-record-graph',observation:'current-provider-records',coverage:'unknown',occurrenceCoverage:'unknown',lists:Object.freeze(lists)});
  return asciiSize(graph)<=65536?graph:null;
}
export function decodeSelectedCurrentView(value:unknown,context:CurrentViewContext):CurrentView{
  try{
    if(!exact(value,['schemaVersion','view','items','aggregate'])||value.schemaVersion!==2||value.view!=='reminders-current'||
      !exact(value.aggregate,['status'])||value.aggregate.status!=='unavailable')return UNAVAILABLE;
    if(!context||!Array.isArray(context.selectedScope)||context.selectedScope.length<1||context.selectedScope.length>64||
      !context.selectedScope.every(listAlias)||new Set(context.selectedScope).size!==context.selectedScope.length||
      !Number.isFinite(context.startedAt)||!Number.isFinite(context.receivedAt)||context.startedAt<0||context.receivedAt<context.startedAt)
      return UNAVAILABLE;
    const scope=new Set(context.selectedScope),items=value.items;
    if(exact(items,['status'])&&(items.status==='unavailable'||items.status==='stale'))return items.status==='stale'?STALE:UNAVAILABLE;
    const keys=['status','observedAt','timeZone','expiresInMs','observation','coverage','occurrenceCoverage','rows','truncated'];
    if(!obj(items)||!exact(items,Object.hasOwn(items,'tree')?[...keys,'tree']:keys)||items.status!=='ready'||
      !stamp(items.observedAt)||items.timeZone!==context.homeTimeZone||items.observation!=='current-provider-records'||items.coverage!=='unknown'||
      items.occurrenceCoverage!=='unknown'||typeof items.expiresInMs!=='number'||!Number.isInteger(items.expiresInMs)||items.expiresInMs<1||items.expiresInMs>60000||
      !Array.isArray(items.rows)||items.rows.length>30||typeof items.truncated!=='boolean'||(items.truncated&&items.rows.length!==30))
      return UNAVAILABLE;
    const requestExpiresAt=context.startedAt+items.expiresInMs;
    const observed=Date.parse(items.observedAt),day=homeDay(observed,context.homeTimeZone),nowDay=homeDay(context.wallNow,context.homeTimeZone);
    if(day===null||nowDay===null||observed>context.wallNow||!Number.isFinite(requestExpiresAt))return UNAVAILABLE;
    // A monotonic clock/timer can pause during sleep. Independently cap even
    // the supplied TTL by the original observation age, then bind the same
    // remaining budget to both clocks. Never refresh either deadline.
    const wallRemaining=observed+60000-context.wallNow;
    const expiresAt=Math.min(requestExpiresAt,context.receivedAt+wallRemaining);
    const wallExpiresAt=context.wallNow+expiresAt-context.receivedAt;
    if(expiresAt<=context.receivedAt||wallExpiresAt<=context.wallNow||day!==nowDay)return STALE;
    const rows:CurrentRow[]=[],seen=new Set<string>(),titles=new Map<string,string>();
    for(const raw of items.rows){
      if(!exact(raw,[...RECORD,'listKey','listTitle'])||!listAlias(raw.listKey)||!scope.has(raw.listKey)||!text(raw.listTitle))return UNAVAILABLE;
      const priorTitle=titles.get(raw.listKey);
      if(priorTitle!==undefined&&priorTitle!==raw.listTitle)return UNAVAILABLE;
      titles.set(raw.listKey,raw.listTitle);
      const node=record(raw,day);
      if(node===null||node.recordCompleted||seen.has(node.key))return UNAVAILABLE;
      const row:CurrentRow=Object.freeze({...node,listKey:raw.listKey,listTitle:raw.listTitle});
      if(rows.length&&order(rows[rows.length-1],row)>0)return UNAVAILABLE;
      seen.add(node.key);rows.push(row);
    }
    const graph=Object.hasOwn(items,'tree')?decodeTree(items.tree,scope,day,rows,items.truncated):undefined;
    if(graph===null)return UNAVAILABLE;
    const ready:CurrentReady=Object.freeze({status:'ready',observedAt:items.observedAt,timeZone:context.homeTimeZone,day,expiresAt,
      receivedAt:context.receivedAt,receivedWallAt:context.wallNow,wallExpiresAt,
      observation:'current-provider-records',coverage:'unknown',occurrenceCoverage:'unknown',
      rows:Object.freeze(rows),truncated:items.truncated,...(graph===undefined?{}:{tree:graph})});
    leases.set(ready,{mono:context.receivedAt,wall:context.wallNow,valid:true});
    return ready;
  }catch{return UNAVAILABLE}
}

// Future authenticated UI must discard record payload when this check fails,
// including before rendering and on visibility/focus/pageshow/resume. Use
// trusted current clocks; a detached copy, any rollback below the previous
// successful high-watermark, expiry or day rollover permanently fails the
// original lease. Never re-decode a captured response to renew it.
export function selectedCurrentViewFresh(view:CurrentView,monotonicNow:number,wallNow:number):boolean{
  if(!view||view.status!=='ready')return false;
  const lease=leases.get(view);if(lease===undefined||!lease.valid)return false;
  if(!Number.isFinite(monotonicNow)||!Number.isFinite(wallNow)||
    monotonicNow<lease.mono||monotonicNow>=view.expiresAt||wallNow<lease.wall||wallNow>=view.wallExpiresAt||
    homeDay(wallNow,view.timeZone)!==view.day){lease.valid=false;return false}
  lease.mono=monotonicNow;lease.wall=wallNow;
  return true;
}
