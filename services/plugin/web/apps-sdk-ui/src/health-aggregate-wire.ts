// Optional selected Health aggregate projection. The current host does not
// request it. The future gateway must separately authenticate the exact app
// scope and request-bound owner/consent for each registered tool.
import {disconnectedReadings,type HealthMetric,type HealthReadingByMetric} from './health-example';
import {calendarDayBounds,dayOffset,inZone} from './calendar-contract';
export const HEALTH_AGGREGATE_TOOL={
  sleep:'waypoint.health_sleep_daily',recovery:'waypoint.health_recovery_daily',
  strain:'waypoint.health_strain_daily',hrv:'waypoint.health_hrv_daily',
} as const;
export const HEALTH_AGGREGATE_ACCESS='off' as const;
const spec={
  sleep:['main_sleep_minutes','min','noop-main-sleep-minutes-v1',1,1440],
  recovery:['recovery_score','score_0_100_tenths','noop-charge-five-direct-sessionweighted-v1',0,1000],
  strain:['strain_effort','score_0_100_tenths','noop-effort-edwards-hrr-fullday-v1',0,1000],
  hrv:['hrv_rmssd_ms','ms_tenths','noop-rmssd-sessionweighted-v1',1,20000],
} as const;
const METRICS=Object.keys(spec) as HealthMetric[];
const MAX_FRESH_MS=60_000;
const obj=(v:unknown):v is Record<string,unknown>=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const exact=(v:unknown,keys:readonly string[]):v is Record<string,unknown>=>obj(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const num=(v:unknown,lo:number,hi:number):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=lo&&v<=hi;
const day=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
const iso=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().replace('.000Z','Z')===v.replace('.000Z','Z');
const zone=(v:unknown):v is string=>{if(typeof v!=='string'||!v||v.length>128)return false;try{new Intl.DateTimeFormat('en-US',{timeZone:v});return true}catch{return false}};
const diff=(a:string,b:string)=>Math.round((Date.parse(b+'T00:00:00Z')-Date.parse(a+'T00:00:00Z'))/86400000);
const mono=(v:number)=>Number.isFinite(v)&&v>=0;
const wall=(v:number)=>Number.isFinite(v)&&Number.isFinite(new Date(v).getTime());
export type HealthAggregateSnapshot={metric:HealthMetric;timeZone:string;firstDay:string;today:string;observedAt:string;receivedAt:number;expiresAt:number;rows:{day:string;value:number}[]};
// Caller supplies both request-local monotonic timestamps and the actual wall
// clock. Starting the clock at response receipt would extend the provider's
// consent-bound TTL; using a monotonic timestamp as a civil time is also wrong.
export function decodeHealthAggregate(metric:HealthMetric,raw:unknown,startedAt:number,receivedAt:number,wallNow:number):HealthAggregateSnapshot|null{
  if(!Object.hasOwn(spec,metric)||!exact(raw,['schemaVersion','view','status','metric','unit','source','method','producerRevision','timeZone','observedAt','expiresInMs','firstDay','today','rows'])||raw.schemaVersion!==1||raw.view!=='health'||raw.status!=='ready'||raw.source!=='noop-computed')return null;
  const [kind,unit,method,min,max]=spec[metric];
  if(raw.metric!==kind||raw.unit!==unit||raw.method!==method||typeof raw.producerRevision!=='string'||!/^[a-f0-9]{64}$/.test(raw.producerRevision)||!zone(raw.timeZone)||!iso(raw.observedAt)||!mono(startedAt)||!mono(receivedAt)||startedAt>receivedAt||!wall(wallNow)||!num(raw.expiresInMs,1,MAX_FRESH_MS)||!day(raw.firstDay)||!day(raw.today)||!Array.isArray(raw.rows)||raw.rows.length>30)return null;
  try{
    // A grant can start on the next complete civil day, so a valid fresh
    // response may contain no measurements yet. No far-future grant dates.
    if(raw.firstDay>dayOffset(raw.today,1)||inZone(raw.observedAt,raw.timeZone)!==raw.today||inZone(new Date(wallNow).toISOString(),raw.timeZone)!==raw.today)return null;
    const bounds=calendarDayBounds(raw.today,raw.timeZone);
    if(!bounds||wallNow<bounds.start||wallNow>=bounds.end)return null;
    const age=wallNow-Date.parse(raw.observedAt);
    if(age< -MAX_FRESH_MS||age>=MAX_FRESH_MS)return null;
    const expiresAt=Math.min(startedAt+raw.expiresInMs,receivedAt+MAX_FRESH_MS-Math.max(age,0),receivedAt+bounds.end-wallNow);
    if(expiresAt<=receivedAt)return null;
    const key=metric==='sleep'?'totalSleepMinutes':'valueTenths';const rows:HealthAggregateSnapshot['rows']=[];let prev='';
    for(const row of raw.rows){
      if(!exact(row,['day',key])||!day(row.day)||row.day<=prev||row.day<raw.firstDay||row.day>=raw.today||diff(row.day,raw.today)>30||!calendarDayBounds(row.day,raw.timeZone))return null;
      const value=row[key];if(!num(value,min,max))return null;prev=row.day;rows.push({day:row.day,value:metric==='sleep'?value:value/10});
    }
    return {metric,timeZone:raw.timeZone,firstDay:raw.firstDay,today:raw.today,observedAt:raw.observedAt,receivedAt,expiresAt,rows};
  }catch{return null;}
}
function report(metric:HealthMetric,value:number,day:string):HealthReadingByMetric[HealthMetric]{
 const common={state:'reported' as const,source:'Noop' as const,value,measurement:{kind:'day' as const,day}};
 if(metric==='sleep')return {...common,window:'Main sleep'};
 if(metric==='strain')return {...common,scaleMax:100};
 if(metric==='hrv')return {...common,method:'RMSSD',window:'Main sleep'};
 return common;
}
// Consent applicability, not proof that a device measured anything. An
// unselected or pre-grant metric remains disconnected in the reading model;
// the explicit coverage state lets the eventual UI explain why.
export type HealthConsentCoverage='unselected'|'outside-consent'|'within-consent';
export type HealthAggregateDay={day:string;readings:HealthReadingByMetric;coverage:Record<HealthMetric,HealthConsentCoverage>};
export type HealthAggregateProjection={timeZone:string;today:string;latest:HealthAggregateDay;history:HealthAggregateDay[];expiresAt:number};
// Only combine exact app-only authorized snapshots for the same owner session
// (host verifies) and same calendar timezone/day. Return exactly seven closed
// civil-day slots, anchored on yesterday, not the seven most recent records.
// This prevents old measurements being presented as today and keeps gaps
// distinct from pre-consent dates. Nothing here requests or authorizes data.
export function projectHealthAggregates(snapshots:readonly HealthAggregateSnapshot[],now:number,wallNow:number):HealthAggregateProjection|null{
  if(!mono(now)||!wall(wallNow)||snapshots.length<1||snapshots.length>4||snapshots.some(s=>!Object.hasOwn(spec,s.metric)||!day(s.firstDay)||!mono(s.receivedAt)||!mono(s.expiresAt)||s.receivedAt>now||s.expiresAt<=now)||new Set(snapshots.map(s=>s.metric)).size!==snapshots.length)return null;
  const first=snapshots[0];if(snapshots.some(s=>s.today!==first.today||s.timeZone!==first.timeZone))return null;
  try{
    // Recheck wall age and selected-zone civil date on every projection (clock
    // jumps, wake, or midnight). The monotonic expiry remains authoritative.
    if(inZone(new Date(wallNow).toISOString(),first.timeZone)!==first.today)return null;
    const bounds=calendarDayBounds(first.today,first.timeZone);
    if(!bounds||wallNow<bounds.start||wallNow>=bounds.end)return null;
    const ages=snapshots.map(s=>wallNow-Date.parse(s.observedAt));
    if(ages.some(age=>!Number.isFinite(age)||age< -MAX_FRESH_MS||age>=MAX_FRESH_MS))return null;
    // A wall-clock jump can shorten freshness even before the original
    // monotonic deadline. A cached projection must not retain the old deadline.
    const expiresAt=Math.min(...snapshots.map(s=>s.expiresAt),...ages.map(age=>now+MAX_FRESH_MS-Math.max(age,0)),now+bounds.end-wallNow);
    if(expiresAt<=now)return null;
    const rows:HealthAggregateDay[]=[];
    // A skipped local date (e.g. a zone changing the date line) is not a
    // real civil day. Bound lookup and keep ordinary DST days as one slot.
    for(let offset=1;rows.length<7&&offset<=30;offset++){
      const date=dayOffset(first.today,-offset);if(!calendarDayBounds(date,first.timeZone))continue;
      const readings={...disconnectedReadings};
      const coverage=Object.fromEntries(METRICS.map(m=>[m,'unselected'])) as Record<HealthMetric,HealthConsentCoverage>;
      for(const snap of snapshots){
        if(date<snap.firstDay){coverage[snap.metric]='outside-consent';continue;}
        coverage[snap.metric]='within-consent';
        const value=snap.rows.find(x=>x.day===date);
        // No older reading carried forward, no score from sleep duration,
        // no hourly measurements/trends inferred from these daily aggregates.
        if(snap.metric==='sleep')readings.sleep=value?report('sleep',value.value,date) as HealthReadingByMetric['sleep']:{state:'missing'};
        else if(snap.metric==='recovery')readings.recovery=value?report('recovery',value.value,date) as HealthReadingByMetric['recovery']:{state:'missing'};
        else if(snap.metric==='strain')readings.strain=value?report('strain',value.value,date) as HealthReadingByMetric['strain']:{state:'missing'};
        else readings.hrv=value?report('hrv',value.value,date) as HealthReadingByMetric['hrv']:{state:'missing'};
      }
      rows.push({day:date,readings,coverage});
    }
    if(rows.length!==7)return null;
    return {timeZone:first.timeZone,today:first.today,latest:rows[0],history:rows.slice(1),expiresAt};
  }catch{return null;}
}
