import {useEffect,useRef,useState,type CSSProperties} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import type {Result} from './contracts';
import {habitDates,habitDay,habitMarker,habitPerformance,type HabitMarker,type RemindersHabits} from './habitsProjection';

import {historyDates,rowState,type HabitHistory,type HistoryState} from './habitHistoryProjection';

const markerNames = {unknown:'Unknown',unscheduled:'Unscheduled',missed:'Missed',pending:'Pending'} as const;
const dateLabel = new Intl.DateTimeFormat(undefined, {dateStyle:'medium',timeZone:'UTC'});
const monthLabel = new Intl.DateTimeFormat(undefined, {month:'short',timeZone:'UTC'});
const percent = (value: number | null | undefined) => value == null ? '—' : Math.round(100 * value) + '%';

function markerSummary(markers: HabitMarker[]) {
  const counts = { unknown: 0, unscheduled: 0, missed: 0, pending: 0, partial: 0, complete: 0 };
  for (const marker of markers) {
    counts[typeof marker === 'string' ? marker : marker === 4 ? 'complete' : 'partial']++;
  }
  return Object.entries(counts).filter(([, count]) => count > 0)
    .map(([state,count]) => count + ' ' + state).join(', ');
}

type Range = 'month'|'year';
function AddIcon(){
  return <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <path d="M8 3.5v9m-4.5-4.5h9" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round"/>
  </svg>;
}
function ActivityHeatmap({projection,range,setRange,status,localDate}:{
  projection?:RemindersHabits;range:Range;setRange:(value:Range)=>void;status:Result['status'];localDate?:string;
}) {
  const strip = useRef<HTMLDivElement>(null);
  const length = range === 'month' ? 30 : 365;
  const today = projection?.date ?? localDate ?? new Date().toISOString().slice(0,10);
  const alignMonthLabels = () => {
    const el = strip.current;
    if (!el) return;
    for (const label of el.querySelectorAll<HTMLElement>('.month-labels span')) {
      const left = label.offsetLeft - el.scrollLeft;
      label.style.visibility = left >= -1 && left + label.offsetWidth <= el.clientWidth + 1 ? 'visible' : 'hidden';
    }
  };
  useEffect(() => {
    const el = strip.current;
    if (!el) return;
    el.scrollLeft = el.scrollWidth;
    alignMonthLabels();
    const observer = new ResizeObserver(alignMonthLabels);
    observer.observe(el);
    return () => observer.disconnect();
  },[range,today]);

  const cells = habitDates(today,length).map((date,i) => {
    const day = habitDay(projection,date);
    const marker = habitMarker(day,date < today);
    const detail = typeof marker === 'string' ? markerNames[marker] :
      day.state === 'covered' ? day.done + ' / ' + day.total + ' completed' : '';
    const time = new Date(date + 'T00:00:00Z');
    return {date,marker,detail:dateLabel.format(time) + ' · ' + detail,
      month:date.endsWith('-01') ? monthLabel.format(time) : null,column:1 + Math.floor(i/7)};
  });
  const summary = markerSummary(cells.map(cell => cell.marker));

  const connection=status==='loading'?'Loading…':status==='unavailable'?'Unavailable':status==='idle'?'Not loaded':status==='ready'&&!projection?(localDate?'Historical coverage unavailable':'No habit data'):!projection?'Not connected':null;
  return <section className="plain-section habits-activity">
    <div className="section-heading"><h2>Activity</h2><div className="period-controls" aria-label="Activity and history period">
      <Button variant="ghost" color="secondary" aria-pressed={range==='month'} onClick={e=>{if(e.nativeEvent.isTrusted)setRange('month')}}>30 days</Button>
      <Button variant="ghost" color="secondary" aria-pressed={range==='year'} onClick={e=>{if(e.nativeEvent.isTrusted)setRange('year')}}>1 year</Button>
    </div></div>
    <div className="activity-scroll" ref={strip} onScroll={alignMonthLabels} tabIndex={0} aria-label="Scroll habit activity">
      <div className="activity-content" style={{'--columns':Math.ceil(length/7)} as CSSProperties}>
        <div className="heatmap" role="img" aria-label={length + ' days of habit activity. ' + summary}>
          {cells.map(({date,marker,detail})=><span key={date} className="activity-cell" data-level={marker} title={detail}/>)}
        </div>
        {range==='year'&&<div className="month-labels" aria-hidden="true">
          {cells.filter(cell=>cell.month).map(({date,month,column})=><span key={date} style={{gridColumnStart:column}}>{month}</span>)}
        </div>}
      </div>
    </div>
    <div className="activity-note habits-activity-note">
      {connection?<span role="status" className="text-secondary">{connection} <span className="sr-only">Yearly coverage unavailable.</span></span>
        :<span className="text-secondary">Apple Reminders · read only</span>}
      <div className="activity-legend" aria-label="Completion scale"><span>Less</span>{[1,2,3,4].map(level=><span key={level} className="activity-cell" data-level={level} aria-hidden="true"/>)}<span>More</span></div>
    </div>
  </section>;
}

