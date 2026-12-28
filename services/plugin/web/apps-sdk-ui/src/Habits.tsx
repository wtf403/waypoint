import {useEffect,useRef,useState,type CSSProperties} from 'react';
import {HomeTile} from './HomeTiles';
import {type TileKey,type TileSummaries} from './home-overview';
import './home-grid.css';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {HomeAddDialog,addLabel,type AddSection,type FictionalAdd} from './HomeAddDialog';
import {BarChart,CheckCircle,Plus} from '@openai/apps-sdk-ui/components/Icon';
import type {Result} from './contracts';
import './habits-next.css';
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

function markHorizontalScroll(el:HTMLElement,target:HTMLElement=el){
 const max=el.scrollWidth-el.clientWidth,left=el.scrollLeft>1,right=max-el.scrollLeft>1;
 target.dataset.scrollEdge=left?(right?'both':'before'):(right?'after':'none');
 if(max>1)el.tabIndex=0;else el.removeAttribute('tabindex');
}
function ActivityHeatmap({projection,status}:{
  projection?:RemindersHabits;status:Result['status'];
}) {
  const strip = useRef<HTMLDivElement>(null);
  const length = 365;
  const today = projection?.date ?? new Date().toISOString().slice(0,10);
  const alignMonthLabels = () => {
    const el = strip.current;
    if (!el) return;
    markHorizontalScroll(el);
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
  },[today]);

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

  const connection=status==='loading'?'Loading…':status==='unavailable'?'Unavailable':status==='idle'?'Not loaded':status==='ready'&&!projection?'No habit data':!projection?'Not connected':null;
  return <section className="plain-section habits-activity" data-coverage={projection?'available':'unavailable'}>
    <div className="section-heading"><h2><BarChart width={17} height={17} aria-hidden="true"/>Activity</h2></div>
    <div className="activity-scroll" ref={strip} onScroll={alignMonthLabels} tabIndex={0} aria-label="Scroll habit activity">
      <div className="activity-content" style={{'--columns':Math.ceil(length/7)} as CSSProperties}>
        <div className="heatmap" role="img" aria-label={length + ' days of habit activity. ' + summary}>
          {cells.map(({date,marker,detail})=><span key={date} className="activity-cell" data-level={marker} title={detail}/>)}
        </div>
        <div className="month-labels" aria-hidden="true">
          {cells.filter(cell=>cell.month).map(({date,month,column})=><span key={date} style={{gridColumnStart:column}}>{month}</span>)}
        </div>
      </div>
    </div>
    {connection?<p role="status" className="text-secondary text-xs">{connection}<span className="sr-only">Yearly coverage unavailable.</span></p>:<span className="sr-only">Selected Apple Reminders habit activity, read only. The cells describe completed scheduled habits.</span>}
  </section>;
}

const cellNames:Record<HistoryState,string> = {
  completed:'Completed',missed:'Missed',pending:'Pending',unscheduled:'Unscheduled',unknown:'Unknown',
};
const weekday = new Intl.DateTimeFormat(undefined,{weekday:'short',timeZone:'UTC'});


function Checkmark(){
  return <svg viewBox="0 0 16 16" width="12" height="12" fill="none" aria-hidden="true">
    <path d="m3.5 8 3 3 6-6" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
  </svg>;
}

