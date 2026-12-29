import {deployedAccountRemindersAccess} from './reminders-account-contract';
import {useEffect,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {connectHost} from './host';
import {disconnected,type View,type Result} from './contracts';
import {Habits} from './Habits';
import {Goals} from './Goals';
import {Reminders} from './Reminders';
import {TodayAgenda} from './TodayAgenda';
import {Memory} from './Memory';
import {MEMORY_PREVIEWS_ENABLED} from './memory-selected';
import {HealthTab} from './HealthTab';
import {Learning} from './Learning';
import {NOTEBOOK_LEARNING_ENABLED} from './learning-notebook';
import {deployedLearningAccess} from './learning-contract';
import {deployedCalendarAccess} from './calendar-contract';
import {summarizeTile,pruneSummaries,tileLabels,type TileSummaries,type TileKey} from './home-overview';
import {useNavOrder} from './use-nav-order';
import {readActiveView,saveActiveView} from './view-preference';
import './shell.css';
const reviewProviderUI=import.meta.env.WAYPOINT_OPTIONAL_UI!=='off';



export function App(){
 const [view,setView]=useState<View>(readActiveView);
 const activeView=useRef<View>(view);
 const [tiles,setTiles]=useState<TileSummaries>({});
 const [result,setResult]=useState<Result>(()=>disconnected(view));
 const [ready,setReady]=useState(false);
 const [privacyEpoch,bumpPrivacy]=useState(0);
 const bridge=useRef<ReturnType<typeof connectHost>|null>(null);
 const nav=useRef<HTMLElement|null>(null);
 const body=useRef<HTMLDivElement|null>(null);
 const navOrder=useNavOrder(nav);
 const tabs:ReadonlyArray<[View,string]>=[['today','Home'],...navOrder.order.map((id):[View,string]=>[id,id==='calendar'?'Calendar':tileLabels[id]])];
 const [navOverflow,setNavOverflow]=useState('none');
 // A restored offscreen mobile tab should be visible without loading its data
 // or scrolling the document. The user still explicitly selects to read.
 useEffect(()=>{
  const el=nav.current,active=el?.querySelector<HTMLElement>('[aria-pressed="true"]');
  if(!el||!active)return;
  const outer=el.getBoundingClientRect(),item=active.getBoundingClientRect();
  if(item.right>outer.right)el.scrollBy({left:item.right-outer.right,behavior:'instant'});
  else if(item.left<outer.left)el.scrollBy({left:item.left-outer.left,behavior:'instant'});
 },[view]);
 useEffect(()=>{
  const b=connectHost(r=>{setResult(r);if(r.status==='closed'||r.status==='idle'){setTiles({});if(r.status==='closed'||(reviewProviderUI&&NOTEBOOK_LEARNING_ENABLED&&activeView.current==='learning'))bumpPrivacy(n=>n+1);return;}const current=activeView.current;if(current==='today'||current==='tasks')return;setTiles(prev=>{const next={...pruneSummaries(prev)},entry=summarizeTile(current,r);if(entry)next[current]=entry;else delete next[current];return next;});},setReady);
  bridge.current=b;
  if(activeView.current==='today'&&'loadInitialHome' in b&&typeof b.loadInitialHome==='function')b.loadInitialHome();
  const hidden=()=>{if(document.visibilityState!=='visible'){setTiles({});bumpPrivacy(n=>n+1)}};
  document.addEventListener('visibilitychange',hidden);
  return()=>{document.removeEventListener('visibilitychange',hidden);b.dispose();bridge.current=null};
 },[]);
 useEffect(()=>{
  const el=nav.current;
  if(!el)return;
  const measure=()=>{
   const max=Math.max(0,el.scrollWidth-el.clientWidth);
   const offset=Math.min(max,Math.abs(el.scrollLeft));
   const before=offset>1,after=max-offset>1;
   setNavOverflow(before?(after?'both':'before'):(after?'after':'none'));
  };
  measure();
  el.addEventListener('scroll',measure,{passive:true});
  const observer=new ResizeObserver(measure);
  observer.observe(el);
  for(const button of el.querySelectorAll('button'))observer.observe(button);
  return()=>{el.removeEventListener('scroll',measure);observer.disconnect()};
 },[]);
 useEffect(()=>{
  const entries=Object.values(tiles);if(!entries.length)return;
  const next=Math.min(...entries.map(x=>x!.expiresAt));
  const id=window.setTimeout(()=>setTiles(prev=>pruneSummaries(prev)),Math.max(1,next-performance.now()+1));
  return()=>window.clearTimeout(id);
 },[tiles]);
 useEffect(()=>{
   const el=body.current;if(view!=='today'||!el)return;
   const measure=()=>{const max=el.scrollHeight-el.clientHeight,top=el.scrollTop>1,bottom=max-el.scrollTop>1;el.dataset.scrollEdge=top?(bottom?'both':'before'):(bottom?'after':'none');if(max>1)el.tabIndex=0;else el.removeAttribute('tabindex');};
   measure();el.addEventListener('scroll',measure,{passive:true});
   const observer=new ResizeObserver(measure);observer.observe(el);for(const child of el.children)observer.observe(child);
   return()=>{observer.disconnect();el.removeEventListener('scroll',measure)};
 },[view,result.status,tiles]);
 function navigate(id:View){saveActiveView(id);activeView.current=id;if(id!==view){setView(id);setResult(disconnected(id))}bridge.current?.load(id)}
 const closed=result.status==='closed';
 const learningAccess=deployedLearningAccess();
 const local=view==='health'||(view==='calendar'&&deployedCalendarAccess()!=='read')||(view==='learning'&&learningAccess==='off');
 const message=closed?'Dashboard closed.':local?disconnected(view).message:result.status==='loading'?'Loading selected view.':
  result.message??(result.status==='ready'?'Read-only view loaded.':result.status==='idle'?'Open a tab to load its view.':'Not connected.');
 const retry=ready&&!local&&!closed&&view!=='learning'&&result.status==='unavailable';
 return <main className={"dashboard-shell wp-shell"+(view==='today'?' home-shell':'')}>
  <p id="nav-reorder-help" className="sr-only">Drag a tab to rearrange navigation. On touch, hold and drag. Alt plus Left or Right arrow moves the focused tab. Home stays first.</p>
  <nav ref={nav} aria-describedby="nav-reorder-help" className="tabs" data-overflow={navOverflow} aria-label="Waypoint views">
   {tabs.map(([id,label])=><Button key={id} className="nav-tab" size="3xl" pill={false} variant="ghost" color="secondary" selected={id===view} aria-pressed={id===view} disabled={closed} data-nav-key={id} data-drop-target={navOrder.target===id?true:undefined}
    draggable={!closed&&id!=='today'} aria-keyshortcuts={id!=='today'?'Alt+ArrowLeft Alt+ArrowRight':undefined}
    onDragStart={e=>{if(id!=='today')navOrder.start(id,e)}} onDragEnd={navOrder.end}
    onDragOver={e=>{if(id!=='today')navOrder.over(id,e)}} onDrop={e=>{if(id!=='today')navOrder.drop(id,e)}}
    onKeyDown={e=>{if(id!=='today')navOrder.keyboard(id,e)}}
    onClick={e=>{if(!e.nativeEvent.isTrusted||!navOrder.allowClick())return;navigate(id)}}><span className="nav-tab-label" data-label={label}><span>{label}</span></span></Button>)}
  </nav>
  <p className="sr-only" aria-live="polite">{navOrder.announcement}</p>
  <p className={closed?'wp-shell-closed text-secondary text-sm':'sr-only'} role="status">{message}</p>
  {retry&&<div className="wp-shell-retry">
   <Button className="wp-shell-retry-button" size="3xl" variant="ghost" color="secondary" onClick={e=>{if(e.nativeEvent.isTrusted)bridge.current?.load(view)}}>Try again</Button>
  </div>}
  {!closed&&<div ref={body} key={view+':'+privacyEpoch} className="view-body" aria-busy={result.status==='loading'}>
   {view==='today'?(result.browserHome?<section className="plain-section">
     <h2>Habit totals</h2>
     {result.browserHome.state==='ready'
      ?<p>{result.browserHome.aggregate.done} of {result.browserHome.aggregate.total} completed</p>
      :<p role="status">{result.browserHome.state==='loading'?'Loading habit totals…':result.browserHome.state==='paused'?'Habit totals paused.':'Habit totals unavailable.'}</p>}
    </section>:<Habits result={result} tiles={tiles} ready={ready} navigate={navigate}/>):view==='goals'?<Goals result={result}/>:view==='tasks'?<Reminders result={result} accountAccess={reviewProviderUI?deployedAccountRemindersAccess():'off'} readAccountList={reviewProviderUI&&ready?key=>bridge.current?.readAccountList(key)??Promise.resolve(null):undefined}/>:
    view==='calendar'?<TodayAgenda result={result}/>:view==='memory'?<Memory result={result} readSelected={ready&&MEMORY_PREVIEWS_ENABLED?ids=>bridge.current?.readMemoryPreviews(ids)??Promise.resolve(null):undefined}/>:view==='learning'?<Learning snapshot={result.learning} status={result.status}
      readNotebook={reviewProviderUI&&ready&&NOTEBOOK_LEARNING_ENABLED&&typeof bridge.current?.readNotebookSelected==='function'?()=>bridge.current?.readNotebookSelected()??Promise.resolve({status:'unavailable'}):undefined}
      writer={ready&&learningAccess==='prepare'?{
        prepare:request=>bridge.current?.prepareLearning(request)??Promise.resolve({status:'unavailable'}),
        open:(requestId,url)=>bridge.current?.openLearningConfirmation(requestId,url)??Promise.resolve(false),
      }:undefined}/>:<HealthTab/>}
  </div>}
 </main>;
}
