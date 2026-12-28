import {useEffect,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Input} from '@openai/apps-sdk-ui/components/Input';
import {Goals} from './Goals';
import {lifeAreas,horizonLabel,type AreaId,type Horizon} from './goals-life';
import {addDemoGoal,decodeDemoGoals,demoGoalLife,demoGoalResult,initialDemoGoals,newDemoMilestone,rateDemoArea,replaceDemoGoal,type DemoGoal,type DemoGoalsState} from './demo-goals';
import './demo-goals.css';

// Frame is sandboxed without same-origin storage. Only its explicit fictional
// wrapper holds per-tab session state; this never contacts the provider.
export function useDemoGoals(){
 const [state,setState]=useState(initialDemoGoals);
 const edited=useRef(false);
 useEffect(()=>{
  function load(e:MessageEvent){if(e.source!==window.parent||e.data?.type!=='waypoint-demo-goals-state'||edited.current)return;const parsed=decodeDemoGoals(e.data.state);if(parsed)setState(parsed)}
  window.addEventListener('message',load);
  window.parent.postMessage({type:'waypoint-demo-goals-request'},'*');
  return()=>window.removeEventListener('message',load);
 },[]);
 const commit=(next:DemoGoalsState|null)=>{if(!next)return false;edited.current=true;setState(next);window.parent.postMessage({type:'waypoint-demo-goals-save',state:next},'*');return true};
 const reset=()=>{edited.current=true;setState(initialDemoGoals());window.parent.postMessage({type:'waypoint-demo-goals-reset'},'*')};
 return {state,commit,reset};
}
export function DemoGoals({state,commit,reset}:{state:DemoGoalsState;commit:(next:DemoGoalsState|null)=>boolean;reset:()=>void}){
 const [mode,setMode]=useState<'view'|'add'|'edit'|'rating'>('view');
 const [draft,setDraft]=useState<DemoGoal|null>(null),[name,setName]=useState(''),[first,setFirst]=useState(''),[criterion,setCriterion]=useState('');
 const [rankingArea,setRankingArea]=useState<AreaId>('health'),[rating,setRating]=useState(state.review.ratings.health??1);
 const [message,setMessage]=useState('');
 const close=()=>{setMode('view');setDraft(null);setMessage('')};
 const edit=(id:number)=>{const goal=state.goals.find(g=>g.id===id);setDraft(goal?{...goal,milestones:goal.milestones.map(m=>({...m}))}:null);setFirst('');setCriterion('');setMode('edit');setMessage('')};
 const save=(next:DemoGoalsState|null)=>{if(commit(next)){close()}else setMessage('Check the example fields. This change was not saved.')};
 return <div className="demo-goals-editor">
  <div className="demo-goals-actions"><span className="text-secondary text-xs">Fictional example · changes stay in this browser tab</span><div>
   <Button size="lg" color="secondary" variant="ghost" onClick={()=>{setName('');setFirst('');setMode('add')}}>Add goal</Button>
   <Button size="lg" color="secondary" variant="ghost" disabled={!state.goals.length} onClick={()=>edit(state.goals[0].id)}>Edit goals</Button>
   <Button size="lg" color="secondary" variant="ghost" onClick={()=>{setRankingArea('health');setRating(state.review.ratings.health??1);setMode('rating')}}>Rate life areas</Button>
   <Button size="lg" color="secondary" variant="ghost" onClick={()=>{reset();close()}}>Reset example</Button>
  </div></div>
  {mode!=='view'&&<section className="demo-goals-form" aria-label={mode==='add'?'Add fictional goal':mode==='edit'?'Edit fictional goal':'Rate fictional life area'}>
   {mode==='add'?<>
    <label>Goal name<Input size="2xl" value={name} maxLength={120} onChange={e=>setName(e.target.value)}/></label>
    <label>First milestone (optional)<Input size="2xl" value={first} maxLength={120} onChange={e=>setFirst(e.target.value)}/></label>
    <Button size="2xl" color="primary" disabled={!name.trim()||state.goals.length>=30} onClick={()=>save(addDemoGoal(state,name,first))}>Add example goal</Button>
   </>:mode==='edit'&&draft?<>
     <label>Goal to edit<select aria-label="Goal to edit" value={draft.id} onChange={e=>edit(Number(e.target.value))}>{state.goals.map(g=><option key={g.id} value={g.id}>{g.title}</option>)}</select></label>
     <div className="demo-goals-fields">
      <label>Goal name<Input size="2xl" value={draft.title} maxLength={120} onChange={e=>setDraft({...draft,title:e.target.value})}/></label>
      <label>Target date<Input size="2xl" type="date" value={draft.targetDate??''} onChange={e=>setDraft({...draft,targetDate:e.target.value||null})}/></label>
      <label>Life area<select aria-label="Life area" value={draft.areaId??''} onChange={e=>setDraft({...draft,areaId:(e.target.value||null) as AreaId|null})}><option value="">Uncategorized</option>{lifeAreas.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
      <label>Planning horizon<select aria-label="Planning horizon" value={draft.horizon??''} onChange={e=>setDraft({...draft,horizon:(e.target.value||null) as Horizon|null})}><option value="">Unspecified</option>{(['near','year','multi-year'] as const).map(h=><option key={h} value={h}>{horizonLabel(h)}</option>)}</select></label>
     </div>
     <div className="demo-goals-milestones" aria-label="Edit milestones">
      {draft.milestones.map((m,i)=><div key={m.id} className="demo-goals-fields">
       <label>Milestone {i+1}<Input size="2xl" value={m.title} maxLength={120} onChange={e=>setDraft({...draft,milestones:draft.milestones.map(x=>x.id===m.id?{...x,title:e.target.value}:x)})}/></label>
       <label>Completion criterion {i+1}<Input size="2xl" value={m.completionCriterion} maxLength={160} onChange={e=>setDraft({...draft,milestones:draft.milestones.map(x=>x.id===m.id?{...x,completionCriterion:e.target.value}:x)})}/></label>
       <label className="demo-goals-check"><input type="checkbox" checked={m.done} onChange={e=>setDraft({...draft,milestones:draft.milestones.map(x=>x.id===m.id?{...x,done:e.target.checked}:x)})}/> Complete milestone {i+1}</label>
      </div>)}
     </div>
     <div className="demo-goals-fields"><label>New milestone<Input size="2xl" value={first} maxLength={120} onChange={e=>setFirst(e.target.value)}/></label><label>New completion criterion<Input size="2xl" value={criterion} maxLength={160} onChange={e=>setCriterion(e.target.value)}/></label></div>
     <Button size="2xl" color="secondary" variant="outline" disabled={!first.trim()||!criterion.trim()||draft.milestones.length>=30} onClick={()=>{const next=newDemoMilestone(state,draft,first,criterion);if(next){setDraft(next);setFirst('');setCriterion('')}}}>Add milestone to draft</Button>
     <Button size="2xl" color="primary" disabled={!draft.title.trim()||draft.milestones.some(m=>!m.title.trim()||!m.completionCriterion.trim())} onClick={()=>save(replaceDemoGoal(state,draft))}>Save example goal</Button>
   </>:mode==='rating'?<>
     <label>Life area<select aria-label="Life area" value={rankingArea} onChange={e=>{const a=e.target.value as AreaId;setRankingArea(a);setRating(state.review.ratings[a]??1)}}>{lifeAreas.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
     <label>Rating (1–10)<select aria-label="Rating (1–10)" value={rating} onChange={e=>setRating(Number(e.target.value))}>{Array.from({length:10},(_,i)=><option key={i} value={i+1}>{i+1}</option>)}</select></label>
     <Button size="2xl" color="primary" onClick={()=>save(rateDemoArea(state,rankingArea,rating))}>Save example rating</Button>
   </>:null}
   {message&&<p role="alert" className="text-secondary text-sm">{message}</p>}
   <Button size="2xl" color="secondary" variant="ghost" onClick={close}>Cancel</Button>
  </section>}
  <Goals result={demoGoalResult(state)} life={demoGoalLife(state)}/>
 </div>
}