type TodayMatrix={date:string;rows:HabitHistory['rows'];truncated:boolean};
// A caller may supply current-day authorization. The production App has no
// habit write capability and supplies no writer; the fictional host alone does.
type CurrentCheckIn=(key:string,date:string,completed:boolean)=>void;
function AddHabit({onAdd,compact=false}:{onAdd:()=>void;compact?:boolean}){
 return <Button color="secondary" variant="ghost" pill={false} uniform size="2xl" className={'home-open'+(compact?' home-habits-compact-add':'')} aria-label={addLabel('habits')} aria-haspopup="dialog" onClick={e=>{if(e.nativeEvent.isTrusted)onAdd()}}><Plus width={17} height={17}/></Button>;
}
function HabitHeading({onAdd}:{onAdd:()=>void}){
 return <div className="home-habits-heading home-habits-table-heading"><h2><CheckCircle width={17} height={17} aria-hidden="true"/>Habits</h2><AddHabit onAdd={onAdd} compact/></div>;
}
function Matrix({history,todayOnly,onToggleToday,onAdd}:{history?:HabitHistory;todayOnly?:TodayMatrix;onToggleToday?:CurrentCheckIn;onAdd:()=>void}){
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
  const fallback=!history?todayOnly:undefined;
  const visible=current??(fallback?{firstDate:fallback.date,lastDate:fallback.date,rows:fallback.rows}:undefined);
  useEffect(()=>{
    const element=strip.current;if(!element)return;
    const fit=()=>{
      // Keep the visible date columns whole; the current day remains the final
      // rightmost column and scroller starts there.
      const minimum=Math.min(172,Math.max(130,Math.round(element.clientWidth*.22)));
      const currentWidth=Number.parseInt(getComputedStyle(element).getPropertyValue('--home-habit-current'),10)||26;
      const pastColumns=Math.max(0,Math.floor((element.clientWidth-minimum-currentWidth)/26));
      const nameWidth=Math.max(minimum,element.clientWidth-currentWidth-pastColumns*26)+'px';
      element.style.setProperty('--home-habit-name',nameWidth);
      element.parentElement?.style.setProperty('--home-habit-name',nameWidth);
    };
    fit();element.scrollLeft=element.scrollWidth;
    const measure=()=>markHorizontalScroll(element,element.parentElement??element);
    measure();element.addEventListener('scroll',measure,{passive:true});
    const observer=new ResizeObserver(()=>{
      const atEnd=element.scrollWidth-element.clientWidth-element.scrollLeft<3;
      fit();if(atEnd)element.scrollLeft=element.scrollWidth;measure();
    });observer.observe(element);return()=>{observer.disconnect();element.removeEventListener('scroll',measure)};
  },[visible?.firstDate,visible?.lastDate]);
  if(!visible)return <section className="plain-section habits-matrix-section">
    <HabitHeading onAdd={onAdd}/>
    <p className="text-secondary text-xs" role="status" aria-label="Habit history unavailable from selected Reminders lists">Habit history unavailable</p>
  </section>;
  // Calendar positions fill the available Home width even for a single observed
  // day. Missing days have no stored state and remain Unknown, never missed
  // or completed. Certified history and aggregate calculation are unchanged.
  const certified=current?historyDates(current,365):[visible.lastDate];
  const dates=certified.length>=48?certified:habitDates(visible.lastDate,48);
  const earlierUnknown=dates[0]<certified[0];
  return <section className="plain-section habits-matrix-section">
    <div className="habits-matrix-region"><div className="habits-matrix-scroll" ref={strip} tabIndex={0} aria-label="Scroll individual habit history">
      <table className="habits-matrix"><colgroup><col className="habit-name-col"/>{dates.map(date=><col key={date} data-today={date===visible.lastDate}/>)}</colgroup>
        <caption className="sr-only">Selected-list habit history. Earlier days without verified records are unknown. Only the current date is eligible for check-in.</caption>
        <thead><tr>
          <th scope="col" className="habits-matrix-name"><HabitHeading onAdd={onAdd}/></th>
          {dates.map(date=>{const time=new Date(date+'T00:00:00Z');return <th scope="col" key={date}
            data-today={date===visible.lastDate} aria-label={dateLabel.format(time)} title={dateLabel.format(time)}>
            <span>{weekday.format(time).slice(0,2)}</span><strong>{time.getUTCDate()}</strong>
          </th>})}
        </tr></thead>
        <tbody>{visible.rows.map(row=><tr key={row.key}>
          <th scope="row" className="habits-matrix-name" title={row.title}>{row.title}</th>
          {dates.map(date=>{
            const state=rowState(row,date);
            const eligible=Boolean(onToggleToday&&date===visible.lastDate&&(state==='completed'||state==='pending'));
            const label=row.title+' · '+dateLabel.format(new Date(date+'T00:00:00Z'))+' · '+cellNames[state]+(eligible?'':' · Read only');
            const mark=<span className="habits-matrix-marker" data-state={state} aria-hidden="true">{state==='completed'?<Checkmark/>:null}</span>;
            return <td key={date} data-today={date===visible.lastDate} aria-disabled={!eligible} aria-label={label} title={label}>
              {eligible?<button type="button" role="checkbox" aria-checked={state==='completed'} aria-label={label}
                className="habit-cell-toggle" onClick={e=>{if(e.nativeEvent.isTrusted)onToggleToday?.(row.key,date,state!=='completed')}}>{mark}</button>:mark}
            </td>
          })}
        </tr>)}</tbody>
      </table>
    </div>
    </div>
    {!current?<p className="text-secondary text-xs">Current day only · History unavailable{fallback?.truncated?' · Partial list':''}</p>:earlierUnknown?<p className="text-secondary text-xs">Earlier days unavailable</p>:null}
    <p className="sr-only">Historical squares are read only. Each cell's accessible label describes whether the habit was completed, missed, pending, unscheduled, or unknown.</p>
  </section>;
}

