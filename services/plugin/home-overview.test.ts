import {test,expect} from 'bun:test';
import {summarizeTile,pruneSummaries,calendarAgenda} from './web/apps-sdk-ui/src/home-overview';
import {initialNavOrder,validNavOrder,reorderNav} from './web/apps-sdk-ui/src/nav-order';
import type {Result} from './web/apps-sdk-ui/src/contracts';
test('local layout is exact known identifiers, no duplicates or arbitrary values',()=>{
 expect(validNavOrder(['health','calendar','tasks','goals','memory','learning'])).toEqual(['health','calendar','tasks','goals','memory','learning']);
 expect(validNavOrder(['health','health','tasks','goals','memory','learning'])).toEqual(initialNavOrder);
 expect(validNavOrder([...initialNavOrder,'unknown'])).toEqual(initialNavOrder);
 expect(reorderNav(initialNavOrder,'tasks','goals')).toEqual(['tasks','goals','calendar','memory','health','learning']);
 expect(reorderNav(initialNavOrder,'goals','memory')).toEqual(['tasks','calendar','memory','goals','health','learning']);
});
test('overview only projects the explicitly loaded view; not raw IDs, milestones or memory contents',()=>{
 const g=summarizeTile('goals',{status:'ready',goals:{items:[{id:1,title:'fictional private title',done:0,total:0,milestones:[],next:null}],truncated:true}},1000)!;
 expect(g.value).toBe('1 active shown');expect(g.items).toEqual([{title:'fictional private title',detail:'No milestones'}]);expect(JSON.stringify(g)).not.toContain('"id"');
 const m=summarizeTile('memory',{status:'ready',memory:{ids:['fictional-private-id'],receivedAt:1000}},1000)!;
 expect(m.value).toBe('1 selected');expect(JSON.stringify(m)).not.toContain('fictional-private-id');
 expect(summarizeTile('health',{status:'ready'},1000)?.value).toBe('Unavailable');
 expect(summarizeTile('tasks',{status:'disconnected'},1000)).toBeUndefined();
 expect(summarizeTile('goals',{status:'idle'},1000)).toBeUndefined();
});
test('provider TTL and shorter UI TTL bound cached summary lifetime',()=>{
 const r={status:'ready',reminders:{items:{status:'ready',expiresAt:1200,coverage:'unknown',observedAt:'2026-12-25T12:00:00Z',timeZone:'UTC',truncated:false,rows:[
 {title:'fictional',listTitle:'fictional list',dueDate:'2026-12-25',group:'today'},
 {title:'fictional2',listTitle:'fictional list',dueDate:null,group:'undated'}]},aggregate:{status:'unavailable'}}} as Result;
 expect(summarizeTile('tasks',r,1000)).toBeUndefined();
 const entry=summarizeTile('calendar',{status:'ready',calendar:{day:'2026-12-25',timeZone:'UTC',items:[],truncated:false,expiresAt:1200}},1000,new Date('2026-12-25T12:00:00Z'))!;
 expect(entry).toEqual({value:'0 returned',detail:'Selected calendar snapshot',expiresAt:1200});
 expect(summarizeTile('calendar',{status:'ready',calendar:{day:'2026-12-25',timeZone:'UTC',items:[],truncated:false,expiresAt:1200}},1200,new Date('2026-12-25T12:00:00Z'))).toBeUndefined();
 expect(pruneSummaries({calendar:entry},1199)).toEqual({calendar:entry});
 expect(pruneSummaries({calendar:entry},1200)).toEqual({});
});
test('home overview caps explicitly selected rows and omits URL paths, credentials and raw handles',()=>{
 const long='A'.repeat(120);
 const items=Array.from({length:5},(_,i)=>({id:'hidden-'+i,folderId:'hidden-folder',kind:'course' as const,title:i===0?long:'Course '+i,url:'https://example.com/private-course?token=fictional-secret',version:1}));
 const learning=summarizeTile('learning',{status:'ready',learning:{folders:[],items,observedAt:'2026-12-25T12:00:00Z',expiresAt:1100}},1000)!;
 expect(learning.items?.length).toBe(4);expect(learning.items?.[0].title.length).toBe(96);
 expect(learning.items?.[0].detail).toBe('Course · example.com');
 expect(JSON.stringify(learning)).not.toContain('fictional-secret');
 expect(JSON.stringify(learning)).not.toContain('hidden-');
 expect(learning.expiresAt).toBe(1100);
 expect(summarizeTile('memory',{status:'ready',memory:{ids:['hidden-id'],receivedAt:1000}},1000)?.items).toBeUndefined();
});

test('Today uses selected calendar events for exactly one civil day and does not guess reminder list identity',()=>{
 const snapshot={day:'2026-12-25',timeZone:'UTC',expiresAt:1200,truncated:false,items:[
 {key:'fictional-event',title:'Verified event',kind:'event' as const,allDay:false,start:'2026-12-25T10:00:00Z',end:'2026-12-25T11:00:00Z',firstDay:'2026-12-25',lastDay:'2026-12-25'},
 {key:'fictional-task',title:'Unknown list task',kind:'task' as const,allDay:true,start:'2026-12-25',end:'2026-12-26',firstDay:'2026-12-25',lastDay:'2026-12-25'},
 {key:'fictional-future',title:'Future event',kind:'event' as const,allDay:false,start:'2026-12-26T10:00:00Z',end:'2026-12-26T11:00:00Z',firstDay:'2026-12-26',lastDay:'2026-12-26'}
 ]};
 expect(calendarAgenda(snapshot,'2026-12-25').map(x=>x.title)).toEqual(['Verified event']);
 expect(calendarAgenda(snapshot,'2026-12-24')).toEqual([]);
 expect(summarizeTile('calendar',{status:'ready',calendar:snapshot},1000,new Date('2026-12-25T12:00:00Z'))?.items?.map(x=>x.title)).toEqual(['Verified event']);
 expect(summarizeTile('calendar',{status:'ready',calendar:snapshot},1000,new Date('2027-01-20T12:00:00Z'))?.value).toBe('Unavailable');
});

test('selected device calendar coverage does not turn the next civil day into a verified empty day',()=>{
 const snapshot={day:'2027-03-14',timeZone:'America/New_York',expiresAt:1250,truncated:false,coverage:'selected-device-query-only' as const,items:[]};
 const result:Result={status:'ready',calendar:snapshot};
 expect(summarizeTile('calendar',result,1000,new Date('2027-03-15T03:59:59Z'))?.value).toBe('0 returned');
 expect(summarizeTile('calendar',result,1001,new Date('2027-03-15T04:00:00Z'))?.value).toBe('Unavailable');
});

test('goal progress on Home uses the same completed fraction as Goals detail and never rounds up to complete',()=>{
 const fixture={status:'ready',goals:{items:[
  {id:1,title:'Fictional two of three',done:2,total:3,milestones:null,next:null},
  {id:2,title:'Fictional almost complete legacy count',done:199,total:200,milestones:null,next:null},
  {id:3,title:'Fictional complete',done:3,total:3,milestones:null,next:null},
 ],truncated:false}} as Result;
 const items=summarizeTile('goals',fixture,1000)?.items;
 expect(items?.map(x=>x.progress)).toEqual([66,99,100]);
 expect(items?.map(x=>x.detail)).toEqual(['2 / 3 milestones','199 / 200 milestones','3 / 3 milestones']);
});
