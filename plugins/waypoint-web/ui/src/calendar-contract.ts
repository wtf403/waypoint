// Calendar snapshot v1 is the existing bounded life_os.read {view:'calendar'} wire.
// This module retains typed dates and home zone instead of the old flattened detail string.
// No expansion beyond the seven-day response, no provider/account inference.
type Obj=Record<string,unknown>;
const object=(v:unknown):v is Obj=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const exact=(v:unknown,keys:string[]):v is Obj=>object(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const text=(v:unknown,limit:number):v is string=>typeof v==='string'&&v.length>0&&v.length<=limit&&!/[\u0000-\u001f\u007f]/.test(v);
export const civilDate=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
const instant=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(v)&&civilDate(v.slice(0,10))&&Number.isFinite(Date.parse(v));
export function dayOffset(day:string,offset:number){const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)}
export function inZone(value:string,zone:string){const parts=new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(value));return ['year','month','day'].map(k=>parts.find(p=>p.type===k)?.value).join('-')}
export type CalendarItem = {key:string;title:string;kind:'event'|'task';allDay:boolean;start:string;end:string;firstDay:string;lastDay:string};
export type CalendarSnapshot={day:string;timeZone:string;items:CalendarItem[];truncated:boolean;expiresAt:number};

export function decodeCalendar(day:unknown,zone:unknown,data:unknown,startedAt:number):CalendarSnapshot|null{
 if(!civilDate(day)||!text(zone,80)||!exact(data,['items','truncated'])||!Array.isArray(data.items)||data.items.length>30||typeof data.truncated!=='boolean'||!Number.isFinite(startedAt)||startedAt>performance.now()||performance.now()-startedAt>=300000)return null;
 try{new Intl.DateTimeFormat(undefined,{timeZone:zone});}catch{return null;}
 const keys=new Set<string>(),items:CalendarItem[]=[];
 for(const x of data.items){
  if(!exact(x,['id','kind','recurrenceId','key','title','allDay','start','end','startHome','endHome'])||typeof x.id!=='number'||!Number.isSafeInteger(x.id)||x.id<1||(x.kind!=='event'&&x.kind!=='task')||!(x.recurrenceId===null||x.kind==='event'&&text(x.recurrenceId,256))||!text(x.key,512)||x.key!==JSON.stringify([x.kind,x.id,x.kind==='event'?x.recurrenceId:null])||keys.has(x.key)||!text(x.title,256)||typeof x.allDay!=='boolean'||!text(x.startHome,128)||!text(x.endHome,128))return null;
  let firstDay:string,lastDay:string,start:string,end:string;
  if(x.allDay){
   // Floating civil dates are not timezone-shifted. For an older normalized
   // timestamp envelope accept only explicit home civil dates that reconcile.
   if(civilDate(x.start)&&civilDate(x.end)){start=x.start;end=x.end;}
   else if(instant(x.start)&&instant(x.end)&&civilDate(x.startHome)&&civilDate(x.endHome)&&inZone(x.start,zone)===x.startHome&&inZone(x.end,zone)===x.endHome){start=x.startHome;end=x.endHome;}
   else return null;
   if(end<=start)return null;firstDay=start;lastDay=dayOffset(end,-1);
  }else{
   if(!instant(x.start)||!instant(x.end)||Date.parse(x.end)<Date.parse(x.start))return null;
   start=x.start;end=x.end;firstDay=inZone(start,zone);
   // End is exclusive; a midnight boundary should not duplicate the next day.
   lastDay=inZone(Date.parse(end)>Date.parse(start)?new Date(Date.parse(end)-1).toISOString():end,zone);
  }
  if(!civilDate(firstDay)||!civilDate(lastDay)||lastDay<firstDay||lastDay<day||firstDay>dayOffset(day,6))return null;
  keys.add(x.key);items.push({key:x.key,title:x.title,kind:x.kind,allDay:x.allDay,start,end,firstDay,lastDay});
 }
 return {day,timeZone:zone,items,truncated:data.truncated,expiresAt:startedAt+300000};
}
export function coveredBy(snapshot:CalendarSnapshot|undefined,day:string){return !!snapshot&&day>=snapshot.day&&day<=dayOffset(snapshot.day,6)}
export function itemsOn(snapshot:CalendarSnapshot|undefined,day:string){return coveredBy(snapshot,day)?snapshot!.items.filter(x=>x.firstDay<=day&&x.lastDay>=day).sort((a,b)=>Number(b.allDay)-Number(a.allDay)||a.start.localeCompare(b.start)||a.key.localeCompare(b.key)):[];}
