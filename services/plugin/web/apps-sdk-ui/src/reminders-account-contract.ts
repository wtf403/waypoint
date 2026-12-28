import type {ReminderNode,ReminderGroup} from './reminders-tree';
export type AccountRemindersAccess='off'|'read';
// Separately reviewed build policy only, NOT a grant. Existing selected-list
// deployments remain exact. Never enable without approved v3 gateway/service.
const ACCESS:AccountRemindersAccess='off';
export function deployedAccountRemindersAccess():AccountRemindersAccess{return ACCESS}
export type AccountList={key:string;title:string};
export type AccountCatalog={expiresAt:number;lists:AccountList[]};
export type AccountReminderNode=ReminderNode&{recordCompletedAt:string|null;repeatLabel:string|null};
export type AccountCurrentList={key:string;title:string;expiresAt:number;day:string;timeZone:string;nodes:AccountReminderNode[]};
const obj=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==='object'&&!Array.isArray(v);
const exact=(v:unknown,keys:string[]):v is Record<string,unknown>=>obj(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export const accountListAlias=(v:unknown):v is string=>typeof v==='string'&&/^list-[a-f0-9]{64}$/.test(v);
const taskAlias=(v:unknown):v is string=>typeof v==='string'&&/^task-[a-f0-9]{64}$/.test(v);
const text=(v:unknown):v is string=>typeof v==='string'&&v.length>0&&v.length<=256&&!/[\u0000-\u001f\u007f]/.test(v);
const expires=(v:unknown,started:number)=>typeof v==='number'&&Number.isInteger(v)&&v>0&&v<=60000&&Number.isFinite(started)&&started>=0&&started<=performance.now()&&started+v>performance.now()?started+v:undefined;
const civil=(v:unknown):v is string=>{if(typeof v!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(v))return false;const d=new Date(v+'T00:00:00Z');return Number.isFinite(d.valueOf())&&d.toISOString().slice(0,10)===v};
const stamp=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(v)&&civil(v.slice(0,10))&&Number.isFinite(Date.parse(v))&&Number(v.slice(11,13))<24&&Number(v.slice(14,16))<60&&Number(v.slice(17,19))<60;
function timezone(v:unknown):v is string{if(typeof v!=='string'||v.length>80)return false;try{new Intl.DateTimeFormat('en',{timeZone:v});return true}catch{return false}}
export function decodeAccountCatalog(v:unknown,started:number):AccountCatalog|null{
 if(!exact(v,['schemaVersion','status','kind','coverage','expiresInMs','lists'])||v.schemaVersion!==3||v.status!=='ready'||v.kind!=='owner-private-reminders-catalog'||v.coverage!=='unknown'||!Array.isArray(v.lists)||v.lists.length>256)return null;
 const expiresAt=expires(v.expiresInMs,started);if(expiresAt===undefined)return null;
 const lists:AccountList[]=[],keys=new Set<string>();for(const row of v.lists){if(!exact(row,['listAlias','title'])||!accountListAlias(row.listAlias)||keys.has(row.listAlias)||!text(row.title))return null;keys.add(row.listAlias);lists.push({key:row.listAlias,title:row.title})}
 return {expiresAt,lists};
}
function repeat(v:unknown):string|null|undefined{
 if(v===null)return null;if(!exact(v,['kind','frequency','interval'])||v.kind!=='linked-rule'||typeof v.frequency!=='string'||!Object.hasOwn({daily:1,weekly:1,monthly:1,yearly:1,hourly:1},v.frequency)||typeof v.interval!=='number'||!Number.isInteger(v.interval)||v.interval<1||v.interval>10000)return undefined;
 const unit=({daily:'day',weekly:'week',monthly:'month',yearly:'year',hourly:'hour'} as Record<string,string>)[v.frequency];return v.interval===1?`Repeats every ${unit}`:`Repeats every ${v.interval} ${unit}s`;
}
export function decodeAccountCurrentList(v:unknown,started:number,expectedAlias:string):AccountCurrentList|null{
 if(!exact(v,['schemaVersion','status','kind','listAlias','title','expiresInMs','currentRecords','day','timeZone'])||v.schemaVersion!==3||v.status!=='ready'||v.kind!=='owner-private-reminders-current-list'||!accountListAlias(v.listAlias)||v.listAlias!==expectedAlias||!text(v.title)||!civil(v.day)||!timezone(v.timeZone))return null;
 const expiresAt=expires(v.expiresInMs,started);if(expiresAt===undefined)return null;
 const d=v.currentRecords;if(!exact(d,['schema_version','status','observation','coverage','occurrence_coverage','items'])||d.schema_version!==2||d.status!=='ready'||d.observation!=='current-provider-records'||d.coverage!=='unknown'||d.occurrence_coverage!=='unknown'||!Array.isArray(d.items)||d.items.length>200)return null;
 const byKey=new Map<string,AccountReminderNode>();
 for(const r of d.items){if(!exact(r,['id','list_id','title','due_date','completed','completed_at','parent_id','recurrence','due_source','completion_source'])||!taskAlias(r.id)||byKey.has(r.id)||r.list_id!==expectedAlias||!text(r.title)||typeof r.completed!=='boolean'||!(r.due_date===null||civil(r.due_date))||!(r.parent_id===null||taskAlias(r.parent_id))||!(r.completed_at===null||r.completed&&stamp(r.completed_at))||r.completion_source!=='provider-record-only'||r.due_source!==(r.due_date===null?'unavailable':'provider-record'))return null;
 const repeatLabel=repeat(r.recurrence);if(repeatLabel===undefined)return null;
 const group:ReminderGroup=r.due_date===null?'undated':r.due_date<v.day?'overdue':r.due_date===v.day?'today':'upcoming';
 byKey.set(r.id,{key:r.id,parentKey:r.parent_id as string|null,title:r.title,dueDate:r.due_date as string|null,done:r.completed,group,recordCompletedAt:r.completed_at as string|null,repeatLabel});}
 for(const n of byKey.values()){const seen=new Set([n.key]);let parent=n.parentKey;while(parent!==null){if(seen.size>8||seen.has(parent))return null;const p=byKey.get(parent);if(!p)return null;seen.add(parent);parent=p.parentKey}}
 return {key:v.listAlias,title:v.title,expiresAt,day:v.day,timeZone:v.timeZone,nodes:[...byKey.values()]};
}

// The V3 result is app-only: model-visible structuredContent contains only a
// generic status and content is empty. Never unwrap legacy/duplicated rows,
// even if a host also supplies apparently valid private metadata. An actual
// app-only tool/client grant must still be enforced by the server/host.
function privateAccountWire(v:unknown):unknown{
 if(!obj(v)||!exact(v,['content','structuredContent','_meta',...['isError','resultType'].filter(k=>Object.hasOwn(v,k))])||
    (Object.hasOwn(v,'isError')&&v.isError!==false)||(Object.hasOwn(v,'resultType')&&v.resultType!=='complete')||
    !Array.isArray(v.content)||v.content.length!==0||!exact(v.structuredContent,['status'])||v.structuredContent.status!=='ready'||
    !exact(v._meta,['remindersAccountV3']))return null;
 return v._meta.remindersAccountV3;
}
export function decodePrivateAccountCatalogResult(v:unknown,started:number):AccountCatalog|null{
 return decodeAccountCatalog(privateAccountWire(v),started);
}
export function decodePrivateAccountCurrentListResult(v:unknown,started:number,alias:string):AccountCurrentList|null{
 return decodeAccountCurrentList(privateAccountWire(v),started,alias);
}
