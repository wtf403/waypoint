// Cal.com board is a distinct private app-only tool result. No model-visible
// rows and no legacy life_os.read fallback. Never interpret invalid data as free.
import {civilDate,dayOffset,inZone} from './calendar-contract';
import type {Result} from './contracts';

export type Coverage='complete'|'partial'|'unavailable'|'not_requested';
export type BoardCalendar={key:string;label:string;selected:boolean};
export type Interval={key:string;start:string;end:string};
export type Booking=Interval&{title:string;status:'accepted'|'pending'};
export type CalendarBoard={
 range:{fromDate:string;toDateExclusive:string;timeZone:string};
 coverage:{calendars:Coverage;busy:Coverage;bookings:Coverage;schedule:Coverage};
 calendars:BoardCalendar[];busy:Interval[];bookings:Booking[];scheduleWindows:Interval[];
 fetchedAt:string;expiresAt:number;
};
type Obj=Record<string,unknown>;
const obj=(x:unknown):x is Obj=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x:unknown,keys:string[]):x is Obj=>obj(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const str=(x:unknown,n:number):x is string=>typeof x==='string'&&x.length>0&&x.length<=n&&!/[\u0000-\u001f\u007f]/.test(x);
const key=(x:unknown,p:string):x is string=>typeof x==='string'&&new RegExp('^'+p+'[1-9][0-9]{0,2}$').test(x);
const UTC=(x:unknown):x is string=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(x)&&civilDate(x.slice(0,10))&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString()===x;
const coverage=(x:unknown):x is Coverage=>x==='complete'||x==='partial'||x==='unavailable'||x==='not_requested';
const unavailable:Result={status:'unavailable',message:'Calendar unavailable. Refresh to retry.'};
export function decodeCalendarTool(value:unknown,startedAt:number):Result{
 if(!obj(value)||!exact(value.structuredContent,['schemaVersion','view','connection']))return unavailable;
 const s=value.structuredContent;
 if(s.schemaVersion!==1||s.view!=='calendar')return unavailable;
 if(s.connection==='disconnected')return {status:'disconnected',message:'Cal.com is not connected to Waypoint.'};
 if(s.connection==='reauthorize')return {status:'disconnected',message:'Reconnect Cal.com in Waypoint to view your calendar.'};
 if(s.connection!=='connected'||!obj(value._meta))return unavailable;
 const raw=value._meta.calendarBoard;
 if(!exact(raw,['schema','provider','range','coverage','calendars','busy','bookings','scheduleWindows','fetchedAt','expiresInMs'])
    ||raw.schema!=='waypoint.calendar-board.v1'||raw.provider!=='calcom'||!UTC(raw.fetchedAt)
    ||typeof raw.expiresInMs!=='number'||!Number.isInteger(raw.expiresInMs)||raw.expiresInMs<1||raw.expiresInMs>300000
    ||!Number.isFinite(startedAt)||startedAt>performance.now()||performance.now()>=startedAt+raw.expiresInMs)
   return unavailable;
 const r=raw.range,c=raw.coverage;
 if(!exact(r,['fromDate','toDateExclusive','timeZone'])||!civilDate(r.fromDate)||!civilDate(r.toDateExclusive)
    ||r.toDateExclusive!==dayOffset(r.fromDate,7)||!str(r.timeZone,80)
    ||!exact(c,['calendars','busy','bookings','schedule'])||!coverage(c.calendars)||!coverage(c.busy)||!coverage(c.bookings)||!coverage(c.schedule)||c.bookings==='complete')
   return unavailable;
 const range={fromDate:r.fromDate,toDateExclusive:r.toDateExclusive,timeZone:r.timeZone};
 try{if(inZone(raw.fetchedAt,range.timeZone)!==range.fromDate)return unavailable;}catch{return unavailable;}
 if(!Array.isArray(raw.calendars)||raw.calendars.length>24||!Array.isArray(raw.busy)||raw.busy.length>100
    ||!Array.isArray(raw.bookings)||raw.bookings.length>48||!Array.isArray(raw.scheduleWindows)||raw.scheduleWindows.length>24)
   return unavailable;
 if((c.calendars==='unavailable'||c.calendars==='not_requested')&&raw.calendars.length
    ||(c.busy==='unavailable'||c.busy==='not_requested')&&raw.busy.length
    ||(c.bookings==='unavailable'||c.bookings==='not_requested')&&raw.bookings.length
    ||(c.schedule==='unavailable'||c.schedule==='not_requested')&&raw.scheduleWindows.length)
   return unavailable;
 const keys=new Set<string>(),calendars:BoardCalendar[]=[],busy:Interval[]=[],bookings:Booking[]=[],scheduleWindows:Interval[]=[];
 for(const it of raw.calendars){
   if(!exact(it,['key','label','selected'])||!key(it.key,'c')||keys.has(it.key)||!str(it.label,64)||typeof it.selected!=='boolean')return unavailable;
   keys.add(it.key);calendars.push({key:it.key,label:it.label,selected:it.selected});
 }
 if(c.busy==='complete'&&(c.calendars!=='complete'||!calendars.some(x=>x.selected)))return unavailable;
 // Busy and working windows are clipped by the server. Bookings may
 // overlap the seven days, but cannot be entirely outside.
 const interval=(it:Obj,p:string,clipped:boolean):Interval|null=>{
   if(!key(it.key,p)||keys.has(it.key)||!UTC(it.start)||!UTC(it.end)||it.end<=it.start)return null;
   const a=inZone(it.start,range.timeZone),b=inZone(new Date(Date.parse(it.end)-1).toISOString(),range.timeZone);
   if(a>=range.toDateExclusive||b<range.fromDate||clipped&&(a<range.fromDate||b>=range.toDateExclusive))return null;
   keys.add(it.key);return {key:it.key,start:it.start,end:it.end};
 };
 for(const it of raw.busy){
   if(!exact(it,['key','start','end']))return unavailable;
   const x=interval(it,'b',true);if(!x)return unavailable;busy.push(x);
 }
 for(const it of raw.bookings){
   if(!exact(it,['key','title','start','end','status'])||!str(it.title,160)||(it.status!=='accepted'&&it.status!=='pending'))return unavailable;
   const x=interval(it,'k',false);if(!x)return unavailable;bookings.push({...x,title:it.title,status:it.status});
 }
 for(const it of raw.scheduleWindows){
   if(!exact(it,['key','start','end']))return unavailable;
   const x=interval(it,'s',true);if(!x)return unavailable;scheduleWindows.push(x);
 }
 const b:CalendarBoard={range,coverage:{calendars:c.calendars,busy:c.busy,bookings:c.bookings,schedule:c.schedule},calendars,busy,bookings,scheduleWindows,fetchedAt:raw.fetchedAt,expiresAt:startedAt+raw.expiresInMs};
 return {status:'ready',calendarBoard:b};
}
export function boardCovers(board:CalendarBoard|undefined,day:string){
 return !!board&&day>=board.range.fromDate&&day<board.range.toDateExclusive;
}
export function onDay<T extends Interval>(board:CalendarBoard|undefined,rows:readonly T[],day:string):T[]{
 if(!boardCovers(board,day))return [];
 const zone=board!.range.timeZone;
 return rows.filter(x=>inZone(x.start,zone)<=day&&inZone(new Date(Date.parse(x.end)-1).toISOString(),zone)>=day)
   .sort((a,b)=>a.start.localeCompare(b.start)||a.key.localeCompare(b.key));
}
