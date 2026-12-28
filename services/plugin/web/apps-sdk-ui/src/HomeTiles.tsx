import {useEffect,useRef} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Plus,Flag,Calendar as CalendarIcon,Heart,Brain,BookOpen,Document,CheckCircle} from '@openai/apps-sdk-ui/components/Icon';
import {tileLabels,type TileKey,type TileSummaries,type TileItem} from './home-overview';
import {addLabel,type AddSection} from './HomeAddDialog';
import {deployedCalendarAccess} from './calendar-contract';
import {deployedLearningAccess} from './learning-contract';
const icons={goals:Flag,calendar:CalendarIcon,health:Heart,memory:Brain,learning:BookOpen,tasks:CheckCircle};
export function AgendaRow({item}:{item:TileItem}){
 return <li data-kind={item.kind??"event"}><div className="home-row-copy"><strong className={item.kind==="reminder"?"agenda-reminder-label":undefined}>{item.kind==="reminder"&&<span className="agenda-reminder-square" aria-hidden="true"/>}{item.title}</strong>{(item.detail||item.location)&&<span>{item.detail}{item.location?(item.detail?" · ":"")+item.location:""}</span>}</div>{item.when&&<time>{item.when}</time>}</li>
}
function healthDetail(item:TileItem){
 return item.metric?.kind==='sleep'?item.detail.replace(/\s*·\s*\d+(?:\.\d+)?%\s*goal\s*$/i,''):item.detail;
}
function MetricRing({metric,title}:{metric:NonNullable<TileItem['metric']>;title:string}){
 const circumference=2*Math.PI*22;
 const amount=metric.ratio===undefined?undefined:Math.min(1,Math.max(0,metric.ratio));
 return <div className="home-health-figure" data-metric={metric.kind}>
   <svg viewBox="0 0 56 56" width="76" height="76" aria-hidden="true">
     <circle cx="28" cy="28" r="22" className="health-ring-track" fill="none" strokeWidth="4"/>
     {amount!==undefined&&<circle cx="28" cy="28" r="22" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeDasharray={circumference} strokeDashoffset={circumference*(1-amount)} transform="rotate(-90 28 28)"/>}
   </svg><b className="health-ring-value">{metric.value}</b>
   <span className="sr-only">{title}</span>
 </div>
}
function CourseThumbnail({index}:{index:number}){
 // Local abstract teaching visual, not a fetched or asserted provider thumbnail.
 return <svg width="48" height="34" viewBox="0 0 48 34" className={'course-thumbnail course-thumbnail-'+index%4} aria-hidden="true">
   <rect width="48" height="34" rx="4" fill="currentColor" opacity=".13"/>
   {index%4===0?<><rect x="9" y="9" width="18" height="16" rx="2" fill="currentColor" opacity=".42"/><circle cx="30" cy="13" r="7" fill="currentColor" opacity=".8"/><path d="M15 20h19" stroke="currentColor" strokeWidth="2"/></>:index%4===1?<><path d="M8 10h20v12H16l-5 5v-5H8z" fill="currentColor" opacity=".65"/><path d="M22 12h18v12h-5l-4 4v-4h-9z" fill="currentColor" opacity=".35"/><path d="M12 15h10m-10 4h6m7-2h11" stroke="currentColor"/></>:index%4===2?<><rect x="7" y="8" width="34" height="18" rx="3" fill="currentColor" opacity=".35"/><path d="m17 13-5 4 5 4m14-8 5 4-5 4m-6-9-3 10" stroke="currentColor" strokeWidth="2" fill="none"/></>:<><circle cx="31" cy="12" r="5" fill="currentColor"/><path d="m6 27 12-13 10 9 8-5 6 9z" fill="currentColor" opacity=".6"/></>}
 </svg>
}
export function HomeTile({tile,cache,ready,primary=false,span,onAdd,navigate}:{tile:TileKey;cache:TileSummaries;ready:boolean;primary?:boolean;span:number;onAdd?:(section:AddSection)=>void;navigate:(key:TileKey)=>void}){
 const inactive=tile==='health'||(tile==='calendar'&&deployedCalendarAccess()==='off')||(tile==='learning'&&deployedLearningAccess()==='off');
 const entry=cache[tile];const summary=entry&&entry.expiresAt>performance.now()?entry:undefined;
 const value=summary?.value??(inactive||!ready?'Not connected':'Not loaded');
 const detail=summary&&summary.detail!=='No verified data'?summary.detail:'';
 const Icon=icons[tile];
 const list=useRef<HTMLUListElement>(null);
 useEffect(()=>{
   const el=list.current;if(!el)return;
   const measure=()=>{const max=el.scrollHeight-el.clientHeight,top=el.scrollTop>1,bottom=max-el.scrollTop>1;el.dataset.scrollEdge=top?(bottom?'both':'before'):(bottom?'after':'none');if(max>1)el.tabIndex=0;else el.removeAttribute('tabindex');};
   measure();el.addEventListener('scroll',measure,{passive:true});
   const observer=new ResizeObserver(measure);observer.observe(el);for(const row of el.children)observer.observe(row);
   return()=>{observer.disconnect();el.removeEventListener('scroll',measure)};
 },[summary?.items]);
 return <section className={'home-tile'+(primary?' home-tile-primary':'')} data-home-tile={tile} style={{'--home-span':span} as React.CSSProperties}>
  <div className="home-tile-heading"><h2><button type="button" className="home-section-link" aria-label={'Open '+tileLabels[tile]} onClick={e=>{if(e.nativeEvent.isTrusted)navigate(tile)}}><Icon width={17} height={17} aria-hidden="true"/>{tileLabels[tile]}</button></h2>
    {onAdd&&tile!=='health'&&tile!=='tasks'&&<Button color="secondary" variant="ghost" pill={false} uniform size="2xl" className="home-open" aria-label={addLabel(tile)} aria-haspopup="dialog"
      onClick={e=>{if(e.nativeEvent.isTrusted)onAdd(tile)}}><Plus width={17} height={17}/></Button>}
  </div>
  {summary?.items?.length?<ul ref={list} className={'home-recent home-recent-'+tile} aria-label={tileLabels[tile]+' overview'}>
    {summary.items.map((item,index)=>tile==='calendar'?<AgendaRow key={index} item={item}/>:<li key={index}>
      {tile==='goals'?<><div className="home-row-copy"><strong>{item.title}</strong><span>{item.detail}</span></div>{item.progress!==undefined&&<div className="goal-meter"><progress max={100} value={item.progress} aria-label={item.title+' milestone completion'}/><span>{item.progress}%</span></div>}</>:
       tile==='health'&&item.metric?<><MetricRing metric={item.metric} title={item.title}/><div className="health-ring-copy"><strong>{item.title}</strong><span>{healthDetail(item)}</span></div></>:
       tile==='memory'?<><Document width={15} height={15} aria-hidden="true"/><time>{item.when??item.detail}</time><strong>{item.title}</strong></>:
       tile==='learning'?<><CourseThumbnail index={index}/><div className="home-row-copy"><strong>{item.title}</strong><span>{item.detail}</span></div></>:
       <><strong>{item.title}</strong><span>{item.detail}</span></>}
    </li>)}
  </ul>:<div className="home-tile-value" aria-live="polite"><strong>{value}</strong>{detail&&<span>{detail}</span>}</div>}
  {tile==='calendar'&&summary&&summary.detail==='Selected calendar snapshot'&&<p className="agenda-source-note">Reminders unavailable</p>}
 </section>
}
