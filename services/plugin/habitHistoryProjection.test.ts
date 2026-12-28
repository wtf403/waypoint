import {test} from 'node:test';
import assert from 'node:assert/strict';
import {decode} from './web/apps-sdk-ui/src/contracts';
import {decodeHabitHistory,historyDates,rowState} from './web/apps-sdk-ui/src/habitHistoryProjection';
import {decodeRemindersHabits} from './web/apps-sdk-ui/src/habitsProjection';

const date='2026-12-25',sync='2026-12-25T14:00:00Z';
const base={status:'ready',stats:{schemaVersion:1,kind:'waypoint.widget-stats',synthetic:false,availability:'ready',done:1,scheduled_total:2,streak_days:null,date},
 habits:[{id:'a',title:'A',day:date,version:1,done:true},{id:'b',title:'B',day:date,version:1,done:false}],
 reminders:{schemaVersion:1,timeZone:'UTC',lastSyncedAt:sync,streak:null,days:[
  {date:'2026-12-22',state:'unknown'},{date:'2026-12-23',state:'unscheduled'},
  {date:'2026-12-24',state:'covered',done:1,total:2},{date,state:'covered',done:1,total:2}],
 }};
const history={schemaVersion:1,coverage:'verified-selected-lists',timeZone:'UTC',lastSyncedAt:sync,
 firstDate:'2026-12-22',lastDate:date,expiresInMs:120000,rows:[
 {key:'a',title:'A',days:[{date:'2026-12-22',state:'unknown'},{date:'2026-12-23',state:'unscheduled'},
 {date:'2026-12-24',state:'missed'},{date,state:'completed'}]},
 {key:'b',title:'B',days:[{date:'2026-12-22',state:'unknown'},{date:'2026-12-23',state:'unscheduled'},
 {date:'2026-12-24',state:'completed'},{date,state:'pending'}]},
 ]};
const coverage=decodeRemindersHabits(base.reminders,date)!;
const todayRows=base.habits;
const parse=(value:unknown,now=100)=>decodeHabitHistory(value,coverage,0,todayRows,now);

test('certified projection exact, distinct statuses and no invented days',()=>{
 const h=parse(history)!; assert.equal(h.rows.length,2); assert.equal(h.expiresAt,120000);
 assert.equal(rowState(h.rows[0],'2026-12-21'),'unknown'); assert.equal(rowState(h.rows[0],'2026-12-22'),'unknown');
 assert.equal(rowState(h.rows[0],'2026-12-23'),'unscheduled');assert.equal(rowState(h.rows[0],'2026-12-24'),'missed');
 assert.equal(rowState(h.rows[0],date),'completed');assert.equal(rowState(h.rows[1],date),'pending');
 assert.deepEqual(historyDates(h,365),['2026-12-22','2026-12-23','2026-12-24',date]);
 assert.deepEqual(historyDates(h,2),['2026-12-24',date]);
 assert.ok(decode('today',{...base,habitHistory:history}).habitHistory);
});
test('missing, duplicate, mislabeled, cross-source, expired and extra fields fail closed',()=>{
 const variants:any[]=[
  {...history,coverage:'unknown'},{...history,timeZone:'Europe/Moscow'},{...history,lastSyncedAt:'2026-12-25T13:00:00Z'},
  {...history,expiresInMs:900001},{...history,firstDate:'2026-02-30'},{...history,lastDate:'2026-12-26'},
  {...history,extra:true},{...history,rows:[history.rows[0],history.rows[0]]},
  {...history,rows:[{...history.rows[0],days:history.rows[0].days.slice(1)},history.rows[1]]},
  {...history,rows:[{...history.rows[0],title:'Wrong'},history.rows[1]]},
  {...history,rows:[{...history.rows[0],days:history.rows[0].days.map((d,i)=>i===0?{...d,state:'completed'}:d)},history.rows[1]]},
  {...history,rows:[{...history.rows[0],days:history.rows[0].days.map((d,i)=>i===2?{...d,state:'pending'}:d)},history.rows[1]]},
  {...history,rows:[{...history.rows[0],days:history.rows[0].days.map((d,i)=>i===3?{...d,state:'missed'}:d)},history.rows[1]]},
  {...history,rows:[{...history.rows[0],days:history.rows[0].days.map((d,i)=>i===2?{...d,state:'completed'}:d)},history.rows[1]]},
 ];
 for(const variant of variants)assert.equal(parse(variant),null);
 assert.equal(parse(history,120000),null);
});
test('optional malformed extension does not manufacture matrix or discard verified aggregate',()=>{
 const legacy=decode('today',base);assert.ok(legacy.habitCoverage);assert.equal(legacy.habitHistory,undefined);
 const malformed=decode('today',{...base,habitHistory:{...history,rows:[]}});
 assert.equal(malformed.status,'ready');assert.ok(malformed.habitCoverage);assert.equal(malformed.habitHistory,undefined);
 assert.equal(decode('today',{status:'disconnected'}).habitHistory,undefined);
});
