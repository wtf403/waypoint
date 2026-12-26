import {useEffect,useId,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Input} from '@openai/apps-sdk-ui/components/Input';
import {createDraftStudyPlan,studyProgress,type DraftStudyInput,type DraftStudyPlan,type StudyPlan,type StudyState} from './learning-study-contract';
import {linkHost,type LearningItem} from './learning-contract';

const labels:Record<StudyState,string>={not_started:'Not started',in_progress:'In progress',completed:'Completed',unknown:'Not recorded'};
export function RecordedStudyPlans({plans,items}:{plans:StudyPlan[]|undefined;items:LearningItem[]}){
  if(plans===undefined)return <p className="learning-readonly" role="status">Study plans and progress aren't available from the connected library.</p>;
  if(!plans.length)return <p className="learning-readonly">No recorded study plans in this folder.</p>;
  const byId=new Map(items.map(item=>[item.id,item]));
  return <section className="learning-study-plans" aria-label="Recorded study plans">
    <h3>Study plans</h3>
    {plans.map(p=>{
      const progress=studyProgress(p.steps);
      return <article className="learning-study-plan" key={p.id}>
        <h4>{p.topic}</h4><p className="learning-study-outcome">{p.outcome}</p>
        <p className="learning-study-summary">{progress.total===0?'No steps recorded':progress.complete+' of '+progress.total+' steps recorded complete'+(progress.unknown?' · '+progress.unknown+' not recorded':'')}</p>
        {progress.percent!==null&&<progress aria-label="Recorded study progress" value={progress.complete} max={progress.total}/>}
        <ol className="learning-study-steps">{p.steps.map(s=><li key={s.id}>
          <strong>{s.title}</strong><span>{labels[s.state]}{s.estimatedMinutes===null?'':' · est. '+s.estimatedMinutes+' min'}</span>
          {!!s.resourceIds.length&&<ul className="learning-study-resources">{s.resourceIds.map(id=><li key={id}>{byId.get(id)?.title} · {linkHost(byId.get(id)?.url??'')}</li>)}</ul>}
        </li>)}</ol>
      </article>
    })}
    <p className="learning-readonly">Recorded progress · read-only</p>
  </section>
}

const blank=():DraftStudyInput=>({topic:'',outcome:'',minutes:'',resourceTitle:'',resourceUrl:''});
export function StudyDraft(){
  const id=useId();
  const [editing,setEditing]=useState(false),[input,setInput]=useState(blank),[plan,setPlan]=useState<DraftStudyPlan|null>(null);
  const [checked,setChecked]=useState<ReadonlyArray<string>>([]),[error,setError]=useState('');
  const reset=()=>{setEditing(false);setInput(blank());setPlan(null);setChecked([]);setError('')};
  useEffect(()=>{
    // This is user-entered scratch data, not application storage. Clear it
    // on host visibility loss; unmount/tab switch clears it with React state.
    const hidden=()=>{if(document.visibilityState!=='visible')reset()};
    document.addEventListener('visibilitychange',hidden);return()=>document.removeEventListener('visibilitychange',hidden);
  },[]);
  const field=(key:keyof DraftStudyInput,value:string)=>{setInput(v=>({...v,[key]:value}));setError('')};
  const submit=()=>{
    const proposal=createDraftStudyPlan(input);
    if(!proposal){setError('Enter a topic, outcome and 15–240 minutes. For a resource link, include its title and a plain HTTPS URL without query or fragment.');return}
    setPlan(proposal);setChecked([]);setEditing(false);setError('');
  };
  const completed=plan?plan.steps.filter(s=>checked.includes(s.id)).length:0;
  return <section className="learning-study-draft" aria-label="Unsaved study plan">
    <div className="learning-section-title"><h3>Study plan</h3>
      {(editing||plan)&&<Button type="button" variant="ghost" color="secondary" className="learning-add" onClick={reset}>Clear draft</Button>}
    </div>
    <p className="learning-readonly">Local unsaved draft · not connected or scheduled</p>
    {!editing&&!plan&&<Button type="button" variant="outline" color="secondary" className="learning-draft-button" onClick={()=>setEditing(true)}>Draft a study session</Button>}
    {editing&&<form aria-label="Draft study session" className="learning-form" noValidate onSubmit={e=>e.preventDefault()}>
      <label htmlFor={id+'topic'}>Topic</label><Input id={id+'topic'} size="2xl" value={input.topic} maxLength={120} autoComplete="off" onChange={e=>field('topic',e.target.value)}/>
      <label htmlFor={id+'outcome'}>What do you want to learn?</label><Input id={id+'outcome'} size="2xl" value={input.outcome} maxLength={240} autoComplete="off" onChange={e=>field('outcome',e.target.value)}/>
      <label htmlFor={id+'minutes'}>Available minutes (15–240)</label><Input id={id+'minutes'} size="2xl" inputMode="numeric" value={input.minutes} maxLength={3} autoComplete="off" onChange={e=>field('minutes',e.target.value)}/>
      <label htmlFor={id+'resource'}>Study material (optional title)</label><Input id={id+'resource'} size="2xl" value={input.resourceTitle} maxLength={120} autoComplete="off" onChange={e=>field('resourceTitle',e.target.value)}/>
      <label htmlFor={id+'url'}>Material link (optional, display only)</label><Input id={id+'url'} size="2xl" inputMode="url" type="url" maxLength={2048} value={input.resourceUrl} autoComplete="off" onChange={e=>field('resourceUrl',e.target.value)}/>
      {error&&<p role="alert" className="learning-error">{error}</p>}
      <div className="learning-form-actions"><Button type="button" variant="ghost" color="secondary" onClick={reset}>Cancel</Button>
      <Button type="button" variant="solid" color="primary" onClick={e=>{if(e.nativeEvent.isTrusted)submit()}}>Preview plan</Button></div>
    </form>}
    {plan&&!editing&&<article className="learning-study-plan">
      <h4>{plan.topic}</h4><p className="learning-study-outcome">{plan.outcome}</p>
      <p className="learning-study-summary">{plan.minutes} min estimated · {completed} of {plan.steps.length} draft steps checked</p>
      <progress aria-label="Local draft checklist" value={completed} max={plan.steps.length}/>
      {plan.resources.length>0&&<ul className="learning-study-resources">{plan.resources.map(r=><li key={r.title}>Your material: {r.title}{r.url?' · '+linkHost(r.url):''}</li>)}</ul>}
      <ol className="learning-study-steps">{plan.steps.map(s=><li className="learning-draft-step" key={s.id}>
        <label><input type="checkbox" checked={checked.includes(s.id)} onChange={e=>{if(e.nativeEvent.isTrusted){const next=e.target.checked;setChecked(v=>next?[...v.filter(id=>id!==s.id),s.id]:v.filter(id=>id!==s.id))}}}/>
        <span><strong>{s.title}</strong><span>Est. {s.estimatedMinutes} min</span></span></label>
      </li>)}</ol>
      <p className="learning-readonly">Your checklist is temporary, not verified course progress. No calendar, reminder, course or provider record is updated.</p>
    </article>}
  </section>
}