export function Habits({result,tiles={},ready=false,navigate,onToggleToday,onFictionalAdd,fictionalToday}:{result:Result;tiles?:TileSummaries;ready?:boolean;navigate:(key:TileKey)=>void;onToggleToday?:CurrentCheckIn;onFictionalAdd?:FictionalAdd;fictionalToday?:string}) {
  const order=(['goals','calendar','memory','learning'] as const) satisfies readonly TileKey[];
  const [addSection,setAddSection]=useState<AddSection|null>(null);
  const projection = result.status === 'ready' ? result.habitCoverage : undefined;
  const history = result.status === 'ready' ? result.habitHistory : undefined;
  const today = projection ? habitDay(projection,projection.date) : undefined;
  const covered = today?.state === 'covered' ? today : undefined;
  const group = covered ? result.groups?.[0] : undefined;
  const week = projection ? habitPerformance(projection,7) : null;

  return <div className="profile-dashboard habits-dashboard home-grid">
    <section className="home-habits-module" aria-label="Habits overview">
      <div className="home-habits-line">
        <Matrix history={history} todayOnly={covered&&group?.items.length?{date:projection!.date,rows:group.items.map(row=>({key:row.key,title:row.title,days:new Map([[projection!.date,row.done?'completed' as const:'pending' as const]])})),truncated:group.truncated}:undefined} onToggleToday={onToggleToday} onAdd={()=>setAddSection('habits')}/>
        <div className="home-habits-side">
          <div className="home-habits-desktop-add"><AddHabit onAdd={()=>setAddSection('habits')}/></div>
          <div className="metric-strip habits-summary" aria-label="Habit summary">
          <div><strong>{covered ? covered.done + ' / ' + covered.total : '—'}</strong><span>Today</span></div>
          <div><strong>{projection?.streak == null ? '—' : projection.streak + 'd'}</strong><span>Current streak</span></div>
          <div><strong className="habit-week-completion">{percent(week?.completion)}</strong><span>Past week</span></div>
          </div>
        </div>
      </div>
    </section>
    {order.map((tile,index)=><HomeTile key={tile} tile={tile} cache={tiles} ready={ready} span={[7,5,5,7][index]} onAdd={setAddSection} navigate={navigate}/>) }
    <div className="home-top-grid"><HomeTile tile="health" cache={tiles} ready={ready} span={4} navigate={navigate}/><ActivityHeatmap projection={projection} status={result.status}/></div>
    {addSection&&<HomeAddDialog key={addSection} section={addSection} onClose={()=>setAddSection(null)} onFictionalAdd={onFictionalAdd} fictionalToday={fictionalToday}/>}
  </div>;
}
