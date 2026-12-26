import {useId, useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Check, ChevronDown, ChevronRight} from '@openai/apps-sdk-ui/components/Icon';
import type {Result} from './contracts';
import type {Goal, Milestone} from './goals-contract';
import './goals.css';

const fmt = new Intl.NumberFormat();
const ratio = (goal: Goal) => goal.total ? `${fmt.format(goal.done)}/${fmt.format(goal.total)}` : '—';
const progressLabel = (goal: Goal) => goal.total ? `${goal.done} of ${goal.total} milestones complete` : 'No milestones yet';
const percent = (goal: Goal) => goal.done === goal.total ? 100 : Math.min(99, Math.floor(100 * (goal.done / goal.total)));

function GoalProgress({goal}: {goal: Goal}) {
  if (!goal.total) return <p className="text-secondary text-sm">No milestones yet.</p>;
  const value = percent(goal);
  return <div className="waypoint-goal-track" role="progressbar" aria-label="Milestone progress"
    aria-valuemin={0} aria-valuemax={100} aria-valuenow={value} aria-valuetext={progressLabel(goal)}>
    <span style={{width: `${value}%`}}/>
  </div>;
}

function MilestoneDetails({milestone}: {milestone: Milestone}) {
  return <>
    <p className="text-secondary text-sm">{milestone.completionCriterion}</p>
    {milestone.dueDate && <p className="text-secondary text-sm">
      Due <time dateTime={milestone.dueDate}>{milestone.dueDate}</time>
    </p>}
  </>;
}

function Milestones({goal}: {goal: Goal}) {
  if (!goal.milestones) return <p className="text-secondary text-sm">Milestone details unavailable.</p>;
  if (!goal.milestones.length) return null;
  return <>
    <ul className="waypoint-milestones">
      {goal.milestones.map(milestone => <li key={milestone.id}>
        <span className="waypoint-milestone-mark" data-done={milestone.done} aria-hidden="true">
          {milestone.done && <Check width={12} height={12}/>}
        </span>
        <div className="waypoint-milestone-copy">
          <div className="waypoint-milestone-title">
            <strong>{milestone.title}</strong>
            {milestone.done && <span className="sr-only">Complete</span>}
            {!milestone.done && milestone.id===goal.next?.id && <span className="text-secondary text-xs">Next</span>}
          </div>
          <MilestoneDetails milestone={milestone}/>
        </div>
      </li>)}
    </ul>
    {goal.total > goal.milestones.length &&
      <p className="text-secondary text-sm">Showing {goal.milestones.length} of {goal.total} milestones.</p>}
  </>;
}

function GoalsOverview({items, truncated}: {items: Goal[]; truncated: boolean}) {
  const total = items.reduce((sum, goal) => sum + BigInt(goal.total), 0n);
  const done = items.reduce((sum, goal) => sum + BigInt(goal.done), 0n);
  return <div className="metric-strip waypoint-goal-metrics" aria-label="Goal overview">
    <div><strong>{items.length}</strong><span>{truncated ? 'Shown goals' : 'Active goals'}</span></div>
    <div><strong>{total === 0n ? '—' : `${fmt.format(done)} / ${fmt.format(total)}`}</strong>
      <span>{truncated ? 'Milestones · shown' : 'Milestones done'}</span></div>
  </div>;
}

function FocusGoal({goal}: {goal: Goal}) {
  const [expanded, setExpanded] = useState(false);
  const detailsId = useId();
  return <article className="waypoint-goal-focus">
    <div className="waypoint-goal-heading">
      <h2 className="section-title waypoint-goal-title">{goal.title}</h2>
      {goal.total > 0 && <Button type="button" className="waypoint-goal-toggle" variant="ghost" color="secondary" size="2xl"
        aria-label={expanded ? 'Hide milestones' : 'View milestones'} aria-description={progressLabel(goal)}
        aria-controls={detailsId} aria-expanded={expanded} onClick={() => setExpanded(open => !open)}>
        <span aria-hidden="true">{ratio(goal)}</span><ChevronDown className="waypoint-goal-chevron" width={16} height={16} aria-hidden="true"/>
      </Button>}
    </div>
    <GoalProgress goal={goal}/>
    {goal.next && !expanded && <div className="waypoint-goal-next">
      <span className="text-secondary text-xs">Next step</span>
      <strong>{goal.next.title}</strong>
      <MilestoneDetails milestone={goal.next}/>
    </div>}
    {goal.total > 0 && <div id={detailsId} hidden={!expanded}><Milestones goal={goal}/></div>}
  </article>;
}

export function Goals({result}: {result: Result}) {
  if (result.status !== 'ready' || !result.goals) return <p className="text-secondary text-sm" role="status">
    {result.status==='loading'?'Loading goals…':result.status==='disconnected'?'Waypoint goals aren’t connected.':result.message??'No verified goals loaded.'}
  </p>;
  const {items, truncated} = result.goals;
  const focusIndex = items.findIndex(goal => goal.next !== null);
  const activeIndex = focusIndex === -1 ? 0 : focusIndex;
  const focus = items[activeIndex];
  if (!focus) return <p className="text-secondary text-sm">No active goals.</p>;

  return <div className="waypoint-goals">
    <GoalsOverview items={items} truncated={truncated}/>
    <FocusGoal key={focus.id} goal={focus}/>
    {items.length > 1 && <section className="waypoint-goal-list" aria-label="Other goals">
      {items.map((goal, index) => index !== activeIndex && <details key={goal.id + ':' + index}>
        <summary>
          <strong>{goal.title}</strong>
          <span className="waypoint-goal-summary-progress">
            <span aria-hidden="true">{ratio(goal)}</span><span className="sr-only">{progressLabel(goal)}</span>
            <ChevronRight className="waypoint-goal-summary-chevron" width={18} height={18} aria-hidden="true"/>
          </span>
        </summary>
        <Milestones goal={goal}/>
      </details>)}
    </section>}
    {truncated && <p className="text-secondary text-xs">Showing up to 30 goals.</p>}
  </div>;
}
