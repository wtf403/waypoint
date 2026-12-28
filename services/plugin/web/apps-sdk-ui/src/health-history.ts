import type { HealthMetric, HealthReadingByMetric } from './health-example';

type Day = { day: string; readings: HealthReadingByMetric };
type Reading = HealthReadingByMetric[HealthMetric];

function unitIdentity(reading: Reading) {
  if (reading.state !== 'reported') return undefined;
  return [reading.source, reading.measurement.kind,
    'method' in reading ? reading.method : null,
    'window' in reading ? reading.window : null,
    'scaleMax' in reading ? reading.scaleMax : null].join('|');
}

// A calendar date is not a midnight timestamp in the user's browser timezone.
function dayNumber(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return NaN;
  const date = new Date(value + 'T00:00:00.000Z');
  return Number.isFinite(+date) && date.toISOString().slice(0,10) === value ? +date / 86400000 : NaN;
}

export function projectHealthHistory(days: readonly Day[], metric: HealthMetric) {
  // Never compare two rows for one civil date or silently bridge a missing date.
  const counts = new Map<string, number>();
  for (const { day } of days) counts.set(day, (counts.get(day) ?? 0) + 1);
  const rows = days.filter(x => counts.get(x.day) === 1 && Number.isFinite(dayNumber(x.day)))
    .slice().sort((a,b) => b.day.localeCompare(a.day)).slice(0,7);
  return rows.map(({ day, readings }, i) => {
    const reading = readings[metric];
    const yesterday = rows[i+1];
    const prior = yesterday?.readings[metric];
    const delta = yesterday && dayNumber(day) - dayNumber(yesterday.day) === 1 &&
      reading.state === 'reported' && prior?.state === 'reported' &&
      unitIdentity(reading) === unitIdentity(prior) &&
      Number.isFinite(reading.value) && Number.isFinite(prior.value)
      ? Math.round((reading.value - prior.value) * 100) / 100 : null;
    return { day, reading, readings, delta };
  });
}

export function describeDayChange(metric: HealthMetric, delta: number | null) {
  if (delta === null) return null;
  if (delta === 0) return 'Unchanged from the previous day';
  const unit = { sleep:'min', recovery:'percentage points', strain:'points', hrv:'ms' }[metric];
  return (delta > 0 ? '+' : '−') + Math.abs(delta) + ' ' + unit + ' vs. previous day';
}

/** Ring fill only from evidence in the reading's actual units. No sleep target inference. */
export function healthRingFraction(metric: 'sleep'|'recovery'|'strain', reading: Reading, day: string|null) {
  if (reading.state !== 'reported' || !Number.isFinite(reading.value) || reading.value < 0) return null;
  if (metric === 'sleep') {
    if (!('performance' in reading) || !reading.performance || reading.source!=='Noop' || !day || reading.measurement.kind!=='day' || reading.measurement.day!==day || reading.performance.day!==day || reading.performance.source!=='Noop' ||
        !Number.isFinite(reading.performance.value) || reading.performance.value<0 || reading.performance.value>100) return null;
    return reading.performance.value/100;
  }
  const max=metric==='recovery'?100:'scaleMax' in reading?reading.scaleMax:0;
  return max>0 && reading.value<=max ? reading.value/max:null;
}

export function projectHealthObservations(observations: readonly import('./health-example').HealthObservation[], day: string) {
  const counts=new Map<string,number>();for(const x of observations) counts.set(x.metric,(counts.get(x.metric)??0)+1);
  const ranges={restingHr:[1,300],respiration:[1,120],skinTempDeviation:[-30,30]} as const;
  return observations.filter(x=>{const range=ranges[x.metric];return counts.get(x.metric)===1 && range!==undefined && x.source==='Noop' && x.day===day && Number.isFinite(dayNumber(x.day)) && Number.isFinite(x.value) && x.value>=range[0] && x.value<=range[1] && ((x.metric==='skinTempDeviation'&&x.window==='Daily baseline')||(x.metric!=='skinTempDeviation'&&x.window==='Main sleep'));});
}

const HOUR=3_600_000;
function hourInstant(value: unknown) {
  if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:00:00Z$/.test(value))return NaN;
  const t=Date.parse(value);return Number.isFinite(t) && new Date(t).toISOString().replace('.000Z','Z')===value?t:NaN;
}
/** Exactly twelve hours with unambiguous UTC hour buckets. Gaps stay gaps. */
export function projectHealthTrend(input: import('./health-example').HealthHeartRateTrend | undefined) {
  if(!input || input.source!=='Noop' || input.kind!=='hourly-mean-heart-rate' || !Array.isArray(input.points) || input.points.length>12) return null;
  const start=hourInstant(input.from), end=hourInstant(input.toExclusive);
  if(!Number.isFinite(start)||end-start!==12*HOUR)return null;
  const seen=new Map<number,number|null>();
  for(const row of input.points){const t=hourInstant(row.at);if(!Number.isFinite(t)||t<start||t>=end||seen.has(t)|| (row.bpm!==null&&(!Number.isFinite(row.bpm)||row.bpm<1||row.bpm>300)))return null;seen.set(t,row.bpm);}
  const slots=Array.from({length:12},(_,i)=>({at:start+i*HOUR,bpm:seen.get(start+i*HOUR)??null}));
  const measured=slots.flatMap((x,i)=>x.bpm===null?[]:[{index:i,bpm:x.bpm}]);
  if(measured.length===0)return null;
  const runs:typeof measured[]=[];for(const point of measured){const last=runs[runs.length-1];if(last && last[last.length-1].index===point.index-1)last.push(point);else runs.push([point]);}
  return {from:start,toExclusive:end,slots,runs,reported:measured.length,min:Math.min(...measured.map(x=>x.bpm)),max:Math.max(...measured.map(x=>x.bpm))};
}
