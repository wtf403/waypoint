import {useId, useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Check, ChevronDown} from '@openai/apps-sdk-ui/components/Icon';
import type {Result} from './contracts';
import type {Goal, Milestone} from './goals-contract';
import {reviewMonths, selectReviewMonth, monthLabel, dayLabel} from './goals-review';
import {GoalLifeWheel} from './GoalLifeWheel';
import {areaLabel,horizonLabel,type GoalPlan,type LifeProjection,type Horizon} from './goals-life';
import './goals.css';

const fmt = new Intl.NumberFormat();
const ratio = (goal: Goal) => goal.total ? `${fmt.format(goal.done)}/${fmt.format(goal.total)}` : '—';
const progressLabel = (goal: Goal) => goal.total ? `${goal.done} of ${goal.total} milestones complete` : 'No milestones yet';
const percent = (goal: Goal) => goal.done === goal.total ? 100 : Math.min(99, Math.floor(100 * (goal.done / goal.total)));

function GoalProgress({goal}: {goal: Goal}) {
  if (!goal.total) return null;
  const value = percent(goal);
  return <div className="waypoint-goal-track" role="progressbar" aria-label={goal.title+' milestone progress'}
    aria-valuemin={0} aria-valuemax={100} aria-valuenow={value} aria-valuetext={progressLabel(goal)}>
    <span style={{width: `${value}%`}}/>
  </div>;
}

function MilestoneRow({milestone}: {milestone: Milestone}) {
  return <li>
    <span className="waypoint-milestone-mark" data-done={milestone.done} aria-hidden="true">
      {milestone.done && <Check width={11} height={11}/>}
    </span>
    <div className="waypoint-milestone-copy">
      <strong>{milestone.title}<span className="sr-only"> · {milestone.done?'Complete':'Pending'}</span></strong>
      <p className="text-secondary text-sm">{milestone.completionCriterion}</p>
    </div>
    {milestone.dueDate && <time className="waypoint-milestone-date text-secondary text-xs"
      dateTime={milestone.dueDate} aria-label={'Due '+dayLabel(milestone.dueDate)}>{dayLabel(milestone.dueDate)}</time>}
  </li>;
}

function Milestones({goal}: {goal: Goal}) {
  if (!goal.milestones) return <p className="text-secondary text-sm">Milestone details unavailable.</p>;
  if (!goal.milestones.length) return <p className="text-secondary text-sm">No milestones yet.</p>;
  return <>
    <ul className="waypoint-milestones" aria-label={goal.title+' milestones'}>
      {goal.milestones.map(milestone => <MilestoneRow key={milestone.id} milestone={milestone}/>)}
    </ul>
    {goal.total > goal.milestones.length &&
      <p className="text-secondary text-sm">Showing {goal.milestones.length} of {goal.total} milestones.</p>}
  </>;
}

function GoalOverview({items, truncated, filtered}: {items: Goal[]; truncated: boolean; filtered: boolean}) {
  const total = items.reduce((sum, goal) => sum + BigInt(goal.total), 0n);
  const done = items.reduce((sum, goal) => sum + BigInt(goal.done), 0n);
  return <div className="waypoint-goal-overview" aria-label="Goal overview">
    <span><strong>{fmt.format(items.length)}</strong> {filtered?'matching':truncated?'shown':'active'} {items.length===1?'goal':'goals'}</span>
    {total > 0n && <span><strong>{fmt.format(done)}/{fmt.format(total)}</strong> milestones</span>}
  </div>;
}

