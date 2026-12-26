import {useEffect,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {reminderGroups,type Result} from './contracts';
import type {ReminderList,ReminderNode} from './reminders-tree';
import {presentReminders} from './reminders-presentation';
import './reminders.css';

function CivilDate({value}:{value:string}){
  const d=new Date(value+'T12:00:00Z');
  return <time dateTime={value}>{new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',timeZone:'UTC'}).format(d)}</time>;
}
function Chevron({expanded}:{expanded:boolean}){
  return <svg className="reminders-chevron" aria-hidden="true" viewBox="0 0 20 20" data-open={expanded}><path d="m7.5 4.5 5.5 5.5-5.5 5.5" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8"/></svg>;
}
function ListIcon(){
  return <svg className="reminders-list-icon" aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
    <circle cx="4" cy="5" r="1"/><circle cx="4" cy="10" r="1"/><circle cx="4" cy="15" r="1"/>
    <path d="M8 5h8M8 10h8M8 15h8"/>
  </svg>;
}
function Mark({done}:{done:boolean}){
  return <span className="reminders-state" data-done={done} role="img" aria-label={done?'Completed':'Incomplete'}>
    {done&&<svg aria-hidden="true" viewBox="0 0 18 18"><path d="m4 9 3.3 3.3L14 5.8" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>}
  </span>;
}
function TaskNode({node,childrenOf}:{node:ReminderNode;childrenOf:Map<string|null,ReminderNode[]>}){
  const children=childrenOf.get(node.key)??[];
  const [expanded,setExpanded]=useState(true);
  return <li className="reminders-node">
    <div className="reminders-task-row" data-done={node.done}>
      <Mark done={node.done}/>
      <div className="reminders-task-label">
        <span className="reminders-task-title">{node.title}</span>
        {node.dueDate&&<span className="reminders-task-date" data-overdue={!node.done&&node.group==='overdue'}>{<CivilDate value={node.dueDate}/>}</span>}
      </div>
      {children.length>0&&<Button className="reminders-child-toggle" variant="ghost" color="secondary"
        aria-label={(expanded?'Collapse ':'Expand ')+node.title} aria-expanded={expanded}
        onClick={()=>setExpanded(v=>!v)}><Chevron expanded={expanded}/></Button>}
    </div>
    {children.length>0&&expanded&&<ul className="reminders-children" aria-label={'Subtasks of '+node.title}>{children.map(child=><TaskNode key={child.key} node={child} childrenOf={childrenOf}/>)}</ul>}
  </li>;
}
function SelectedList({list}:{list:ReminderList}){
  const [expanded,setExpanded]=useState(true);
  const childrenOf=new Map<string|null,ReminderNode[]>();
  for(const node of list.nodes){const rows=childrenOf.get(node.parentKey)??[];rows.push(node);childrenOf.set(node.parentKey,rows);}
  const open=list.nodes.filter(n=>!n.done).length;
  return <section className="reminders-list-section" aria-label={list.title}>
    <Button variant="ghost" color="secondary" className="reminders-list-heading" aria-expanded={expanded}
      onClick={()=>setExpanded(v=>!v)}><span className="reminders-list-symbol"><ListIcon/></span><span className="reminders-list-name">{list.title}</span><span className="reminders-list-count" aria-label={open+' open returned items'}>{open}</span><Chevron expanded={expanded}/></Button>
    {expanded&&<>
      {list.nodes.length===0?<div className="reminders-empty-list">No items returned</div>:<ul className="reminders-roots">{(childrenOf.get(null)??[]).map(n=><TaskNode key={n.key} node={n} childrenOf={childrenOf}/>)}</ul>}
    </>}
  </section>;
}
export function Reminders({result}:{result:Result}){
  const [,redraw]=useState(0);
  const presentation=presentReminders(result,performance.now());
  const {items:freshItems,aggregate:freshAggregate,nextExpiry}=presentation;
  useEffect(()=>{
    if(!Number.isFinite(nextExpiry))return;
    const timer=window.setTimeout(()=>redraw(c=>c+1),Math.max(0,Math.ceil(nextExpiry-performance.now())));
    return()=>window.clearTimeout(timer);
  },[nextExpiry]);
  return <div className="reminders-view">
    <header className="reminders-title-line"><h2>Reminders</h2>{presentation.readOnly&&<span>Read-only</span>}</header>
    {freshItems?.tree?<div className="reminders-selected-lists">{freshItems.tree.lists.map(list=><SelectedList key={list.key} list={list}/>)}</div>
      :freshItems?<div className="reminders-flat">
        {freshItems.rows.length===0&&<p className="reminders-state-message">No open reminders returned.</p>}
        {reminderGroups.map(([group,label])=>{
          const rows=freshItems.rows.filter(row=>row.group===group);
          if(!rows.length)return null;
          const snapshotLabel=group==='today'?'Due on '+freshItems.observedDay:label;
          return <section key={group} className="reminders-flat-group" aria-label={snapshotLabel}><h3>{snapshotLabel}</h3>
            <ul>{rows.map((r,i)=><li key={i} className="reminders-task-row"><Mark done={false}/><div className="reminders-task-label">
              <span className="reminders-task-title">{r.title}</span><span className="reminders-task-date">{r.listTitle}{r.dueDate&&<> · <CivilDate value={r.dueDate}/></>}</span></div></li>)}</ul>
          </section>;
        })}
        {freshItems.truncated&&<p className="reminders-scope-note">First 30 open reminders</p>}
      </div>
      :<p role="status" className="reminders-state-message">{presentation.message}</p>}
    {!freshItems&&freshAggregate&&<div className="reminders-aggregate"><span>Snapshot day · Selected lists</span><strong>{freshAggregate.done} / {freshAggregate.total} completed</strong></div>}
    {presentation.scopeNote&&<p className="reminders-scope-note">{presentation.scopeNote}
      {presentation.observedDay&&presentation.observedTimeZone&&<>
        <br/>As of <time dateTime={presentation.observedDay}>{presentation.observedDay}</time> · {presentation.observedTimeZone}
      </>}
    </p>}
  </div>;
}
