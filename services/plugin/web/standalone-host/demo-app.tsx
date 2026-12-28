import {useEffect,useMemo,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {connectHost} from './host';
import {disconnected,type View,type Result} from './contracts';
import {Habits} from './Habits';
import {DemoGoals,useDemoGoals} from './demo-goals-editor';
import {addDemoGoal,demoGoalResult,demoGoalTile} from './demo-goals';
import {Reminders} from './Reminders';
import {TodayAgenda} from './TodayAgenda';
import {Memory} from './Memory';
import {MEMORY_PREVIEWS_ENABLED} from './memory-selected';
import {initialMockMemory,addMockMemory,mockMemoryTile,mockMemoryRecent} from './mock-memory';
import {HealthTab} from './HealthTab';
import {Learning} from './Learning';
import {deployedLearningAccess} from './learning-contract';
import {deployedCalendarAccess} from './calendar-contract';
import {summarizeTile,pruneSummaries,tileLabels,type TileSummaries,type TileKey} from './home-overview';
import {useNavOrder} from './use-nav-order';
import {viewName} from './view-preference';
import {initialMockResult,initialMockTiles,toggleMockHabit,addMockHabit,fictionalToday,initialMockLearning,mockLearningTile,addMockLearningItem} from './mock-fixture';
import {initialMockCalendar,addMockCalendar,mockCalendarTile,mockCalendarSnapshot} from './mock-calendar';
import './shell.css';



export function App(){
 const [view,setView]=useState<View>(()=>viewName(document.querySelector<HTMLMetaElement>('meta[name=waypoint-fixture-view]')?.content)??'today');
 const activeView=useRef<View>(view);
 const [tiles,setTiles]=useState<TileSummaries>(initialMockTiles);
 const demoGoals=useDemoGoals();
 const [agenda,setAgenda]=useState(initialMockCalendar);
 const agendaTile=useMemo(()=>mockCalendarTile(agenda),[agenda]);
 const agendaSnapshot=useMemo(()=>mockCalendarSnapshot(agenda,fictionalToday),[agenda]);
 const [mockMemory,setMockMemory]=useState(initialMockMemory);
 const [mockLearning,setMockLearning]=useState(initialMockLearning);
 const mockHome=useRef<Result>(initialMockResult());
 const [result,setResult]=useState<Result>(()=>view==='today'?mockHome.current:view==='goals'?demoGoalResult(demoGoals.state):disconnected(view));
 const [ready,setReady]=useState(false);
 const [privacyEpoch,bumpPrivacy]=useState(0);
 const bridge=useRef<ReturnType<typeof connectHost>|null>(null);
 const nav=useRef<HTMLElement|null>(null);
 const body=useRef<HTMLDivElement|null>(null);
 const navOrder=useNavOrder(nav);
 const tabs:ReadonlyArray<[View,string]>=[['today','Home'],...navOrder.order.map((id):[View,string]=>[id,id==='calendar'?'Calendar':tileLabels[id]])];
 const [navOverflow,setNavOverflow]=useState('none');
 useEffect(()=>{
  const el=nav.current,active=el?.querySelector<HTMLElement>('[aria-pressed="true"]');
  if(!el||!active)return;
  const outer=el.getBoundingClientRect(),item=active.getBoundingClientRect();
  if(item.right>outer.right)el.scrollBy({left:item.right-outer.right,behavior:'instant'});
  else if(item.left<outer.left)el.scrollBy({left:item.left-outer.left,behavior:'instant'});
 },[view]);
 useEffect(()=>{
  const b=connectHost(r=>{setResult(r);if(r.status==='closed'||r.status==='idle'){setTiles({});if(r.status==='closed')bumpPrivacy(n=>n+1);return;}const current=activeView.current;void current;},value=>{setReady(value);if(value&&activeView.current!=='today'&&activeView.current!=='goals')bridge.current?.load(activeView.current)},undefined,undefined,undefined,'read',true);
  bridge.current=b;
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
 function navigate(id:View){window.parent.postMessage({type:'waypoint-fixture-view',view:id},'*');activeView.current=id;if(id!==view){setView(id);setResult(id==='today'?mockHome.current:id==='goals'?demoGoalResult(demoGoals.state):disconnected(id))}if(id!=='today'&&id!=='goals')bridge.current?.load(id)}
 const mockRecent=useMemo(()=>view==='memory'&&result.status==='ready'?mockMemoryRecent(mockMemory):undefined,[view,result.status,mockMemory]);
 const homeTiles={...tiles,goals:demoGoalTile(demoGoals.state),calendar:agendaTile,...(result.status==='ready'?{memory:mockMemoryTile(mockMemory),learning:mockLearningTile(mockLearning)}:{})};
 const closed=result.status==='closed';
 const learningAccess=deployedLearningAccess();
 const local=view==='health'||(view==='calendar'&&deployedCalendarAccess()!=='read')||(view==='learning'&&learningAccess==='off');
 const message=closed?'Dashboard closed.':view==='goals'?'Fictional goals example.':local?disconnected(view).message:result.status==='loading'?'Loading selected view.':
  result.message??(result.status==='ready'?'Read-only view loaded.':result.status==='idle'?'Open a tab to load its view.':'Not connected.');
 const retry=ready&&!local&&!closed&&view!=='learning'&&view!=='goals'&&result.status==='unavailable';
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
  {!closed&&<div ref={body} key={view+':'+privacyEpoch} className="view-body" aria-busy={view!=='goals'&&result.status==='loading'}>
   {view==='today'?<Habits result={result} tiles={homeTiles} ready={ready} navigate={navigate} fictionalToday={fictionalToday} onToggleToday={(key,date,completed)=>{mockHome.current=toggleMockHabit(mockHome.current,key,date,completed);setResult(mockHome.current)}} onFictionalAdd={(section,draft)=>{if(section==="calendar"){const next=addMockCalendar(agenda,draft,fictionalToday);if(next===agenda)return false;setAgenda(next);return true;}if(section==="habits"){const next=addMockHabit(mockHome.current,draft.title);if(next===mockHome.current)return false;mockHome.current=next;setResult(next);return true;}if(section==='goals')return demoGoals.commit(addDemoGoal(demoGoals.state,draft.title,draft.detail));if(section==="memory"){const next=addMockMemory(mockMemory,draft.title);if(next===mockMemory)return false;setMockMemory(next);return true;}if(section==="learning"){const next=addMockLearningItem(mockLearning,draft);if(next===mockLearning)return false;setMockLearning(next);return true;}return false;}}/>:view==='goals'?<DemoGoals state={demoGoals.state} commit={demoGoals.commit} reset={demoGoals.reset}/>:view==='tasks'?<Reminders result={result} accountAccess="read" readAccountList={ready?key=>bridge.current?.readAccountList(key)??Promise.resolve(null):undefined}/>:
    view==='calendar'?<TodayAgenda result={result} fictionalItems={agendaTile.items} fictionalDay={fictionalToday} fictionalSnapshot={agendaSnapshot}/>:view==='memory'?<Memory result={result} recent={mockRecent} readSelected={ready&&MEMORY_PREVIEWS_ENABLED?ids=>bridge.current?.readMemoryPreviews(ids)??Promise.resolve(null):undefined}/>:view==='learning'?<Learning snapshot={result.learning} status={result.status} fictional={{library:mockLearning,onChange:setMockLearning}}
      readNotebook={ready?()=>bridge.current?.readNotebookSelected()??Promise.resolve({status:'unavailable'}):undefined}
      writer={ready&&learningAccess==='prepare'?{
        prepare:request=>bridge.current?.prepareLearning(request)??Promise.resolve({status:'unavailable'}),
        open:(requestId,url)=>bridge.current?.openLearningConfirmation(requestId,url)??Promise.resolve(false),
      }:undefined}/>:<HealthTab/>}
  </div>}
 </main>;
}
