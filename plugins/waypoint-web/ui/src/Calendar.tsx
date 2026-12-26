import {useEffect,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import type {Result} from './contracts';
import {dayOffset,inZone} from './calendar-contract';
import {boardCovers,onDay,type CalendarBoard,type Interval,type Coverage} from './calcom-contract';
import './calendar.css';

const utcDate=(d:string)=>new Date(d+'T00:00:00Z');
const weekdayLabel=new Intl.DateTimeFormat(undefined,{weekday:'short',timeZone:'UTC'});
const selectedLabel=new Intl.DateTimeFormat(undefined,{weekday:'long',month:'long',day:'numeric',timeZone:'UTC'});
const monthLabel=new Intl.DateTimeFormat(undefined,{month:'long',year:'numeric',timeZone:'UTC'});
const modes=['Day','Week','Month'] as const;
type Mode=typeof modes[number];
const dateNow=()=>new Date().toISOString().slice(0,10);
function monday(day:string){return dayOffset(day,-((utcDate(day).getUTCDay()+6)%7))}
function monthGrid(day:string){const first=day.slice(0,7)+'-01', start=monday(first);const following=new Date(first+'T00:00:00Z');following.setUTCMonth(following.getUTCMonth()+1);const after=following.toISOString().slice(0,10);const n=Math.ceil((Date.parse(after)-Date.parse(start))/(7*86400000))*7;return Array.from({length:n},(_,i)=>dayOffset(start,i));}
function Chevron({direction}:{direction:'left'|'right'}){return <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none"><path d={direction==='left'?'m10 3-5 5 5 5':'m6 3 5 5-5 5'} stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>}
function TimeRange({item,zone,day}:{item:Interval;zone:string;day:string}){
 const clock=new Intl.DateTimeFormat(undefined,{timeZone:zone,hour:'numeric',minute:'2-digit'});
 const first=inZone(item.start,zone),last=inZone(new Date(Date.parse(item.end)-1).toISOString(),zone);
 const start=first<day?'Continues':clock.format(new Date(item.start));
 // Midnight belongs only to the preceding day and should be clear.
 const end=last>day?'Next day':inZone(item.end,zone)>day?'Midnight':clock.format(new Date(item.end));
 return <><time dateTime={item.start}>{start}</time><span aria-hidden="true">–</span><time dateTime={item.end}>{end}</time></>;
}
const coverLabel=(c:Coverage)=>({complete:'Loaded',partial:'Partial',unavailable:'Unavailable',not_requested:'Not requested'}[c]);
function Lane({label,rows,coverage,zone,day,kind}:{label:string;rows:(Interval&{title?:string;status?:string})[];coverage:Coverage;zone:string;day:string;kind:'busy'|'booking'|'schedule'}){
 return <div className="wp-calcom-lane" data-kind={kind}>
  <div className="wp-calendar-section-heading"><h4>{label}</h4><span className="text-secondary text-xs">{coverLabel(coverage)}</span></div>
  {rows.length?<ul className="wp-calendar-events">{rows.map(row=><li key={row.key} className="wp-calendar-event">
   <span className="wp-calendar-event-marker" data-kind={kind} aria-hidden="true"/>
   <div className="wp-calendar-event-copy"><span className="wp-calendar-event-title">{kind==='busy'?'Busy':kind==='schedule'?'Configured working hours':row.title}</span>
   {kind==='booking'&&<span className="text-secondary text-xs">{row.status==='accepted'?'Confirmed booking':'Pending booking'}</span>}</div>
   <span className="wp-calendar-event-time text-secondary"><TimeRange item={row} zone={zone} day={day}/></span>
  </li>)}</ul>:<p className="wp-calcom-empty text-secondary">
   {coverage==='unavailable'?'Could not load this data.':coverage==='not_requested'?'No selected calendars requested.':coverage==='partial'?'No returned entries; coverage is partial.':kind==='busy'?'No busy intervals returned; this does not confirm availability.':kind==='schedule'?'No configured hours returned.':'No returned bookings.'}</p>}
 </div>;
}
function count(board:CalendarBoard|undefined,day:string){return board?onDay(board,board.busy,day).length+onDay(board,board.bookings,day).length:0;}
function DaySchedule({board,day}:{board?:CalendarBoard;day:string}){
 const covered=boardCovers(board,day);
 return <section className="wp-calendar-agenda" aria-label={selectedLabel.format(utcDate(day))}>
  <div className="wp-calendar-section-heading"><h3>{selectedLabel.format(utcDate(day))}</h3></div>
  {covered&&board?<div className="wp-calcom-lanes">
   <Lane label="Busy time" kind="busy" rows={onDay(board,board.busy,day)} coverage={board.coverage.busy} zone={board.range.timeZone} day={day}/>
   <Lane label="Cal.com bookings" kind="booking" rows={onDay(board,board.bookings,day)} coverage={board.coverage.bookings} zone={board.range.timeZone} day={day}/>
   <Lane label="Working hours" kind="schedule" rows={onDay(board,board.scheduleWindows,day)} coverage={board.coverage.schedule} zone={board.range.timeZone} day={day}/>
  </div>:<p className="wp-calendar-empty text-secondary">{board?'Outside the verified seven-day range.':'No authorized calendar data.'}</p>}
 </section>;
}
export function Calendar({result,ready,onRefresh}:{result:Result;ready:boolean;onRefresh:()=>void}){
 const [mode,setMode]=useState<Mode>('Month'),[selected,setSelected]=useState(dateNow),[expired,setExpired]=useState(false);
 const actual=result.status==='ready'?result.calendarBoard:undefined;
 useEffect(()=>{setExpired(false);if(actual){const remain=actual.expiresAt-performance.now();if(remain<=0){setExpired(true);return}const id=window.setTimeout(()=>setExpired(true),remain);return()=>window.clearTimeout(id)}},[actual]);
 const expiredNow=!!actual&&(expired||actual.expiresAt<=performance.now());
 const board=actual&&!expiredNow?actual:undefined;
 const today=board?.range.fromDate??dateNow();
 useEffect(()=>{setSelected(today)},[today]);
 const selectedMonth=selected.slice(0,7);
 const dates=mode==='Month'?monthGrid(selected):mode==='Week'?Array.from({length:7},(_,i)=>dayOffset(monday(selected),i)):[];
 const step=(direction:number)=>{
   if(mode==='Day')return dayOffset(selected,direction);
   if(mode==='Week')return dayOffset(selected,7*direction);
   const next=utcDate(selected.slice(0,7)+'-01');next.setUTCMonth(next.getUTCMonth()+direction);return next.toISOString().slice(0,10);
 };
 const status=board?'Connected to Cal.com':result.status==='loading'?'Loading calendar…':expiredNow?'Calendar data expired. Refresh to retry.':result.message??'Cal.com is not connected to Waypoint.';
 return <div className="wp-calendar">
  <div className="wp-calcom-source-card">
   <div><h3>Cal.com</h3><p className="text-secondary text-sm" role="status">{status}</p></div>
   {ready&&<Button variant="ghost" color="secondary" disabled={result.status==='loading'} onClick={e=>{if(e.nativeEvent.isTrusted)onRefresh()}}>Refresh</Button>}
  </div>
  {!board&&result.status!=='loading'&&<p className="text-secondary text-sm">Calendar data requires a separate authorized Cal.com connection to Waypoint. Connecting Cal.com in ChatGPT alone does not share that access.</p>}
  {board&&<div className="wp-calcom-coverage">
   <p className="text-secondary text-xs">{board.range.timeZone} · 7 days · read-only</p>
   <div className="wp-calendar-section-heading"><h3>Calendars</h3><span className="text-secondary text-xs">{coverLabel(board.coverage.calendars)}</span></div>
   {board.calendars.length?<ul className="wp-calcom-sources" aria-label="Connected calendars">{board.calendars.map(c=><li key={c.key} className="wp-calcom-chip">{c.label} · {c.selected?'Selected':'Not selected'}</li>)}</ul>:<p className="text-secondary text-xs">No calendar inventory returned.</p>}
   <p className="text-secondary text-xs">Busy intervals have no event names. Bookings may be incomplete; configured hours do not guarantee bookable slots.</p>
  </div>}
  <div className="wp-calendar-toolbar"><h2>{mode==='Day'?selectedLabel.format(utcDate(selected)):monthLabel.format(utcDate(selected))}</h2><div className="wp-calendar-actions">
   <Button variant="ghost" color="secondary" aria-label={'Previous '+mode.toLowerCase()} onClick={()=>setSelected(step(-1))}><Chevron direction="left"/></Button>
   <Button variant="ghost" color="secondary" aria-label={'Next '+mode.toLowerCase()} onClick={()=>setSelected(step(1))}><Chevron direction="right"/></Button>
  </div></div>
  <div className="wp-calendar-viewbar"><div className="wp-calendar-modes" role="group" aria-label="Calendar views">{modes.map(x=><Button key={x} variant="ghost" color="secondary" aria-pressed={mode===x} onClick={()=>setMode(x)}>{x}</Button>)}</div><Button variant="ghost" color="secondary" onClick={()=>setSelected(today)}>Today</Button></div>
  {mode!=='Day'&&<div className="wp-calendar-grid" data-mode={mode}><div className="wp-calendar-weekdays" aria-hidden="true">{Array.from({length:7},(_,i)=>dayOffset('2027-03-08',i)).map(d=><span key={d}>{weekdayLabel.format(utcDate(d)).slice(0,2)}</span>)}</div>
   <div className="wp-calendar-dates" role="group" aria-label={mode==='Month'?'Month dates':'Week dates'}>{dates.map(d=>{const n=count(board,d),known=boardCovers(board,d);return <Button key={d} className="wp-calendar-date" variant="ghost" color="secondary" pill={false} aria-label={selectedLabel.format(utcDate(d))+(known?n?', returned calendar items':', no returned busy or booking items; coverage may be partial':', no verified data')} aria-pressed={d===selected} aria-current={d===today?'date':undefined} data-outside={d.slice(0,7)!==selectedMonth} data-coverage={known?'known':'unknown'} onClick={()=>setSelected(d)}><span className="wp-calendar-day-number">{utcDate(d).getUTCDate()}</span><span className="wp-calendar-dot" data-has-event={n>0} aria-hidden="true"/></Button>})}</div>
  </div>}
  {mode==='Week'?<div className="wp-calendar-schedule">{dates.filter(d=>d===selected||count(board,d)>0||boardCovers(board,d)).map(d=><DaySchedule key={d} day={d} board={board}/>)}</div>:<DaySchedule day={selected} board={board}/>}
 </div>;
}
