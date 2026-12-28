import {test,expect} from 'bun:test';
import {calendarDayBounds,calendarTimeline,itemsOn,coveredBy,type CalendarItem,deployedCalendarAccess} from './web/apps-sdk-ui/src/calendar-contract';
import {fictionalCalendar} from './web/apps-sdk-ui/src/calendar-sample';
const hour=3600000;
test('real DST day widths and skipped date',()=>{
 expect(calendarDayBounds('2027-03-14','America/New_York')!.end-calendarDayBounds('2027-03-14','America/New_York')!.start).toBe(23*hour);
 expect(calendarDayBounds('2027-11-07','America/New_York')!.end-calendarDayBounds('2027-11-07','America/New_York')!.start).toBe(25*hour);
 expect(calendarDayBounds('2011-12-30','Pacific/Apia')).toBeNull();
});
test('fictional month events and opt-in exact day scope',()=>{
 const s=fictionalCalendar('2027-12-27');
 expect(s.day).toBe('2027-12-27');
 expect(itemsOn(s,s.day).filter(x=>x.kind==='event').length).toBe(5);
 expect(coveredBy(s,'2028-01-03')).toBe(false);
 expect(itemsOn(s,'2028-01-03')).toEqual([]);
 const t=calendarTimeline(itemsOn(s,s.day),s.day,s.timeZone)!;
 expect(t.blocks.length).toBe(4);
 expect(t.blocks.find(x=>x.item.key==='walk')!.lanes).toBe(1);
 expect(t.blocks.find(x=>x.item.key==='studio')!.lanes).toBe(2);
 expect(t.blocks.find(x=>x.item.key==='project')!.lanes).toBe(2);
 expect(t.blocks.find(x=>x.item.key==='library')!.lanes).toBe(1);
 expect(t.blocks.every(x=>x.height>=44-1e-8)).toBe(true);
});
test('actual overlap keeps distinct repeated-hour instants',()=>{
 const mk=(key:string,start:string,end:string):CalendarItem=>({key,title:key,kind:'event',allDay:false,start,end,firstDay:'2027-11-07',lastDay:'2027-11-07'});
 const t=calendarTimeline([mk('early','2027-11-07T05:00:00Z','2027-11-07T05:30:00Z'),mk('late','2027-11-07T06:00:00Z','2027-11-07T06:30:00Z')],'2027-11-07','America/New_York')!;
 expect(t.blocks[1].top-t.blocks[0].top).toBe(64);
 expect(t.blocks.every(x=>x.lanes===1)).toBe(true)
});
test('four dense simultaneous events use accessible agenda fallback',()=>{
 const s=fictionalCalendar();
 const row=itemsOn(s,s.day).find(x=>x.key==='walk')!;
 expect(calendarTimeline(Array.from({length:4},(_,i)=>({...row,key:'dense-'+i})),s.day,s.timeZone)).toBeNull();
});
test('all-day and calendar task are not treated as timed events',()=>{
 const s=fictionalCalendar();
 const rows=itemsOn(s,s.day);
 const all=rows.find(x=>x.allDay)!;
 expect(calendarTimeline([all,{...rows.find(x=>!x.allDay)!,kind:'task'}],s.day,s.timeZone)).toBeNull();
 expect(deployedCalendarAccess()).toBe('off');
});
test('exclusive boundary does not duplicate an ending event or next-day start',()=>{
 const s=fictionalCalendar(),r=itemsOn(s,s.day).find(x=>!x.allDay)!;
 const prior={...r,start:'2027-03-07T23:00:00Z',end:'2027-03-08T00:00:00Z'};
 const next={...r,start:'2027-03-09T00:00:00Z',end:'2027-03-09T01:00:00Z'};
 expect(calendarTimeline([prior,next],s.day,s.timeZone)).toBeNull();
});
