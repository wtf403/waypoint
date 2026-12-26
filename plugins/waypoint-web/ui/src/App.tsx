import {useEffect,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {connectHost} from './host';
import {disconnected,type View,type Result} from './contracts';
import {Habits} from './Habits';
import {Goals} from './Goals';
import {Reminders} from './Reminders';
import {Calendar} from './Calendar';
import {Memory} from './Memory';
import {HealthTab} from './HealthTab';
import {Learning} from './Learning';
import './shell.css';

const tabs:ReadonlyArray<[View,string]>=[['today','Habits'],['goals','Goals'],['tasks','Reminders'],['calendar','Calendar'],['memory','Memory'],['health','Health'],['learning','Learning']];

export function App(){
 const [view,setView]=useState<View>('today');
 const [result,setResult]=useState<Result>(disconnected('today'));
 const [ready,setReady]=useState(false);
 const [privacyEpoch,bumpPrivacy]=useState(0);
 const bridge=useRef<ReturnType<typeof connectHost>|null>(null);
 useEffect(()=>{
  const b=connectHost(r=>{setResult(r);if(r.status==='closed')bumpPrivacy(n=>n+1)},setReady);
  bridge.current=b;
  const hidden=()=>{if(document.visibilityState!=='visible')bumpPrivacy(n=>n+1)};
  document.addEventListener('visibilitychange',hidden);
  return()=>{document.removeEventListener('visibilitychange',hidden);b.dispose();bridge.current=null};
 },[]);
 const closed=result.status==='closed';
 const local=view==='health'||view==='learning';
 const message=closed?'Dashboard closed.':local?disconnected(view).message:result.status==='loading'?'Loading selected view.':
  result.message??(result.status==='ready'?'Read-only view loaded.':result.status==='idle'?'Open a tab to load its view.':'Not connected.');
 const retry=ready&&!local&&!closed&&view!=='calendar'&&result.status==='unavailable';
 return <main className="dashboard-shell wp-shell">
  <nav className="tabs" aria-label="Waypoint views">
   {tabs.map(([id,label])=><Button key={id} className="nav-tab" size="3xl" pill={false} variant="ghost" color="secondary" aria-pressed={id===view} disabled={closed}
    onClick={e=>{if(!e.nativeEvent.isTrusted)return;if(id!==view){setView(id);setResult(disconnected(id))}bridge.current?.load(id)}}>{label}</Button>)}
  </nav>
  {(view!=='calendar'||closed)&&<p className={closed?'wp-shell-closed text-secondary text-sm':'sr-only'} role="status">{message}</p>}
  {retry&&<div className="wp-shell-retry">
   <Button className="wp-shell-retry-button" size="3xl" variant="ghost" color="secondary" onClick={e=>{if(e.nativeEvent.isTrusted)bridge.current?.load(view)}}>Try again</Button>
  </div>}
  {!closed&&<div key={view+':'+privacyEpoch} className="view-body" aria-busy={result.status==='loading'}>
   {view==='today'?<Habits result={result}/>:view==='goals'?<Goals result={result}/>:view==='tasks'?<Reminders result={result}/>:
    view==='calendar'?<Calendar result={result} ready={ready} onRefresh={()=>bridge.current?.load('calendar')}/>:view==='memory'?<Memory result={result} onPreview={ids=>bridge.current?.previewMemory(ids)} onClearPreview={()=>bridge.current?.clearMemoryPreview()}/>:view==='learning'?<Learning/>:<HealthTab/>}
  </div>}
 </main>;
}
