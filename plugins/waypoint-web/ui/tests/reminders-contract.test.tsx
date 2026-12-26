// Fictional data only. Exercise the actual native SDK-backed component and
// its decoder/presentation adapter; no provider, browser sign-in or network.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {renderToStaticMarkup} from 'react-dom/server';
import {decode,disconnected,type Result} from '../src/contracts';
import {Reminders} from '../src/Reminders';
import {presentReminders} from '../src/reminders-presentation';

const started=100;
const observedAt='2027-03-09T03:00:00Z'; // still Mar 8 in New York
const common={status:'ready',observedAt,timeZone:'America/New_York',expiresInMs:1000};
const sample=[
  {title:'Fictional previous',listTitle:'Fixture list',dueDate:'2027-03-07',group:'overdue'},
  {title:'Fictional current',listTitle:'Fixture list',dueDate:'2027-03-08',group:'today'},
  {title:'Fictional next',listTitle:'Fixture list',dueDate:'2027-03-09',group:'upcoming'},
  {title:'Fictional undated',listTitle:'Fixture list',dueDate:null,group:'undated'},
];
const items={...common,coverage:'unknown',rows:sample,truncated:false};
const aggregate={...common,done:1,total:4,streakDays:null};
const unavailable={status:'unavailable'};
const stale={status:'stale'};
const wire=(i:unknown=items,a:unknown=aggregate)=>({schemaVersion:1,view:'tasks',items:i,aggregate:a});
const view=(i:unknown=items,a:unknown=aggregate,at=started)=>decode('tasks',wire(i,a),at);
const listKey='list-'+'a'.repeat(64),task=(i:number)=>'task-'+i.toString(16).padStart(64,'0');
const tree={schemaVersion:1,kind:'verified-selected-list-graph',lists:[{
  key:listKey,title:'Fixture list',
  nodes:[...sample.map((x,i)=>({key:task(i+1),parentKey:i===1?task(1):null,
    title:x.title,dueDate:x.dueDate,group:x.group,done:false})),
    {key:task(5),parentKey:task(1),title:'Fictional completed',dueDate:'2027-03-08',group:'today',done:true}],
}]};