const cellNames:Record<HistoryState,string> = {
  completed:'Completed',missed:'Missed',pending:'Pending',unscheduled:'Unscheduled',unknown:'Unknown',
};
const weekday = new Intl.DateTimeFormat(undefined,{weekday:'short',timeZone:'UTC'});
const shortDay = new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',timeZone:'UTC'});
const shortYear = new Intl.DateTimeFormat(undefined,{month:'short',year:'numeric',timeZone:'UTC'});

function Checkmark(){
  return <svg viewBox="0 0 16 16" width="12" height="12" fill="none" aria-hidden="true">
    <path d="m3.5 8 3 3 6-6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
  </svg>;
}

function Matrix({history,range}:{history?:HabitHistory;range:Range}){
  const [expired,setExpired]=useState(false);
  const strip=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    setExpired(false);
    if(!history)return;
    const remaining=history.expiresAt-performance.now();
    if(remaining<=0){setExpired(true);return;}
    const timer=window.setTimeout(()=>setExpired(true),remaining);
    return ()=>window.clearTimeout(timer);
  },[history]);
  const current=history&&!expired&&history.expiresAt>performance.now()?history:undefined;
  useEffect(()=>{
    const element=strip.current;
    if(!element)return;
    // Fit the visible right-hand dates to whole columns; never leave a tiny partial dot beside the sticky habit name.
    const fit=()=>{
      const minimum=Math.min(180,Math.max(105,Math.round(element.clientWidth*0.31)));
      const columns=Math.max(1,Math.floor((element.clientWidth-minimum)/29));
      element.style.setProperty('--habits-name-width',Math.max(minimum,element.clientWidth-columns*29)+'px');
    };
    fit();element.scrollLeft=element.scrollWidth;
    const observer=new ResizeObserver(()=>{
      const atEnd=element.scrollWidth-element.clientWidth-element.scrollLeft<3;
      fit();if(atEnd)element.scrollLeft=element.scrollWidth;
    });
    observer.observe(element);
    return()=>observer.disconnect();
  },[range,current]);
  if(!current)return <section className="plain-section habits-matrix-section">
    <div className="section-heading"><h2>Habit history</h2></div>
    <p className="text-secondary text-xs" role="status" aria-label="Habit history unavailable from selected Reminders lists">Habit history unavailable</p>
  </section>;
  const dates=historyDates(current,range==='month'?30:365);
  const label=range==='year'?shortYear:shortDay;
  return <section className="plain-section habits-matrix-section">
    <div className="section-heading"><h2>Habit history</h2><span className="habits-range text-secondary">{label.format(new Date(dates[0]+'T00:00:00Z'))} – {label.format(new Date(current.lastDate+'T00:00:00Z'))}</span></div>
    <div className="habits-matrix-scroll" ref={strip} tabIndex={0} aria-label="Scroll individual habit history">
      <table className="habits-matrix">
        <caption className="sr-only">Verified selected-list habit history. Scroll for earlier dates.</caption>
        <thead><tr>
          <th scope="col" className="habits-matrix-name"><span className="sr-only">Habit</span></th>
          {dates.map(date=>{const time=new Date(date+'T00:00:00Z');return <th scope="col" key={date}
            data-today={date===current.lastDate} aria-label={dateLabel.format(time)} title={dateLabel.format(time)}>
            <span>{weekday.format(time).slice(0,2)}</span><strong>{time.getUTCDate()}</strong>
          </th>})}
        </tr></thead>
        <tbody>{current.rows.map(row=><tr key={row.key}>
          <th scope="row" className="habits-matrix-name" title={row.title}>{row.title}</th>
          {dates.map(date=>{const state=rowState(row,date), label=dateLabel.format(new Date(date+'T00:00:00Z'))+' · '+cellNames[state];return <td key={date} data-today={date===current.lastDate} aria-label={label} title={label}>
            <span className="habits-matrix-marker" data-state={state} aria-hidden="true"/>
          </td>})}
        </tr>)}</tbody>
      </table>
    </div>
    <div className="habits-matrix-footer">
      <div className="habits-matrix-legend">{(['completed','missed','pending','unscheduled','unknown'] as const).map(state=>
        <span key={state}><span className="habits-matrix-marker" data-state={state} aria-hidden="true"/>{cellNames[state]}</span>)}</div>
    </div>
  </section>;
}

