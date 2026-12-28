import {useState} from 'react';
import {ChevronDown, X} from '@openai/apps-sdk-ui/components/Icon';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {disconnectedReadings, fictionalHealthExample, type HealthMetric, type HealthReadingByMetric, type HealthObservation} from './health-example';
import {describeDayChange, projectHealthHistory, healthRingFraction, projectHealthObservations, projectHealthTrend} from './health-history';
import './health.css';

const metrics=[
 ['sleep','Sleep','Main sleep duration; the ring uses a separate reported sleep score, not a guessed target.'],
 ['recovery','Recovery','Noop’s estimated recovery score.'],
 ['strain','Strain','Noop’s estimated cardiovascular effort, on a 0–100 scale.'],
 ['hrv','HRV','Nightly RMSSD, when reported. Different HRV methods are not interchangeable.'],
] as const;
const unavailable={disconnected:'Not connected',missing:'No reading',pending:'Waiting for reading'};
const prominent=['sleep','recovery','strain'] as const;

function formatReading(metric: HealthMetric, readings: HealthReadingByMetric, compact=false){
 const reading=readings[metric];if(reading.state!=='reported')return reading.state==='pending'?'Pending':'—';
 const value=reading.value;
 switch(metric){
  case 'sleep':return compact?`${Math.floor(value/60)}h ${value%60}m`:`${Math.floor(value/60)} h ${value%60} min`;
  case 'recovery':return `${value}%`;
  case 'strain':return readings.strain.state==='reported'?(compact?`${value}`:`${value} / ${readings.strain.scaleMax}`):'—';
  case 'hrv':return compact?`${value}ms`:`${value} ms`;
 }
}
function accessibleReading(metric:HealthMetric,readings:HealthReadingByMetric){
 const reading=readings[metric];return reading.state==='reported'?formatReading(metric,readings):unavailable[reading.state];
}
function dayLabel(day:string,year=false){return new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',...(year?{year:'numeric'}:{}),timeZone:'UTC'}).format(new Date(`${day}T00:00:00Z`));}
function ReadingDetails({reading}:{reading:HealthReadingByMetric[HealthMetric]}){
 if(reading.state!=='reported')return <>{unavailable[reading.state]}</>;
 const {measurement,source}=reading;
 return <>{source}{'method' in reading&&` · ${reading.method}`}{'window' in reading&&` · ${reading.window}`}{' · '}
 {measurement.kind==='time'?<time dateTime={measurement.at}>{new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit',timeZone:'UTC',timeZoneName:'short'}).format(new Date(measurement.at))}</time>:<time dateTime={measurement.day}>{dayLabel(measurement.day)}</time>}</>;
}
function Caret(){return <ChevronDown className="wp-health-caret" aria-hidden="true" width={16} height={16}/>;}
function SourceRows({readings,includeSources}:{readings:HealthReadingByMetric;includeSources:boolean}){
 return <dl className="wp-health-source-rows">{metrics.map(([key,label,explanation])=><div key={key}><dt>{label}</dt><dd>
 {includeSources&&<span><ReadingDetails reading={readings[key]}/></span>}<span className="wp-health-definition text-secondary">{explanation}</span>
 </dd></div>)}</dl>;
}

function MetricRing({metric,readings,day}:{metric:typeof prominent[number];readings:HealthReadingByMetric;day:string|null}){
 const reading=readings[metric];const fraction=healthRingFraction(metric,reading,day);
 const label=metrics.find(x=>x[0]===metric)![1];
 const secondary=reading.state==='reported'?metric==='sleep'?(fraction===null?'Main sleep':`Score ${Math.round(fraction*100)}%`):metric==='strain'&&readings.strain.state==='reported'?`of ${readings.strain.scaleMax}`:'Latest score':undefined;
 return <div className="wp-health-ring" data-metric={metric} data-state={reading.state}>
  <dt>{label}</dt>
  <dd><figure className="wp-health-ring-figure">
   <svg viewBox="0 0 112 112" aria-hidden="true" className="wp-health-ring-svg">
    <circle cx="56" cy="56" r="47" fill="none" strokeWidth="5.8" className="wp-health-track"/>
    {fraction!==null&&fraction>0&&<circle cx="56" cy="56" r="47" fill="none" stroke="currentColor" strokeWidth="5.8" strokeLinecap="round" pathLength="100" strokeDasharray={`${fraction*100} 100`} transform="rotate(-90 56 56)"/>}
   </svg>
   <span className="wp-health-ring-value" aria-hidden="true">{formatReading(metric,readings,true)}</span>
   <span className="sr-only">{accessibleReading(metric,readings)}{metric==='sleep'&&fraction!==null?`; sleep score ${Math.round(fraction*100)} percent`:''}</span>
  </figure>{secondary&&<span className="wp-health-ring-caption text-secondary">{secondary}</span>}</dd>
 </div>;
}

const observationLabels:Record<HealthObservation['metric'],[string,string]>= {
 restingHr:['Resting heart rate','bpm'],respiration:['Respiratory rate','br/min'],skinTempDeviation:['Skin temperature Δ','°C'],
};
function RecentMeasurements({readings,observations,day}:{readings:HealthReadingByMetric;observations:readonly HealthObservation[];day:string}){
 const rows=projectHealthObservations(observations,day);const hasHrv=readings.hrv.state==='reported'&&readings.hrv.source==='Noop';
 if(!hasHrv&&!rows.length)return null;
 return <section className="wp-health-recent" aria-labelledby="health-recent-title">
  <h3 id="health-recent-title">Recent measurements</h3>
  <dl className="wp-health-observations">
   {hasHrv&&<div><dt>Heart rate variability <span className="text-secondary">RMSSD · Main sleep</span></dt><dd>{formatReading('hrv',readings)}</dd></div>}
   {rows.map(x=><div key={x.metric}><dt>{observationLabels[x.metric][0]}<span className="text-secondary">{x.window}</span></dt><dd>{x.metric==='skinTempDeviation'&&x.value>0?'+':''}{x.value} {observationLabels[x.metric][1]}</dd></div>)}
  </dl>
 </section>;
}
function hourLabel(date:number){return new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit',hour12:false,timeZone:'UTC'}).format(new Date(date));}
function HeartRateTrend({trend}:{trend:NonNullable<ReturnType<typeof projectHealthTrend>>}){
 const low=Math.max(0,Math.floor((trend.min-10)/20)*20);const high=Math.max(low+20,Math.ceil((trend.max+10)/20)*20);
 const x=(i:number)=>14+i*24;const y=(bpm:number)=>8+(high-bpm)/(high-low)*88;
 return <section className="wp-health-trend" aria-labelledby="health-trend-title">
  <div className="wp-health-section-heading"><h3 id="health-trend-title">Heart rate</h3><span className="text-secondary">12 h · Hourly mean</span></div>
  <figure className="wp-health-chart">
   <div className="wp-health-chart-summary"><strong>{trend.min}–{trend.max}</strong><span> bpm</span></div>
   <div className="wp-health-chart-body">
    <div className="wp-health-axis text-secondary" aria-hidden="true"><span>{high}</span><span>{(high+low)/2}</span><span>{low}</span></div>
    <div className="wp-health-chart-plot"><svg viewBox="0 0 292 104" preserveAspectRatio="none" aria-hidden="true">
     {[8,52,96].map(v=><line key={v} x1="0" x2="292" y1={v} y2={v} className="wp-health-gridline" vectorEffect="non-scaling-stroke"/>)}
     {trend.runs.map(run=>run.length>1?<polyline key={run[0].index} points={run.map(p=>`${x(p.index)},${y(p.bpm)}`).join(' ')} fill="none" className="wp-health-trace" vectorEffect="non-scaling-stroke" strokeLinecap="round" strokeLinejoin="round"/>:<circle key={run[0].index} cx={x(run[0].index)} cy={y(run[0].bpm)} r="2.4" className="wp-health-trace-point"/>)}
    </svg></div>
   </div>
   <figcaption className="wp-health-chart-caption text-secondary"><span>{trend.reported} of 12 hours</span><span>{hourLabel(trend.from)}–{hourLabel(trend.toExclusive)} UTC</span></figcaption>
   <ul className="sr-only" aria-label="Hourly heart rate measurements">{trend.slots.map(s=><li key={s.at}>{hourLabel(s.at)} UTC: {s.bpm===null?'No reading':`${s.bpm} bpm`}</li>)}</ul>
  </figure>
 </section>;
}

export function HealthTab(){
 const [showExample,setShowExample]=useState(false);
 const [showWeek,setShowWeek]=useState(false);
 const [historyMetric,setHistoryMetric]=useState<HealthMetric>('sleep');
 const example=showExample?fictionalHealthExample:null;
 const readings=example?.latest.readings??disconnectedReadings;
 const history=example?projectHealthHistory([example.latest,...example.history],historyMetric):[];
 const reported=history.filter(x=>x.reading.state==='reported').length;
 const trend=example?projectHealthTrend(example.heartRate):null;
 return <section className="wp-health" aria-labelledby="health-title">
  <h2 className="sr-only" id="health-title">Health overview</h2>
  <div className="wp-health-context">
   {example?<p><strong>Fictional example</strong><span className="text-secondary"> · <time dateTime={example.latest.day}>{dayLabel(example.latest.day,true)}</time></span></p>:<p className="text-secondary">Noop · Not connected</p>}
   <Button size="2xl" color="secondary" variant="ghost" className="wp-health-sample" aria-label={showExample?'Hide fictional example':'Show fictional example'} aria-pressed={showExample} onClick={e=>{if(!e.nativeEvent.isTrusted)return;setShowExample(!showExample);setShowWeek(false);setHistoryMetric('sleep');}}>
    {showExample?<X width={18} height={18} aria-hidden="true"/>:'Fictional example'}
   </Button>
  </div>
  <dl className="wp-health-rings" aria-label={example?'Fictional Noop readings':'Unavailable health readings'}>
   {prominent.map(metric=><MetricRing key={metric} metric={metric} readings={readings} day={example?.latest.day??null}/>)}
  </dl>
  {trend&&<HeartRateTrend trend={trend}/>}
  {example&&<RecentMeasurements readings={readings} observations={example.observations} day={example.latest.day}/>}
  <div className="wp-health-sections">
   {example&&<section aria-label="Fictional seven-day readings" className="wp-health-history">
    <Button size="2xl" className="wp-health-week-toggle" color="secondary" variant="ghost" pill={false} aria-label={showWeek?'Hide 7 days':'View 7 days'} aria-expanded={showWeek} aria-controls="health-week" onClick={e=>{if(e.nativeEvent.isTrusted)setShowWeek(!showWeek);}}><span>7-day readings</span><Caret/></Button>
    <div id="health-week" hidden={!showWeek}>
     <div className="wp-health-history-controls"><label><span className="sr-only">History metric</span><select value={historyMetric} onChange={e=>{const chosen=metrics.find(([key])=>key===e.currentTarget.value);if(chosen)setHistoryMetric(chosen[0]);}}>{metrics.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label><span className="text-secondary" aria-live="polite">{reported} of {history.length} days reported</span></div>
     <ul aria-label="Fictional seven-day readings" className="wp-health-week" key={historyMetric}>
      {history.map(({day,reading,readings,delta})=><li key={day}>{reading.state==='reported'?<details className="wp-health-day"><summary className="wp-health-history-row"><time dateTime={day}>{dayLabel(day)}</time><strong>{formatReading(historyMetric,readings,historyMetric!=='strain')}</strong><Caret/></summary><div className="wp-health-history-detail text-secondary"><ReadingDetails reading={reading}/>{delta!==null&&<span>{describeDayChange(historyMetric,delta)}</span>}</div></details>:<div className="wp-health-history-row"><time dateTime={day}>{dayLabel(day)}</time><span className="text-secondary">{unavailable[reading.state]}</span></div>}</li>)}
     </ul>
    </div>
   </section>}
   <details key={showExample?'example':'disconnected'} className="wp-health-disclosure"><summary><span>{example?'Sources & definitions':'What metrics mean'}</span><Caret/></summary><SourceRows readings={readings} includeSources={Boolean(example)}/></details>
  </div>
 </section>;
}
