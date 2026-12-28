import type {AccountCatalog,AccountCurrentList,AccountReminderNode,AccountRemindersAccess} from './reminders-account-contract';
import {useEffect,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {reminderGroups,type Result} from './contracts';
import {filterReminderNodes,type ReminderFilter,type ReminderList,type ReminderNode,type ReminderTree} from './reminders-tree';
import './reminders.css';
const reviewProviderUI=import.meta.env.WAYPOINT_OPTIONAL_UI!=='off';

const filters:ReadonlyArray<readonly [ReminderFilter,string]>=[['open','Open'],['today','Today'],['completed','Completed'],['all','All']];
const emptyMessage:Record<ReminderFilter,string>={open:'No open reminders returned.',today:'No open reminders due today in returned records.',completed:'No completed reminders returned.',all:'No reminders returned.'};

function CivilDate({value}:{value:string}){
  const d=new Date(value+'T12:00:00Z');
  return <time dateTime={value}>{new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',timeZone:'UTC'}).format(d)}</time>;
}
function Chevron({expanded}:{expanded:boolean}){
  return <svg className="reminders-chevron" aria-hidden="true" viewBox="0 0 20 20" data-open={expanded}><path d="m7.5 4.5 5.5 5.5-5.5 5.5" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8"/></svg>;
}
function ListIcon({all=false}:{all?:boolean}){
  return <svg className="reminders-list-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">
    {all?<><rect x="4" y="4" width="6" height="6" rx="1.5"/><rect x="14" y="4" width="6" height="6" rx="1.5"/><rect x="4" y="14" width="6" height="6" rx="1.5"/><rect x="14" y="14" width="6" height="6" rx="1.5"/></>:<><circle cx="6" cy="6" r="1"/><circle cx="6" cy="12" r="1"/><circle cx="6" cy="18" r="1"/><path d="M11 6h8M11 12h8M11 18h8"/></>}
  </svg>;
}
function Mark({done}:{done:boolean}){
  return <span className="reminders-state" data-done={done} role="img" aria-label={done?'Completed':'Incomplete'}>
    {done&&<svg aria-hidden="true" viewBox="0 0 18 18"><path d="m4 9 3.3 3.3L14 5.8" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>}
  </span>;
}
function TaskNode({node,childrenOf,matched}:{node:ReminderNode;childrenOf:Map<string|null,ReminderNode[]>;matched:Set<string>}){
  const children=childrenOf.get(node.key)??[];
  const [expanded,setExpanded]=useState(true);
  return <li className="reminders-node">
    <div className="reminders-task-row" data-done={node.done} data-context={!matched.has(node.key)}>
      <Mark done={node.done}/>
      <div className="reminders-task-label">
        <span className="reminders-task-title">{node.title}</span>
        {reviewProviderUI&&(node as AccountReminderNode).repeatLabel&&<span className="reminders-task-date reminders-rule">{(node as AccountReminderNode).repeatLabel}</span>}
        {node.dueDate&&<span className="reminders-task-date" data-overdue={!node.done&&node.group==='overdue'}>{node.group==='today'?'Today':<CivilDate value={node.dueDate}/>}</span>}
      </div>
      {children.length>0&&<Button className="reminders-child-toggle" variant="ghost" color="secondary"
        aria-label={(expanded?'Collapse ':'Expand ')+node.title} aria-expanded={expanded}
        onClick={()=>setExpanded(v=>!v)}><Chevron expanded={expanded}/></Button>}
    </div>
    {children.length>0&&expanded&&<ul className="reminders-children" aria-label={'Subtasks of '+node.title}>{children.map(child=><TaskNode key={child.key} node={child} childrenOf={childrenOf} matched={matched}/>)}</ul>}
  </li>;
}
function FilterRow({filter,setFilter,flat=false}:{filter:ReminderFilter;setFilter:(f:ReminderFilter)=>void;flat?:boolean}){
  return <div className="reminders-filters" role="group" aria-label="Filter reminders">
    {filters.filter(([key])=>!flat||key==='open'||key==='today').map(([key,label])=><Button key={key} variant="ghost" color="secondary"
      className="reminders-filter" aria-pressed={filter===key} onClick={()=>setFilter(key)}>{label}</Button>)}
  </div>;
}
function ListPicker({lists,selected,onSelect}:{lists:ReminderList[];selected:string|null;onSelect:(key:string|null)=>void}){
  const open=(list:ReminderList)=>list.nodes.filter(n=>!n.done).length;
  const entries=[{key:null,title:'All lists',count:lists.reduce((sum,list)=>sum+open(list),0)},...lists.map(l=>({key:l.key,title:l.title,count:open(l)}))];
  return <aside className="reminders-sidebar" aria-label="Selected reminders lists">
    <h3>Lists</h3>
    <div className="reminders-picker" role="group" aria-label="Choose list">
      {entries.map(({key,title,count})=><Button key={key??'all-lists'} variant="ghost" color="secondary" className="reminders-picker-item"
         aria-pressed={selected===key} onClick={()=>onSelect(key)}><span className="reminders-list-symbol"><ListIcon all={key===null}/></span><span className="reminders-list-name">{title}</span><span className="reminders-list-count" aria-label={count+' open returned reminders'}>{count}</span></Button>)}
    </div>
  </aside>;
}
function ListTasks({title,showHeading,visible,matched}:{title:string;showHeading:boolean;visible:ReminderNode[];matched:Set<string>}){
  const childrenOf=new Map<string|null,ReminderNode[]>();
  for(const node of visible){const rows=childrenOf.get(node.parentKey)??[];rows.push(node);childrenOf.set(node.parentKey,rows);}
  return <section className="reminders-list-section" aria-label={title}>
    {showHeading&&<h3>{title}</h3>}
    <ul className="reminders-roots">{(childrenOf.get(null)??[]).map(n=><TaskNode key={n.key} node={n} childrenOf={childrenOf} matched={matched}/>)}</ul>
  </section>;
}
function GraphDetail({tree}:{tree:ReminderTree}){
  const [selection,setSelection]=useState<string|null>(null);
  const [filter,setFilter]=useState<ReminderFilter>('open');
  const list=tree.lists.find(l=>l.key===selection);
  const selected=list?.key??null;
  // Never carry a title-based selection forward to another returned list.
  useEffect(()=>{if(selection!==null&&!list)setSelection(null)},[selection,list]);
  const sections=(list?[list]:tree.lists).map(l=>({list:l,...filterReminderNodes(l.nodes,filter)})).filter(s=>s.matched.size>0);
  return <div className="reminders-detail">
    <ListPicker lists={tree.lists} selected={selected} onSelect={setSelection}/>
    <div className="reminders-list-content">
      <header className="reminders-title-line"><h2>{list?.title??'Reminders'}</h2></header>
      <FilterRow filter={filter} setFilter={setFilter}/>
      {sections.length===0?<p className="reminders-state-message" role="status">{emptyMessage[filter]}</p>:<div className="reminders-list-sections">
        {sections.map(s=><ListTasks key={s.list.key+'-'+filter} title={s.list.title} showHeading={!list} visible={s.visible} matched={s.matched}/>)}
      </div>}
      <p className="reminders-scope-note">Read-only · Selected lists · Coverage unverified</p>
    </div>
  </div>;
}
function FlatDetail({items}:{items:NonNullable<NonNullable<Result['reminders']>['items']>&{status:'ready'}}){
  const [filter,setFilter]=useState<ReminderFilter>('open');
  const rows=items.rows.filter(row=>filter!=='today'||row.group==='today');
  return <div className="reminders-flat">
    <header className="reminders-title-line"><h2>Reminders</h2></header>
    <FilterRow filter={filter} setFilter={setFilter} flat/>
    {rows.length===0&&<p className="reminders-state-message" role="status">{emptyMessage[filter]}</p>}
    {reminderGroups.map(([group,label])=>{
      const matches=rows.filter(row=>row.group===group);
      if(!matches.length)return null;
      return <section key={group} className="reminders-flat-group" aria-label={label}><h3>{label}</h3>
        <ul>{matches.map((r,i)=><li key={i} className="reminders-task-row"><Mark done={false}/><div className="reminders-task-label">
          <span className="reminders-task-title">{r.title}</span><span className="reminders-task-date">{r.listTitle}{r.dueDate&&<> · <CivilDate value={r.dueDate}/></>}</span></div></li>)}</ul>
      </section>;
    })}
    <p className="reminders-scope-note">Read-only · {items.truncated?'First 30 open reminders · ':''}Selected lists · Structure and coverage unverified</p>
  </div>;
}
function AccountDetail({catalog,readList}:{catalog:AccountCatalog;readList?:(key:string)=>Promise<AccountCurrentList|null>}){
  const [selected,setSelected]=useState<string|null>(null),[filter,setFilter]=useState<ReminderFilter>('open');
  const [detail,setDetail]=useState<AccountCurrentList|null>(null),[busy,setBusy]=useState(false),[failed,setFailed]=useState(false);
  const seq=useRef(0);const [,redraw]=useState(0);
  const nextExpiry=Math.min(catalog.expiresAt,detail?.expiresAt??Infinity);
  useEffect(()=>()=>{seq.current++},[]);
  useEffect(()=>{seq.current++;setSelected(null);setDetail(null);setBusy(false);setFailed(false)},[catalog]);
  useEffect(()=>{const t=window.setTimeout(()=>redraw(x=>x+1),Math.max(0,Math.ceil(nextExpiry-performance.now())));return()=>clearTimeout(t)},[nextExpiry]);
  const expired=catalog.expiresAt<=performance.now(),current=detail&&detail.expiresAt>performance.now()&&!expired?detail:null;
  const title=selected===null?'Reminders':current?.title??catalog.lists.find(l=>l.key===selected)?.title??'Reminders';
  const rows=current?filterReminderNodes(current.nodes,filter):null;
  function select(key:string){if(expired||!readList||!catalog.lists.some(l=>l.key===key))return;const n=++seq.current;setSelected(key);setDetail(null);setFailed(false);setBusy(true);readList(key).then(result=>{if(n!==seq.current)return;setBusy(false);if(result&&result.key===key&&result.expiresAt>performance.now()&&catalog.expiresAt>performance.now())setDetail(result);else setFailed(true)},()=>{if(n===seq.current){setBusy(false);setFailed(true)}})}
  if(expired)return <><header className="reminders-title-line"><h2>Reminders</h2></header><p role="status" className="reminders-state-message">Lists expired. Reopen Reminders to load them.</p></>;
  return <div className="reminders-detail">
    <aside className="reminders-sidebar" aria-label="Your private Reminders lists"><h3>Lists</h3><div className="reminders-picker" role="group" aria-label="Choose list">
      {catalog.lists.map(l=><Button key={l.key} variant="ghost" color="secondary" className="reminders-picker-item" aria-pressed={selected===l.key} disabled={!readList} onClick={e=>{if(e.nativeEvent.isTrusted)select(l.key)}}><span className="reminders-list-symbol"><ListIcon/></span><span className="reminders-list-name">{l.title}</span></Button>)}
    </div></aside>
    <div className="reminders-list-content">
      <header className="reminders-title-line"><h2>{title}</h2></header>
      {!catalog.lists.length?<p role="status" className="reminders-state-message">No private lists returned.</p>:selected===null?<p className="reminders-state-message">Choose a list.</p>:busy?<p role="status" className="reminders-state-message">Loading list…</p>:current&&rows?<>
        <FilterRow filter={filter} setFilter={setFilter}/>
        {rows.matched.size?<ListTasks key={current.key+'-'+filter} title={current.title} showHeading={false} visible={rows.visible} matched={rows.matched}/>:<p role="status" className="reminders-state-message">{emptyMessage[filter]}</p>}
        <p className="reminders-scope-note">Read-only · Current records · Coverage unverified</p>
      </>:<p role="status" className="reminders-state-message">{failed?'List unavailable. Select it to try again.':'Snapshot expired. Select the list to load it.'}</p>}
    </div>
  </div>;
}
export function Reminders({result,accountAccess='off',readAccountList}:{result:Result;accountAccess?:AccountRemindersAccess;readAccountList?:(key:string)=>Promise<AccountCurrentList|null>}){
  if(reviewProviderUI&&accountAccess==='read')return <div className="reminders-view">{result.status==='ready'&&result.accountReminders?<AccountDetail catalog={result.accountReminders} readList={readAccountList}/>:<><header className="reminders-title-line"><h2>Reminders</h2></header><p role="status" className="reminders-state-message">{result.status==='loading'?'Loading lists…':result.status==='disconnected'||result.status==='idle'?'Reminders aren’t connected.':'Account Reminders unavailable.'}</p></>}</div>;
  return <SelectedReminders result={result}/>;
}
function SelectedReminders({result}:{result:Result}){
  const [,redraw]=useState(0);
  const items=result.reminders?.items,aggregate=result.reminders?.aggregate;
  const now=performance.now();
  const freshItems=items?.status==='ready'&&items.expiresAt>now?items:undefined;
  const freshAggregate=aggregate?.status==='ready'&&aggregate.expiresAt>now?aggregate:undefined;
  const nextExpiry=Math.min(freshItems?.expiresAt??Infinity,freshAggregate?.expiresAt??Infinity);
  useEffect(()=>{
    if(!Number.isFinite(nextExpiry))return;
    const timer=window.setTimeout(()=>redraw(c=>c+1),Math.max(0,Math.ceil(nextExpiry-performance.now())));
    return()=>window.clearTimeout(timer);
  },[nextExpiry]);
  const stale=items?.status==='stale'||items?.status==='ready'&&!freshItems;
  return <div className="reminders-view">
    {freshItems?.tree?<GraphDetail tree={freshItems.tree}/>:freshItems?<FlatDetail items={freshItems}/>:
      <>
        <header className="reminders-title-line"><h2>Reminders</h2></header>
        <p role="status" className="reminders-state-message">{result.status==='loading'?'Loading reminders…':stale?'Reminders snapshot expired.':result.status==='disconnected'?'Reminders aren’t connected.':'Reminders unavailable.'}</p>
        {freshAggregate&&<div className="reminders-aggregate"><span>Today</span><strong>{freshAggregate.done} / {freshAggregate.total} completed</strong></div>}
      </>}
  </div>;
}
