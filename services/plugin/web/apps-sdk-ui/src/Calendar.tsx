import {useEffect,useMemo,useRef,useState,type CSSProperties} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import type {Result} from './contracts';
import type {TileItem} from './home-overview';
import {calendarTimeline,coveredBy,dayOffset,itemsOn,localCivilDay,type CalendarItem,type CalendarSnapshot} from './calendar-contract';
import {fictionalCalendar} from './calendar-sample';
import './calendar.css';

const utcDate=(d:string)=>new Date(d+'T00:00:00Z');
const weekdayLabel=new Intl.DateTimeFormat(undefined,{weekday:'short',timeZone:'UTC'});
const selectedLabel=new Intl.DateTimeFormat(undefined,{weekday:'long',month:'long',day:'numeric',timeZone:'UTC'});
const monthLabel=new Intl.DateTimeFormat(undefined,{month:'long',year:'numeric',timeZone:'UTC'});
const modes=['Month','Week','Day'] as const;
type Mode=typeof modes[number];
function monday(day:string){return dayOffset(day,-((utcDate(day).getUTCDay()+6)%7))}
function monthGrid(day:string){
 const first=day.slice(0,7)+'-01',start=monday(first),following=utcDate(first);
 following.setUTCMonth(following.getUTCMonth()+1);
 const n=Math.ceil((following.getTime()-Date.parse(start))/(7*86400000))*7;
 return Array.from({length:n},(_,i)=>dayOffset(start,i));
}
function Chevron({direction}:{direction:'left'|'right'}){
 return <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none"><path d={direction==='left'?'m10 3-5 5 5 5':'m6 3 5 5-5 5'} stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>;
}
function TimeRange({event,zone,day}:{event:CalendarItem;zone:string;day:string}){
 if(event.allDay)return <>All day</>;
 const clock=new Intl.DateTimeFormat(undefined,{timeZone:zone,hour:'numeric',minute:'2-digit'});
 const start=event.firstDay<day?'Continues':clock.format(new Date(event.start));
 const end=event.lastDay>day?'Next day':clock.format(new Date(event.end));
 return <><time dateTime={event.start}>{start}</time><span aria-hidden="true">–</span><time dateTime={event.end}>{end}</time></>;
}
function EventDetail({event,zone}:{event:CalendarItem;zone:string}){
 const date=new Intl.DateTimeFormat(undefined,{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
 const dateTime=new Intl.DateTimeFormat(undefined,{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZone:zone,timeZoneName:'short'});
 const first=event.allDay?date.format(utcDate(event.firstDay)):dateTime.format(new Date(event.start));
 const last=event.allDay?date.format(utcDate(event.lastDay)):dateTime.format(new Date(event.end));
 return <dl className="wp-calendar-detail">
  {event.allDay?<><dt>All day</dt><dd>{first}{first!==last?' – '+last:''}</dd></>:
   <><dt>Starts</dt><dd>{first}</dd><dt>Ends</dt><dd>{last}</dd><dt>Time zone</dt><dd>{zone}</dd></>}
 </dl>;
}
function EventButton({item,zone,day,opened,onClick,className='',style}:{item:CalendarItem;zone:string;day:string;opened:boolean;onClick:()=>void;className?:string;style?:CSSProperties}){
 return <button type="button" className={'wp-calendar-event-button '+className} aria-expanded={opened} aria-controls="wp-calendar-event-detail" onClick={onClick} style={style}>
  <span className="wp-calendar-event-title">{item.title}</span>
  <span className="wp-calendar-event-time"><TimeRange event={item} zone={zone} day={day}/></span>
 </button>;
}
function DaySchedule({snapshot,day,example,mode,fictionalReminders}:{snapshot?:CalendarSnapshot;day:string;example:boolean;mode:Mode;fictionalReminders?:readonly TileItem[]}){
 const rows=useMemo(()=>itemsOn(snapshot,day).filter(row=>row.kind==='event'),[snapshot,day]);
 const covered=coveredBy(snapshot,day),zone=snapshot?.timeZone??'UTC';
 const allDay=rows.filter(row=>row.allDay),timed=rows.filter(row=>!row.allDay);
 const timeline=useMemo(()=>mode==='Day'?calendarTimeline(timed,day,zone):null,[rows,day,zone,mode]);
 const [opened,setOpened]=useState<string|null>(null);
 const detail=useRef<HTMLDivElement>(null);
 useEffect(()=>setOpened(null),[day,snapshot]);
 const selected=rows.find(row=>row.key===opened);
 useEffect(()=>{if(selected&&detail.current)detail.current.scrollIntoView({block:'nearest',behavior:'auto'})},[selected]);
 const choose=(key:string)=>setOpened(old=>old===key?null:key);
 const clock=new Intl.DateTimeFormat(undefined,{timeZone:zone,hour:'numeric',minute:'2-digit'});
 const clockZone=new Intl.DateTimeFormat(undefined,{timeZone:zone,hour:'numeric',minute:'2-digit',timeZoneName:'short'});
 const tickLabels=timeline?.ticks.map(t=>clock.format(new Date(t.instant)))??[];
 return <section className="wp-calendar-agenda" aria-label={selectedLabel.format(utcDate(day))}>
  <div className={"wp-calendar-section-heading"+(mode==='Day'?' sr-only':'')}><h3>{selectedLabel.format(utcDate(day))}</h3>{covered&&rows.length>0&&<span className="wp-calendar-count">{rows.length} {rows.length===1?'event':'events'}{snapshot?.truncated?'+':''}</span>}</div>
  {!covered?<p className="wp-calendar-empty">{snapshot?'Outside the available dates':'Events appear here once connected.'}</p>:!rows.length?<p className="wp-calendar-empty">{snapshot?.truncated?'No returned events':snapshot?.coverage==='selected-device-query-only'?'No events returned on this device today':'No events in the selected calendars'}</p>:<>
   {allDay.length>0&&<div className="wp-calendar-all-day"><span className="wp-calendar-all-label">All day</span><div>{allDay.map(item=><EventButton key={item.key} item={item} zone={zone} day={day} opened={opened===item.key} onClick={()=>choose(item.key)} className="wp-calendar-all-event"/>)}</div></div>}
   {timeline?<div className="wp-calendar-timeline" aria-label="Timed calendar events" style={{height:timeline.height+24}}>
    <div className="wp-calendar-time-axis" aria-hidden="true">
     {timeline.ticks.map((tick,i)=><span key={tick.instant} style={{top:tick.top}}>{tickLabels.filter(t=>t===tickLabels[i]).length>1?clockZone.format(new Date(tick.instant)):tickLabels[i]}</span>)}
    </div>
    <div className="wp-calendar-time-grid">
     {timeline.ticks.map(tick=><span key={tick.instant} className="wp-calendar-gridline" aria-hidden="true" style={{top:tick.top}}/>)}
     {timeline.blocks.map(({item,top,height,lane,lanes})=><EventButton key={item.key} item={item} zone={zone} day={day} opened={opened===item.key} onClick={()=>choose(item.key)} className="wp-calendar-timed-event" style={{top,height,left:'calc('+(100*lane/lanes)+'% + 3px)',width:'calc('+(100/lanes)+'% - 6px)'}}/>)}
    </div>
   </div>:timed.length>0?<div className="wp-calendar-dense-list" aria-label="Timed calendar events">{timed.map(item=><EventButton key={item.key} item={item} zone={zone} day={day} opened={opened===item.key} onClick={()=>choose(item.key)} className="wp-calendar-dense-event"/>)}</div>:null}
   <div ref={detail} id="wp-calendar-event-detail" hidden={!selected}>{selected&&<section className="wp-calendar-detail-section" aria-label="Event details"><h4>{selected.title}</h4><EventDetail event={selected} zone={zone}/></section>}</div>
  </>}
  {example&&fictionalReminders?.length?<section className="wp-calendar-reminders"><h4>Reminders <span>· Fictional</span></h4><ul>{fictionalReminders.map((row,i)=><li key={i}><span className="wp-calendar-reminder-marker" aria-hidden="true"/><span>{row.title}</span>{(row.when||row.detail)&&<span className="wp-calendar-event-time">{row.when||row.detail}</span>}</li>)}</ul></section>:null}
 </section>;
}
export function Calendar({result,fictionalItems,fictionalDay,fictionalSnapshot}:{result:Result;fictionalItems?:readonly TileItem[];fictionalDay?:string;fictionalSnapshot?:CalendarSnapshot}){
 const [example,setExample]=useState(Boolean(fictionalItems)),[mode,setMode]=useState<Mode>('Month');
 const [selected,setSelected]=useState(localCivilDay),[expired,setExpired]=useState(false);
 const actual=result.status==='ready'?result.calendar:undefined;
 useEffect(()=>{setExpired(false);if(actual){const remain=actual.expiresAt-performance.now();if(remain<=0){setExpired(true);return}const id=window.setTimeout(()=>setExpired(true),remain);return()=>window.clearTimeout(id)}},[actual]);
 const exampleSnapshot=useMemo(()=>fictionalSnapshot??fictionalCalendar(fictionalDay),[fictionalDay,fictionalSnapshot]);
 const snapshot=example?exampleSnapshot:actual&&!expired&&actual.expiresAt>performance.now()?actual:undefined;
 const today=snapshot?.day??localCivilDay();
 useEffect(()=>{setSelected(today)},[today]);
 const month=selected.slice(0,7),dates=mode==='Month'?monthGrid(selected):mode==='Week'?Array.from({length:7},(_,i)=>dayOffset(monday(selected),i)):[];
 const step=(direction:number)=>{
   if(mode==='Day')return dayOffset(selected,direction);
   if(mode==='Week')return dayOffset(selected,7*direction);
   const next=utcDate(selected.slice(0,7)+'-01');next.setUTCMonth(next.getUTCMonth()+direction);
   const end=new Date(next);end.setUTCMonth(end.getUTCMonth()+1);end.setUTCDate(0);
   next.setUTCDate(Math.min(utcDate(selected).getUTCDate(),end.getUTCDate()));return next.toISOString().slice(0,10);
 };
 const status=example?'Fictional example · no account data':snapshot?snapshot.coverage==='selected-device-query-only'?(snapshot.truncated?'From this device · today, partial':'From this device · today only'):snapshot.truncated?'Selected calendars · partial snapshot':'Selected calendars · next 7 days':result.status==='loading'?'Loading calendar…':expired||result.status==='unavailable'?'Calendar unavailable':'Calendar not connected';
 const reminderExamples=example&&fictionalDay===selected?fictionalItems?.filter(row=>row.kind==='reminder'):undefined;
 return <div className="wp-calendar">
  <div className="wp-calendar-heading">
   <h2 className="wp-calendar-title">{mode==='Day'?selectedLabel.format(utcDate(selected)):monthLabel.format(utcDate(selected))}</h2>
   <div className="wp-calendar-actions">
    <Button variant="ghost" color="secondary" aria-label={'Previous '+mode.toLowerCase()} onClick={()=>setSelected(step(-1))}><Chevron direction="left"/></Button>
    <Button variant="ghost" color="secondary" onClick={()=>setSelected(today)}>Today</Button>
    <Button variant="ghost" color="secondary" aria-label={'Next '+mode.toLowerCase()} onClick={()=>setSelected(step(1))}><Chevron direction="right"/></Button>
   </div>
  </div>
  <div className="wp-calendar-utility">
   <div className="wp-calendar-modes" role="group" aria-label="Calendar views">{modes.map(x=><Button key={x} variant="ghost" color="secondary" pill={false} aria-pressed={mode===x} onClick={()=>setMode(x)}>{x}</Button>)}</div>
   <div className="wp-calendar-status-group"><span className="wp-calendar-state" role="status">{status}</span>{(example||!snapshot)&&<Button variant="ghost" color="secondary" aria-pressed={example} onClick={()=>{setExample(old=>!old);setMode('Month')}}>{example?'Hide example':'Show fictional example'}</Button>}</div>
  </div>
  <div className="wp-calendar-content" data-mode={mode}>
   {mode!=='Day'&&<section className="wp-calendar-month" aria-label={mode==='Month'?'Month calendar':'Week calendar'}>
    <div className="wp-calendar-grid">
     <div className="wp-calendar-weekdays" aria-hidden="true">{Array.from({length:7},(_,i)=>dayOffset('2027-03-08',i)).map(d=><span key={d}>{weekdayLabel.format(utcDate(d)).slice(0,2)}</span>)}</div>
     <div className="wp-calendar-dates" role="group" aria-label={mode==='Month'?'Month dates':'Week dates'}>{dates.map(d=>{
      const n=itemsOn(snapshot,d).filter(x=>x.kind==='event').length,known=coveredBy(snapshot,d);
      const label=known?(n?n+' returned event'+(n===1?'':'s'):snapshot!.truncated?'unknown events':'no returned events'):'no verified data';
      return <button key={d} type="button" className="wp-calendar-date" aria-label={selectedLabel.format(utcDate(d))+', '+label} aria-pressed={d===selected} aria-current={d===today?'date':undefined} data-outside={d.slice(0,7)!==month} data-coverage={known?'known':'unknown'} onClick={()=>setSelected(d)}>
       <span className="wp-calendar-day-number">{utcDate(d).getUTCDate()}</span><span className="wp-calendar-dots" aria-hidden="true">{Array.from({length:Math.min(3,n)},(_,i)=><span key={i}/>)}</span>
      </button>})}</div>
    </div>
   </section>}
   <DaySchedule snapshot={snapshot} day={selected} example={example} mode={mode} fictionalReminders={reminderExamples}/>
  </div>
  {!example&&<div className="wp-calendar-footer"><span>Ordinary reminders unavailable</span></div>}
 </div>;
}
