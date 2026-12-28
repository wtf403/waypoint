import type {Result,View} from './contracts';
import {linkHost} from './learning-contract';
import {decodeOwnerBrowserRecentRows,rowDate,MEMORY_OWNER_BROWSER_RECENT_ENABLED,type OwnerBrowserMemoryWindow} from './memory-selected';
import {coveredBy,inZone,itemsOn,type CalendarSnapshot} from './calendar-contract';
export type TileKey=Exclude<View,'today'>;
export type TileItem={title:string;detail:string;kind?:"event"|"reminder";when?:string;location?:string;progress?:number;metric?:{value:string;ratio?:number;kind:"sleep"|"recovery"|"strain"}};
export type TileSummary={value:string;detail:string;expiresAt:number;items?:readonly TileItem[]};
export type TileSummaries=Partial<Record<TileKey,TileSummary>>;
export const tileLabels:Record<TileKey,string>={tasks:'Reminders',goals:'Goals',calendar:'Today',health:'Health',learning:'Learning',memory:'Memory'};
export const defaultOrder:readonly TileKey[]=['tasks','goals','calendar','health','learning','memory'];
const fmt=(count:number)=>new Intl.NumberFormat().format(count);
const short=(title:string,max=96)=>title.length<=max?title:title.slice(0,max-1)+'…';
const dateLabel=new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',timeZone:'UTC'});
export function calendarAgenda(snapshot:CalendarSnapshot,day:string):TileItem[]{
 const time=new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit',timeZone:snapshot.timeZone});
 return itemsOn(snapshot,day).filter(item=>item.kind==='event').map(item=>({
  title:short(item.title),detail:dateLabel.format(new Date(day+'T00:00:00Z')),kind:'event',
  when:item.allDay?'All day':(item.firstDay<day?'Continues':time.format(new Date(item.start)))+' – '+(item.lastDay>day?'Next day':time.format(new Date(item.end)))
 }));
}
export function summarizeTile(key:TileKey,r:Result,now=performance.now(),wallNow=new Date()):TileSummary|undefined{
 if(key==='tasks'||!Number.isFinite(now)||r.status==='loading'||r.status==='idle'||r.status==='closed')return undefined;
 let expiresAt=now+30000;
 const make=(value:string,detail:string,items?:TileItem[])=>expiresAt>now?{value,detail,expiresAt,...(items?.length?{items:items.slice(0,key==='learning'?4:3)}:{})}:undefined;
 if(r.status==='disconnected')return make('Not connected','No verified data');
 if(r.status==='unavailable')return make('Unavailable','No verified data');
 if(key==='goals'&&r.goals){const x=r.goals;return make(fmt(x.items.length)+' active'+(x.truncated?' shown':''),'Goals in the verified view',x.items.slice(0,3).map(item=>({title:short(item.title),detail:item.total?item.done+' / '+item.total+' milestones':'No milestones',...(item.total?{progress:item.done===item.total?100:Math.min(99,Math.floor(100*(item.done/item.total)))}:{})})))}
 if(key==='calendar'&&r.calendar){
   const x=r.calendar;expiresAt=Math.min(expiresAt,x.expiresAt);
   // Only today's actual events from the existing selected-calendar snapshot.
   // The Reminders list mapping is not granted; never guess by list title.
   const day=inZone(wallNow.toISOString(),x.timeZone);
   if(!coveredBy(x,day))return make('Unavailable','Today is outside the selected snapshot');
   const rows=calendarAgenda(x,day);
   return make(fmt(rows.length)+' returned'+(x.truncated?' · partial':''),'Selected calendar snapshot',rows);
 }
 if(key==='memory'&&r.memory){expiresAt=Math.min(expiresAt,r.memory.receivedAt+60000);return make(fmt(r.memory.ids.length)+' selected','Metadata only')}
 if(key==='learning'&&r.learning){expiresAt=Math.min(expiresAt,r.learning.expiresAt);return make(fmt(r.learning.folders.length)+' folders',fmt(r.learning.items.length)+' sources',[...r.learning.items].sort((a,b)=>Number(b.kind==='course')-Number(a.kind==='course')).slice(0,4).map(item=>({title:short(item.title),detail:(item.kind==='course'?'Course':'Link')+' · '+short(linkHost(item.url),68)})))}
 return make('Unavailable','No verified data');
}
// Parked first-party-only Home projection, separate from Result.memory IDs.
// The calling owner transport must verify the current lease and clear private
// rows on hidden/teardown/disconnect. No auto-load or provider access here.
export function summarizeOwnerBrowserRecent(payload:unknown,approvedWindow:OwnerBrowserMemoryWindow,approvalExpiresAt:number,
 now=performance.now(),wallNow=Date.now(),enabled=MEMORY_OWNER_BROWSER_RECENT_ENABLED):TileSummary|undefined{
 if(enabled!==true||!Number.isFinite(now)||!Number.isFinite(approvalExpiresAt)||approvalExpiresAt<=now||approvalExpiresAt>now+300000)return undefined;
 const snapshot=decodeOwnerBrowserRecentRows(payload,approvedWindow,wallNow);
 if(!snapshot)return undefined;
 const expiresAt=Math.min(approvalExpiresAt,now+Math.min(30000,Date.parse(snapshot.observedAt)+30000-wallNow));
 if(expiresAt<=now)return undefined;
 return {value:fmt(snapshot.rows.length)+(snapshot.rows.length===1?' memory':' memories'),detail:'Last '+approvedWindow+' days',expiresAt,
  ...(snapshot.rows.length?{items:snapshot.rows.map(row=>({title:row.text,detail:'',when:rowDate(row)}))}:{})};
}
export function pruneSummaries(cache:TileSummaries,now=performance.now()):TileSummaries{
 return Object.fromEntries(Object.entries(cache).filter(([,entry])=>entry&&entry.expiresAt>now)) as TileSummaries;
}