test('no provider enrollment means disconnected, not an empty list',()=>{
  const r=decode('tasks',{status:'disconnected',view:'tasks'},started);
  assert.equal(r.status,'disconnected');
  assert.equal(r.message,'Reminders source isn’t connected.');
  const p=presentReminders(r,started);
  assert.equal(p.readOnly,false);
  assert.equal(p.items,undefined);
  const html=renderToStaticMarkup(<Reminders result={r}/>);
  assert.match(html,/Reminders source isn’t connected/);
  assert.doesNotMatch(html,/No open reminders returned|completed|Read-only|Fictional/);
});
test('connection and teardown transitions suppress embedded previous snapshots',()=>{
  const r=view();
  for(const status of ['disconnected','loading','closed','idle','unavailable'] as const){
    const staleResult:Result={...r,status};
    const p=presentReminders(staleResult,started);
    assert.equal(p.items,undefined);
    assert.equal(p.aggregate,undefined);
    assert.equal(p.readOnly,false);
    assert.doesNotMatch(renderToStaticMarkup(<Reminders result={staleResult}/>),/Fictional|1 \/ 4 completed/);
  }
});
test('exact flat snapshot validates each due-date group in provider timezone',()=>{
  const r=view();
  const p=presentReminders(r,started);
  assert.equal(r.status,'ready');
  assert.equal(p.readOnly,true);
  assert.deepEqual(p.items?.rows,sample);
  assert.equal(p.items?.expiresAt,started+1000);
  assert.equal(p.scopeNote,'Selected lists · Structure and coverage unverified');
  // Provider observation remains Mar 8, despite UTC already being March 9.
  // Explicit UTC timezone would make these provider-supplied groups invalid.
  const wrong=view({...items,timeZone:'UTC'},unavailable);
  assert.equal(wrong.status,'unavailable');
});
test('a malformed group, date or label clears items without erasing valid independent aggregate',()=>{
  for(const row of [
    {...sample[1],group:'upcoming'},
    {...sample[1],dueDate:'2027-02-31'},
    {...sample[1],title:'   '},
    {...sample[1],title:'Fictional\u0000control'},
    {...sample[1],providerId:'fictional-private-id'},
    {...sample[1],done:false},
  ]){
    const r=view({...items,rows:[row]});
    const p=presentReminders(r,started);
    assert.equal(p.items,undefined);
    assert.equal(p.aggregate?.done,1);
    assert.equal(p.readOnly,true);
    assert.match(p.scopeNote??'',/aggregate only/);
    assert.equal(p.message,'Reminder list unavailable.');
  }
});
test('bad time, insufficient freshness and invalid observation fail closed',()=>{
  for(const candidate of [
    {...items,observedAt:'2027-02-31T03:00:00Z'},
    {...items,observedAt:'2027-03-08T24:00:00Z'},
    {...items,observedAt:'2027-03-09T03:00:00+01:00'},
    {...items,timeZone:'Not/AZone'},
    {...items,expiresInMs:0},
    {...items,expiresInMs:900001},
    {...items,expiresInMs:1.5},
    {...items,coverage:'complete'},
  ]) assert.equal(view(candidate,unavailable).status,'unavailable');
  for(const at of [NaN,Infinity,-1])assert.equal(view(items,unavailable,at).status,'unavailable');
});
test('freshness deducts the complete request duration; expiration removes all content',()=>{
  const r=view();
  assert.ok(presentReminders(r,started+999).items);
  const p=presentReminders(r,started+1000);
  assert.equal(p.items,undefined);
  assert.equal(p.aggregate,undefined);
  assert.equal(p.message,'Reminders snapshot expired.');
  assert.equal(p.readOnly,false);
  assert.equal(presentReminders(view(stale,stale),started).message,'Reminders snapshot expired.');
});
test('selected-list graph preserves hierarchy and read-only state with valid bounded aliases',()=>{
  const r=view({...items,tree});
  const model=presentReminders(r,started);
  assert.deepEqual(model.items?.tree,tree);
  assert.match(model.scopeNote??'',/Coverage unverified/);
  // For SSR use an actual current monotonic deadline.
  const html=renderToStaticMarkup(<Reminders result={view({...items,tree},aggregate,performance.now())}/>);
  assert.match(html,/Read-only/);
  assert.match(html,/Fixture list/);
  assert.match(html,/Subtasks of Fictional previous/);
  assert.match(html,/Fictional completed/);
  assert.match(html,/aria-label="Completed"/);
  assert.doesNotMatch(html,/Add reminder|Complete reminder|Delete reminder|Reschedule reminder/);
});
test('malformed optional tree safely falls back to independently validated flat rows',()=>{
  const malformed=[
    {...tree,lists:[{...tree.lists[0],nodes:tree.lists[0].nodes.map(n=>n.key===task(2)?{...n,parentKey:task(2)}:n)}]},
    {...tree,lists:[{...tree.lists[0],nodes:tree.lists[0].nodes.map(n=>n.key===task(5)?{...n,group:'upcoming'}:n)}]},
    {...tree,lists:[{...tree.lists[0],nodes:tree.lists[0].nodes.map(n=>n.key===task(5)?{...n,providerId:'fixture-secret'}:n)}]},
    {...tree,lists:[{...tree.lists[0],key:'raw-provider-list-id'}]},
  ];
  for(const bad of malformed){
    const p=presentReminders(view({...items,tree:bad}),started);
    assert.deepEqual(p.items?.rows,sample);
    assert.equal(p.items?.tree,undefined);
    assert.ok(p.aggregate===undefined); // valid list takes precedence
  }
});
test('truncation is truthful: a capped 30-row slice or an untruncated returned list only',()=>{
  assert.equal(view({...items,truncated:true,rows:sample},unavailable).status,'unavailable');
  const rows=Array.from({length:30},(_,i)=>({...sample[3],title:'Fictional task '+i}));
  const valid=view({...items,truncated:true,rows},unavailable);
  assert.equal(presentReminders(valid,started).items?.truncated,true);
  assert.equal(view({...items,rows:[...rows,sample[0]]},unavailable).status,'unavailable');
  const empty=renderToStaticMarkup(<Reminders result={view({...items,rows:[]},unavailable,performance.now())}/>);
  assert.match(empty,/No open reminders returned/);
  assert.match(empty,/Coverage unverified|coverage unverified/);
});
test('aggregate-only fresh state is explicitly limited, not fabricated list coverage',()=>{
  const r=view(stale,{...aggregate,done:0,total:0},performance.now());
  const p=presentReminders(r,performance.now());
  assert.equal(p.items,undefined);
  assert.equal(p.aggregate?.total,0);
  assert.equal(p.message,'Reminder list snapshot expired.');
  assert.match(p.scopeNote??'',/aggregate only.*Coverage unverified/);
  const html=renderToStaticMarkup(<Reminders result={r}/>);
  assert.match(html,/Snapshot day · Selected lists/);
  assert.match(html,/As of <time dateTime="2027-03-08">2027-03-08<\/time>/);
  assert.doesNotMatch(html,/Today · Selected lists/);
  assert.match(html,/0 \/ 0 completed/);
  assert.doesNotMatch(html,/No open reminders returned/);
});
test('invalid aggregate does not erase valid list and stale parts never retain rows',()=>{
  const p=presentReminders(view(items,{...aggregate,done:9,total:1}),started);
  assert.equal(p.items?.rows.length,4);
  assert.equal(p.aggregate,undefined);
  const malformedStale={status:'stale',rows:sample};
  const q=presentReminders(view(malformedStale,unavailable),started);
  assert.equal(q.items,undefined);
  assert.equal(q.message,'Reminders unavailable.');
  assert.equal(presentReminders(disconnected('tasks'),NaN).readOnly,false);
});

test('a fresh snapshot crossing provider midnight stays explicitly dated, not relabelled today',()=>{
  // 23:59 March 8 in the provider zone. Two minutes of elapsed monotonic
  // time cross its civil midnight, but this is still the March 8 snapshot.
  const late={...items,observedAt:'2027-03-09T04:59:00Z',expiresInMs:900000};
  const lateAggregate={...aggregate,observedAt:late.observedAt,expiresInMs:900000};
  const r=view(late,lateAggregate,started);
  const p=presentReminders(r,started+120000);
  assert.equal(p.items?.rows.find(row=>row.title==='Fictional current')?.group,'today');
  assert.equal(p.observedDay,'2027-03-08');
  assert.equal(p.observedTimeZone,'America/New_York');
  const html=renderToStaticMarkup(<Reminders result={view(late,lateAggregate,performance.now())}/>);
  assert.match(html,/Due on 2027-03-08/);
  assert.match(html,/As of <time dateTime="2027-03-08">2027-03-08<\/time> · America\/New_York/);
  assert.doesNotMatch(html,/>Today<|Today · Selected lists/);
});
