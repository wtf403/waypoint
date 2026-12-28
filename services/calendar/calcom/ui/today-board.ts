// Parked app-only presentation contract. Caller must supply the exact trusted
// server Today supplement, never model text, a generic Calendar response,
// raw provider board, or caller-provided account/token. This module sends no
// request and grants no access. Do not add it to the active bundle/host yet.
import {calendarDayBounds,civilDate,inZone} from '../../../plugin/web/apps-sdk-ui/src/calendar-contract';

type BusyCoverage='selected-busy-intervals-only'|'selected-busy-intervals-partial';
type BookingCoverage='account-host-bookings-partial';
type Interval=Readonly<{key:string;start:string;end:string}>;
export type BusyRow=Interval;
export type BookingRow=Interval&Readonly<{label:'Cal.com booking';status:'accepted'|'pending'}>;
type Missing=Readonly<{status:'unavailable'|'stale'}>;
type Ready<T,C>=Readonly<{status:'ready';coverage:C;observedAt:string;receivedAt:number;expiresAt:number;rows:readonly T[]}>;
export type CalcomToday=Readonly<{
 provider:'calcom';calendarEvents:'not-provided';day?:string;timeZone?:string;
 busy:Missing|Ready<BusyRow,BusyCoverage>;bookings:Missing|Ready<BookingRow,BookingCoverage>;
}>;
const TTL=300000;
const unavailable:Missing={status:'unavailable'},stale:Missing={status:'stale'};
const absent=(part:Missing=unavailable):CalcomToday=>({provider:'calcom',calendarEvents:'not-provided',busy:part,bookings:part});
type Obj=Record<string,unknown>;
const exact=(x:unknown,keys:string[]):x is Obj=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const utc=(x:unknown):x is string=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/.test(x)&&civilDate(x.slice(0,10))&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString()===x;
const zoneName=(x:unknown):x is string=>typeof x==='string'&&x.length<=80&&/^[A-Za-z][A-Za-z0-9_+-]*(?:\/[A-Za-z0-9_+-]+)*$/.test(x);
const denial=(value:unknown):Missing|null=>{
 if(exact(value,['status'])&&value.status==='stale')return stale;
 if(exact(value,['status','reason'])&&value.status==='unavailable'&&['not-authorized','provider-unavailable','snapshot-unavailable'].includes(value.reason as string))return unavailable;
 return null;
};
type Timing={day:string;zone:string;lo:number;hi:number;startedAt:number;receivedAt:number;wallNow:number};
function ready<T extends Interval,C>(value:unknown,t:Timing,coverages:readonly C[],cap:number,prefix:string,row:(x:unknown)=>T|null):Ready<T,C>|Missing{
 const missing=denial(value);if(missing)return missing;
 if(!exact(value,['status','coverage','observedAt','expiresInMs','items'])||value.status!=='ready'||!coverages.includes(value.coverage as C)||
    !utc(value.observedAt)||!Number.isSafeInteger(value.expiresInMs)||typeof value.expiresInMs!=='number'||value.expiresInMs<=0||value.expiresInMs>TTL||
    !Array.isArray(value.items)||value.items.length>cap)return unavailable;
 const observed=Date.parse(value.observedAt),age=t.wallNow-observed,observedDay=inZone(value.observedAt,t.zone);
 if(observedDay<t.day||age>=TTL)return stale;
 if(observedDay>t.day||age< -60000)return unavailable;
 const expiresAt=Math.min(t.startedAt+value.expiresInMs,t.receivedAt+TTL-Math.max(age,0),t.receivedAt+t.hi-t.wallNow);
 if(expiresAt<=t.receivedAt)return stale;
 const rows:T[]=[];const seen=new Set<string>();
 for(const x of value.items){
  if(x===null||typeof x!=='object'||Array.isArray(x))return unavailable;
  const key=(x as Obj).key;
  if(typeof key!=='string'||!new RegExp('^'+prefix+'-[1-9][0-9]{0,2}$').test(key)||Number(key.split('-').at(-1))>cap||seen.has(key))return unavailable;
  const parsed=row(x);if(!parsed)return unavailable;
  const previous=rows.at(-1);if(previous&&(previous.start>parsed.start||(previous.start===parsed.start&&previous.end>parsed.end)))return unavailable;
  seen.add(key);rows.push(parsed);
 }
 return {status:'ready',coverage:value.coverage as C,observedAt:value.observedAt,receivedAt:t.receivedAt,expiresAt,rows};
}
function interval(value:Obj,t:Timing,clipped:boolean):Interval|null{
 if(typeof value.key!=='string'||!utc(value.start)||!utc(value.end))return null;
 const a=Date.parse(value.start),b=Date.parse(value.end);
 if(a>=b||a>=t.hi||b<=t.lo||clipped&&(a<t.lo||b>t.hi))return null;
 return {key:value.key,start:value.start,end:value.end};
}
export function decodeCalcomToday(value:unknown,startedAt:number,receivedAt=performance.now(),wallNow=Date.now()):CalcomToday{
 if(!exact(value,['schemaVersion','view','calendarEvents','day','timeZone','busy','bookings'])||
    value.schemaVersion!==1||value.view!=='today-calcom'||value.calendarEvents!=='not-provided'||!civilDate(value.day)||!zoneName(value.timeZone)||
    !Number.isFinite(startedAt)||!Number.isFinite(receivedAt)||startedAt<0||receivedAt<startedAt||!Number.isFinite(wallNow))return absent();
 try{
  const wallDay=inZone(new Date(wallNow).toISOString(),value.timeZone);
  if(value.day!==wallDay)return absent(value.day<wallDay?stale:unavailable);
  const bounds=calendarDayBounds(value.day,value.timeZone);
  if(!bounds||wallNow<bounds.start||wallNow>=bounds.end)return absent();
  const t={day:value.day,zone:value.timeZone,lo:bounds.start,hi:bounds.end,startedAt,receivedAt,wallNow};
  const busyResult=ready<BusyRow,BusyCoverage>(value.busy,t,['selected-busy-intervals-only','selected-busy-intervals-partial'],100,'calcom-busy',
     x=>exact(x,['key','start','end'])?interval(x,t,true):null);
  // Producer merges adjacent/overlapping blocks before projection. A
  // malformed split must not become two verified occupancy intervals.
  const busy=busyResult.status==='ready'&&busyResult.rows.some((row,i)=>i>0&&busyResult.rows[i-1].end>=row.start)?unavailable:busyResult;
  const bookings=ready<BookingRow,BookingCoverage>(value.bookings,t,['account-host-bookings-partial'],48,'calcom-booking',
     x=>{
       // The reviewed standalone never enables booking title display. Keep
       // even a valid custom title out until a separately reviewed title grant.
       if(!exact(x,['key','title','status','start','end'])||x.title!=='Cal.com booking'||(x.status!=='accepted'&&x.status!=='pending'))return null;
       const times=interval(x,t,false);return times?{...times,label:'Cal.com booking',status:x.status}:null;
     });
  return {...absent(),day:value.day,timeZone:value.timeZone,busy,bookings};
 }catch{return absent();}
}
export function visibleCalcomToday(snapshot:CalcomToday,now=performance.now(),wallNow=Date.now()):CalcomToday{
 // A UI timer and a resumed/reopened view must recheck; no old rows at
 // midnight, expiry, invalid time or clock change. An unavailable lane
 // never turns into an empty successful lane.
 try{
  if(!Number.isFinite(now)||now<0||!Number.isFinite(wallNow))return absent();
  if(!snapshot.day||!snapshot.timeZone)return snapshot.busy.status!=='ready'&&snapshot.bookings.status!=='ready'?snapshot:absent();
  const day=inZone(new Date(wallNow).toISOString(),snapshot.timeZone);
  if(day!==snapshot.day)return absent(day>snapshot.day?stale:unavailable);
  const fresh=<T,C>(lane:Ready<T,C>|Missing):Ready<T,C>|Missing=>{
   if(lane.status!=='ready')return lane;
   const age=wallNow-Date.parse(lane.observedAt);
   return now<lane.receivedAt||age< -60000?unavailable:now>=lane.expiresAt||age>=TTL?stale:lane;
  };
  return {...snapshot,busy:fresh(snapshot.busy),bookings:fresh(snapshot.bookings)};
 }catch{return absent();}
}
// Exact UI copy: "Busy blocks" are not events, and even an empty lane does
// not prove free time/no events. Keep this supplement alongside, not inside,
// the independently authorized named Calendar view.
export const calcomTodayLabels={
 busy:'Busy blocks',bookings:'Cal.com bookings',calendarEvents:'Calendar events not provided by Cal.com',
 busyCoverage:'Selected connected calendars · busy intervals only',
 busyPartial:'Selected connected calendars · partial busy intervals',
 bookingCoverage:'Account-host bookings · partial coverage',
 busyEmpty:'No busy intervals returned',bookingsEmpty:'No bookings returned',
 unavailable:'Unavailable',stale:'Out of date',
} as const;

export function calcomTodaySections(snapshot:CalcomToday,now=performance.now(),wallNow=Date.now()){
 const x=visibleCalcomToday(snapshot,now,wallNow),labels=calcomTodayLabels;
 const part=<T,C>(lane:Ready<T,C>|Missing,heading:string,coverage:string,empty:string)=>lane.status==='ready'?
  {heading,status:lane.status,coverageText:coverage,rows:lane.rows,...(!lane.rows.length?{emptyText:empty}:{})}:
  {heading,status:lane.status,message:labels[lane.status]};
 return {calendarEvents:x.calendarEvents,calendarNotice:labels.calendarEvents,
  busy:part(x.busy,labels.busy,x.busy.status==='ready'&&x.busy.coverage==='selected-busy-intervals-partial'?labels.busyPartial:labels.busyCoverage,labels.busyEmpty),
  bookings:part(x.bookings,labels.bookings,labels.bookingCoverage,labels.bookingsEmpty)};
}
