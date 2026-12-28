import assert from 'node:assert/strict';
import {test} from 'node:test';
import {decode} from './web/apps-sdk-ui/src/contracts';
import {decodeRemindersHabits,habitDates,habitDay,habitMarker,habitPerformance} from './web/apps-sdk-ui/src/habitsProjection';

const date = '2026-03-09';
const legacy = {
  status:'ready',
  stats:{schemaVersion:1,kind:'waypoint.widget-stats',synthetic:false,availability:'ready',
    done:0,scheduled_total:1,streak_days:17,date},
  habits:[{id:'fixture-1',title:'Practice scales',day:date,version:0,done:false}],
};
const reminders = {
  schemaVersion:1,timeZone:'America/Los_Angeles',lastSyncedAt:'2026-03-09T15:00:00.123456Z',streak:null,
  days:[
    {date:'2026-03-05',state:'unknown'},
    {date:'2026-03-06',state:'unscheduled'},
    {date:'2026-03-07',state:'covered',done:1,total:1},
    {date:'2026-03-08',state:'covered',done:0,total:1},
    {date,state:'covered',done:0,total:1},
  ],
};

test('legacy and disconnected keep the existing bridge contract without claiming coverage',()=>{
  assert.equal(decode('today',{status:'disconnected'}).status,'disconnected');
  const result=decode('today',legacy);
  assert.equal(result.status,'ready');
  assert.equal(result.habitCoverage,undefined);
  assert.equal(habitDay(result.habitCoverage,date).state,'unknown');
  assert.equal(decode('tasks',{status:'disconnected',view:'tasks'}).status,'disconnected');
});

test('explicit, omitted, and scheduled dates map to distinct markers',()=>{
  const result=decode('today',{...legacy,reminders});
  assert.equal(result.status,'ready');
  assert.ok(result.habitCoverage);
  assert.equal(result.habitCoverage.streak,null);
  assert.equal(result.habitCoverage.lastSyncedAt,reminders.lastSyncedAt);
  const markers=habitDates(date,6).map(day=>habitMarker(habitDay(result.habitCoverage,day),day<date));
  assert.deepEqual(markers,['unknown','unknown','unscheduled',4,'missed','pending']);
  assert.equal(habitMarker({state:'covered',done:1,total:4},true),1);
  assert.equal(habitMarker({state:'covered',done:2,total:4},true),2);
  assert.equal(habitMarker({state:'covered',done:3,total:4},true),3);
});

test('zero scheduled is a verified unscheduled day only with authoritative coverage',()=>{
  const result=decode('today',{...legacy,stats:{...legacy.stats,scheduled_total:0},habits:[],
    reminders:{...reminders,days:[{date,state:'unscheduled'}],streak:0}});
  assert.equal(result.status,'ready');
  assert.equal(habitDay(result.habitCoverage,date).state,'unscheduled');
  assert.equal(result.habitCoverage?.streak,0);
});

test('malformed or contradictory projections fail closed',()=>{
  const invalidDays=[
    [{date,state:'covered',done:2,total:1}],
    [{date,state:'covered',done:0,total:0}],
    [{date,state:'covered',done:0,total:2}],
    [{date,state:'covered',done:1,total:1}],
    [{date,state:'unscheduled'}],
    [{date,state:'unknown',done:0,total:0}],
    [{date,state:'unknown'},{date,state:'unscheduled'}],
    [{date:'2026-02-30',state:'unknown'}],
    [{date:'2026-03-10',state:'unknown'}],
    [{date:'2025-03-09',state:'unscheduled'}],
  ];
  for (const days of invalidDays) assert.equal(decode('today',{...legacy,reminders:{...reminders,days}}).status,'unavailable');
  for (const bad of [{...reminders,timeZone:'Invalid/Zone'},{...reminders,lastSyncedAt:'2026-02-30T15:00:00Z'},null]) {
    assert.equal(decode('today',{...legacy,reminders:bad}).status,'unavailable');
  }
  assert.equal(decode('today',{...legacy,habits:[{...legacy.habits[0],done:true}],reminders}).status,'unavailable');
});

test('performance needs every date covered, excludes unscheduled dates and handles zero denominators',()=>{
  const missing=decodeRemindersHabits(reminders,date)!;
  assert.equal(habitPerformance(missing,7),null);
  assert.deepEqual(habitPerformance(missing,4),{completion:1/3,consistency:1/3});
  assert.equal(habitPerformance(decodeRemindersHabits({...reminders,days:[{date,state:'unscheduled'}]},date)!,1)?.completion,null);
  const days = habitDates(date,365).map(day=>({date:day,state:'covered',done:1,total:1}));
  assert.deepEqual(habitPerformance(decodeRemindersHabits({...reminders,days},date)!,365),{completion:1,consistency:1});
});

test('date windows cross DST and leap day without changing civil dates',()=>{
  assert.deepEqual(habitDates(date,3),['2026-03-07','2026-03-08','2026-03-09']);
  assert.deepEqual(habitDates('2024-03-01',3),['2024-02-28','2024-02-29','2024-03-01']);
});