export function Habits({result}:{result:Result}) {
  const [range,setRange]=useState<Range>('year');
  const [adding,setAdding]=useState(false);
  const projection = result.status === 'ready' ? result.habitCoverage : undefined;
  const history = result.status === 'ready' ? result.habitHistory : undefined;
  const today = projection ? habitDay(projection,projection.date) : undefined;
  const covered = today?.state === 'covered' ? today : undefined;
  // The authorized Waypoint store returns a complete current-day summary
  // without an Apple Reminders history projection. Keep those sources distinct.
  const local = result.status==='ready' && !projection ? result.stats : undefined;
  const group = covered || local ? result.groups?.[0] : undefined;
  const week = projection ? habitPerformance(projection,7) : null;
  const year = projection ? habitPerformance(projection,365) : null;

  return <div className="profile-dashboard habits-dashboard">
    <ActivityHeatmap projection={projection} range={range} setRange={setRange} status={result.status} localDate={local?.date}/>
    <div className="metric-strip habits-summary" aria-label="Habit summary">
      <div><strong>{covered ? covered.done + ' / ' + covered.total : local ? local.done + ' / ' + local.total : '—'}</strong><span>Today</span></div>
      <div><strong>{projection?.streak != null ? projection.streak + 'd' : local?.streak != null ? local.streak + 'd' : '—'}</strong><span>Current streak</span></div>
      <div><strong>{percent(week?.completion)}</strong><span>Past 7 days</span></div>
    </div>
    <section className="plain-section habits-today">
      <div className="section-heading"><h2>Today</h2><Button className="habits-add" color="secondary" variant="outline" aria-expanded={adding} aria-controls="habits-add-status" onClick={e=>{if(e.nativeEvent.isTrusted)setAdding(value=>!value)}}><AddIcon/>Add habit</Button></div>
      <div id="habits-add-status" hidden={!adding} role="status" className="habits-add-status text-secondary text-xs">{projection?'Adding habits in Waypoint isn’t connected. Add in your selected Apple Reminders list.':'Habit editing is not enabled in this read-only view.'}</div>
      {local&&<p className="text-secondary text-xs">Waypoint habits · {local.date} · read only</p>}
      {group?.items.length ? <ul className="habits-checklist">
        {group.items.map(row=><li key={row.key}>
          <span className="habits-matrix-marker" data-state={row.done?'completed':'pending'} role="img" aria-label={row.done?'Completed':'Pending'}>{row.done?<Checkmark/>:null}</span>
          <span>{row.title}</span>
        </li>)}
      </ul> : <p className="text-secondary">
        {today?.state==='unscheduled' || local?.total===0 ? 'No habits today.' : result.status==='loading' ? 'Loading…' : 'Today unavailable.'}
      </p>}
      {group?.truncated&&<p className="text-secondary text-xs">Showing up to 30 records.</p>}
    </section>
    <Matrix history={history} range={range}/>
    {year&&year.completion!==null&&<section className="plain-section"><h2 className="section-title">Performance</h2>
      <dl className="performance-list">
        <div><dt>Yearly completion</dt><dd>{percent(year.completion)}</dd></div>
        <div><dt>Yearly consistency</dt><dd>{percent(year.consistency)}</dd></div>
      </dl>
    </section>}
  </div>;
}
