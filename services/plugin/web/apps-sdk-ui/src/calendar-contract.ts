// This build gate is not authorization. Keep off until separately scoped trusted
// Calendar composition and the owner consent receipt are verified for this release.
export type CalendarAccess = 'off'|'read';
const CALENDAR_ACCESS:CalendarAccess='off';
export function deployedCalendarAccess():CalendarAccess{return CALENDAR_ACCESS;}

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
export type CalendarSnapshot={day:string;timeZone:string;items:CalendarItem[];truncated:boolean;expiresAt:number;coverage?:'selected-device-query-only'};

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
// Separate, default-unmounted private Today device event decoder. A trusted
// app-only host must supply exact selected-device wire after its separate
// scoped read grant; generic life_os.read(calendar) and model summary must
// never be routed here. Dates/TTL do not themselves authorize a read.
export function decodeDeviceTodayEvents(day:unknown,zone:unknown,data:unknown,startedAt:number,receivedAt=performance.now(),wallNow=Date.now()):CalendarSnapshot|null{
 if(!civilDate(day)||!text(zone,80)||!exact(data,['status','observedAt','expiresInMs','coverage','items','truncated'])||
    data.status!=='ready'||data.coverage!=='selected-device-query-only'||!Array.isArray(data.items)||data.items.length>30||
    typeof data.truncated!=='boolean'||data.truncated&&data.items.length!==30||typeof data.expiresInMs!=='number'||!Number.isInteger(data.expiresInMs)||data.expiresInMs<=0||data.expiresInMs>300000||
    !Number.isFinite(startedAt)||!Number.isFinite(receivedAt)||startedAt<0||startedAt>receivedAt||!Number.isFinite(wallNow)||
    !instant(data.observedAt)||!data.observedAt.endsWith('Z'))return null;
 try{
   new Intl.DateTimeFormat(undefined,{timeZone:zone});
   if(inZone(data.observedAt,zone)!==day||inZone(new Date(wallNow).toISOString(),zone)!==day)return null;
   const bounds=calendarDayBounds(day,zone);
   if(!bounds||wallNow<bounds.start||wallNow>=bounds.end)return null;
   // Server-provided TTL already caps original observation and app grant.
   // Subtract full round-trip, and never display a previous civil day's
   // device observation across client midnight. Skew fails unavailable;
   // no freshness is granted simply by receiving the snapshot.
   const age=wallNow-Date.parse(data.observedAt);
   if(age< -60000||age>=300000)return null;
   const expiresAt=Math.min(startedAt+data.expiresInMs,receivedAt+300000-Math.max(age,0),receivedAt+(bounds.end-wallNow));
   if(expiresAt<=receivedAt)return null;
   const seen=new Set<string>(),items:CalendarItem[]=[];
   for(const x of data.items){
     if(!exact(x,['key','title','allDay','start','end','firstDay','lastDay'])||typeof x.key!=='string'||!/^event-[0-9a-f]{64}$/.test(x.key)||seen.has(x.key)||!text(x.title,256)||typeof x.allDay!=='boolean')return null;
     let firstDay:string,lastDay:string,start:string,end:string;
     if(x.allDay){
       if(!civilDate(x.start)||!civilDate(x.end)||x.end<=x.start)return null;
       start=x.start;end=x.end;firstDay=start;lastDay=dayOffset(end,-1);
     }else{
       if(!instant(x.start)||!instant(x.end)||!/\.\d{3}Z$/.test(x.start)||!/\.\d{3}Z$/.test(x.end)||Date.parse(x.end)<Date.parse(x.start))return null;
       start=x.start;end=x.end;
       firstDay=inZone(start,zone);lastDay=inZone(Date.parse(end)>Date.parse(start)?new Date(Date.parse(end)-1).toISOString():end,zone);
     }
     if(!civilDate(firstDay)||!civilDate(lastDay)||x.firstDay!==firstDay||x.lastDay!==lastDay||firstDay>day||lastDay<day||lastDay<firstDay)return null;
     seen.add(x.key);items.push({key:x.key,title:x.title,kind:'event',allDay:x.allDay,start,end,firstDay,lastDay});
   }
   return {day,timeZone:zone,items,truncated:data.truncated,expiresAt,coverage:'selected-device-query-only'};
 }catch{return null;}
}
export function coveredBy(snapshot:CalendarSnapshot|undefined,day:string){return !!snapshot&&day>=snapshot.day&&day<=dayOffset(snapshot.day,snapshot.coverage==='selected-device-query-only'?0:6)}
export function itemsOn(snapshot:CalendarSnapshot|undefined,day:string){return coveredBy(snapshot,day)?snapshot!.items.filter(x=>x.firstDay<=day&&x.lastDay>=day).sort((a,b)=>Number(b.allDay)-Number(a.allDay)||(a.allDay?a.start.localeCompare(b.start):Date.parse(a.start)-Date.parse(b.start))||a.key.localeCompare(b.key)):[];}