function GoalRow({goal, initiallyExpanded,plan}: {goal: Goal; initiallyExpanded:boolean;plan?:GoalPlan}) {
  const [expanded, setExpanded] = useState(initiallyExpanded);
  const detailsId = useId();
  const titleId = useId();
  const hasDetails=goal.total>0||goal.milestones===null;
  return <article className="waypoint-goal-row" aria-labelledby={titleId}>
    <div className="waypoint-goal-heading">
      <div className="waypoint-goal-copy">
        <h2 id={titleId} className="section-title waypoint-goal-title">{goal.title}</h2>
        <div className="goal-planning-meta text-secondary text-xs">
          {plan?.areaId&&<span>{areaLabel(plan.areaId)}</span>}
          {plan?.horizon&&<span>{horizonLabel(plan.horizon)}</span>}
          {goal.targetDate&&<time className="waypoint-goal-deadline" dateTime={goal.targetDate} aria-label={'Target '+dayLabel(goal.targetDate)}>{dayLabel(goal.targetDate)}</time>}
        </div>
      </div>
      {hasDetails ? <Button type="button" className="waypoint-goal-toggle" variant="ghost" color="secondary" size="2xl"
        aria-label={expanded ? 'Hide milestones' : 'View milestones'} aria-description={goal.title+'. '+progressLabel(goal)}
        aria-controls={detailsId} aria-expanded={expanded} onClick={() => setExpanded(open => !open)}>
        <span aria-hidden="true">{ratio(goal)}</span><ChevronDown className="waypoint-goal-chevron" width={16} height={16} aria-hidden="true"/>
      </Button> : <span className="waypoint-goal-no-milestones text-secondary text-xs">No milestones</span>}
    </div>
    <GoalProgress goal={goal}/>
    {hasDetails && <div id={detailsId} hidden={!expanded}><Milestones goal={goal}/></div>}
  </article>;
}

export function Goals({result,life}: {result: Result;life?:LifeProjection}) {
  return <div className="goal-life-dashboard"><GoalLifeWheel review={life?.review??null}/>
    <section className="goal-life-plans" aria-label="Goals and milestones">
      <h2>Goals</h2>
      {result.status==='ready'&&result.goals?<GoalReview goals={result.goals.items} truncated={result.goals.truncated} plans={life?.plans??[]}/>:<p className="text-secondary text-sm">
        {result.status==='loading'?'Loading goals…':'No verified goals loaded.'}</p>}
    </section>
  </div>;
}

function GoalReview({goals, truncated, plans}: {goals: Goal[]; truncated: boolean;plans:readonly GoalPlan[]}) {
  const [selected, setSelected] = useState('');
  const [horizon,setHorizon]=useState<Horizon|''>('');
  const planOf=new Map(plans.map(p=>[p.goalId,p]));
  const horizons=(['multi-year','year','near'] as const).filter(h=>goals.some(g=>planOf.get(g.id)?.horizon===h));
  const chosen=horizons.includes(horizon as Horizon)?horizon:'';
  const groups = reviewMonths(goals);
  const value = groups.includes(selected) ? selected : '';
  const items = selectReviewMonth(goals,value).filter(g=>!chosen||planOf.get(g.id)?.horizon===chosen);
  const focusIndex = items.findIndex(goal => goal.next !== null);
  const activeIndex = focusIndex === -1 ? 0 : focusIndex;
  if (!goals.length) return <p className="text-secondary text-sm">No active goals.</p>;
  return <div className="waypoint-goals">
    <div className="waypoint-goal-toolbar">
      <GoalOverview items={items} truncated={truncated} filtered={Boolean(value||chosen)}/>
      {horizons.length>0&&<label className="waypoint-goal-period"><select aria-label="Planning horizon" value={chosen} onChange={e=>setHorizon(e.target.value as Horizon|'')}><option value="">All horizons</option>{horizons.map(h=><option key={h} value={h}>{horizonLabel(h)}</option>)}</select><ChevronDown width={16} height={16} aria-hidden="true"/></label>}
      {groups.length > 1 && <label className="waypoint-goal-period">
        <select aria-label="Target month" value={value} onChange={event => setSelected(event.target.value)}>
          <option value="">All goals</option>
          {groups.map(key => <option key={key} value={key}>{monthLabel(key)}</option>)}
        </select>
        <ChevronDown width={16} height={16} aria-hidden="true"/>
      </label>}
    </div>
    <div className="waypoint-goal-list" aria-label="Active goals">
      {!items.length?<p className="text-secondary text-sm">No goals in this view.</p>:items.map((goal,index) => <GoalRow key={value+':'+chosen+':'+goal.id+':'+index} goal={goal} plan={planOf.get(goal.id)} initiallyExpanded={index===activeIndex}/>)}
    </div>
  </div>;
}