// The detailed Calendar timeline uses elapsed instants within the selected
// home civil day, not a guessed 24-hour wall clock. Actual 23/25-hour DST
// days and repeated time labels remain distinct; skipped civil days deny.
export function localCivilDay(value=new Date()):string{
 const y=String(value.getFullYear()).padStart(4,'0'),m=String(value.getMonth()+1).padStart(2,'0'),d=String(value.getDate()).padStart(2,'0');
 return y+'-'+m+'-'+d;
}
export function calendarDayBounds(day:string,zone:string):{start:number;end:number}|null{
 if(!civilDate(day))return null;
 try{
  const boundary=(target:string)=>{
   const base=Date.parse(target+'T00:00:00Z');let lo=base-172800000,hi=base+172800000;
   if(inZone(new Date(lo).toISOString(),zone)>=target||inZone(new Date(hi).toISOString(),zone)<target)throw Error('day boundary');
   while(hi-lo>1){const mid=Math.floor((lo+hi)/2);if(inZone(new Date(mid).toISOString(),zone)>=target)hi=mid;else lo=mid;}
   return hi;
  };
  const start=boundary(day),end=boundary(dayOffset(day,1));
  if(end<=start||end-start>26*3600000||inZone(new Date(start).toISOString(),zone)!==day||inZone(new Date(end-1).toISOString(),zone)!==day)return null;
  return {start,end};
 }catch{return null;}
}
export type TimelineBlock={item:CalendarItem;top:number;height:number;lane:number;lanes:number};
export type CalendarTimeline={height:number;ticks:{instant:number;top:number}[];blocks:TimelineBlock[];lanes:number};
const HOUR_PX=64,MIN_EVENT_PX=44,MIN_VISUAL_MINUTES=MIN_EVENT_PX*60/HOUR_PX;
export function calendarTimeline(items:readonly CalendarItem[],day:string,zone:string):CalendarTimeline|null{
 const bound=calendarDayBounds(day,zone);
 if(!bound)return null;
 const total=(bound.end-bound.start)/60000;
 const segments=items.filter(item=>item.kind==='event'&&!item.allDay).flatMap(item=>{
  const rawStart=Date.parse(item.start),rawEnd=Date.parse(item.end);
  if(!Number.isFinite(rawStart)||!Number.isFinite(rawEnd)||rawEnd<rawStart||
     rawStart>=bound.end||!(rawEnd>bound.start||rawStart===rawEnd&&rawStart>=bound.start))return [];
  const a=Math.max(bound.start,rawStart),b=Math.min(bound.end,rawEnd);
  return [{item,start:(a-bound.start)/60000,end:(b-bound.start)/60000}];
 })
 .sort((a,b)=>a.start-b.start||a.end-b.end||a.item.key.localeCompare(b.item.key));
 if(!segments.length)return null;
 // Keep one hour of context before/after occupied time, but don't turn
 // an unqueried slot or absence of a returned event into availability.
 const from=Math.max(0,(Math.floor(segments[0].start/60)-1)*60);
 const last=Math.max(...segments.map(x=>x.end));
 const until=Math.min(total,Math.max(from+180,(Math.ceil(last/60)+1)*60));
 if(until<=from)return null;
 const scale=HOUR_PX/60;
 const height=(until-from)*scale;
 const ticks:{instant:number;top:number}[]=[];
 for(let x=from;x<=until;x+=60)ticks.push({instant:bound.start+x*60000,top:(x-from)*scale});
 const visual=segments.map(row=>{
  // Clamp accessible targets (not the actual event data) to the visible
  // interval; use their visual extent to allocate nonoverlapping hit areas.
  const start=Math.min(row.start,Math.max(from,until-MIN_VISUAL_MINUTES));
  return {item:row.item,start,end:Math.min(until,Math.max(row.end,start+MIN_VISUAL_MINUTES))};
 }).sort((a,b)=>a.start-b.start||a.end-b.end||a.item.key.localeCompare(b.item.key));
 const groups:typeof visual[]=[];let groupEnd=-Infinity;
 for(const row of visual){
  if(!groups.length||row.start>=groupEnd){groups.push([]);groupEnd=row.end;}
  else groupEnd=Math.max(groupEnd,row.end);
  groups[groups.length-1].push(row);
 }
 const blocks:TimelineBlock[]=[];let maxLanes=1;
 for(const group of groups){
  const ends:number[]=[];
  const assigned=group.map(row=>{
   let lane=ends.findIndex(end=>end<=row.start);
   if(lane<0){lane=ends.length;ends.push(row.end);}else ends[lane]=row.end;
   return {row,lane};
  });
  if(ends.length>3)return null;
  const lanes=ends.length;maxLanes=Math.max(maxLanes,lanes);
  // Independent nonoverlapping groups regain the full timeline width.
  for(const {row,lane} of assigned)blocks.push({item:row.item,top:(row.start-from)*scale,height:(row.end-row.start)*scale,lane,lanes});
 }
 return {height,ticks,blocks,lanes:maxLanes};
}
