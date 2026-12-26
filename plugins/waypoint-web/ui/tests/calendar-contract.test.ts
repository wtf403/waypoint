import {test,expect} from 'bun:test';
import {decodeCalendarTool,onDay,boardCovers} from '../src/calcom-contract';
const fixture=()=>({structuredContent:{schemaVersion:1,view:'calendar',connection:'connected'},
 _meta:{calendarBoard:{schema:'waypoint.calendar-board.v1',provider:'calcom',
 range:{fromDate:'2042-05-08',toDateExclusive:'2042-05-15',timeZone:'UTC'},
 coverage:{calendars:'complete',busy:'complete',bookings:'partial',schedule:'not_requested'},
 calendars:[{key:'c1',label:'Fictional calendar',selected:true}],
 busy:[{key:'b1',start:'2042-05-08T08:00:00.000Z',end:'2042-05-08T09:00:00.000Z'}],
 bookings:[{key:'k1',title:'Fictional study session',start:'2042-05-08T08:30:00.000Z',end:'2042-05-08T09:00:00.000Z',status:'accepted'}],
 scheduleWindows:[],fetchedAt:'2042-05-08T07:00:00.000Z',expiresInMs:5000}}});
test('only the contracted private UI metadata carries fictional rows',()=>{
 const now=performance.now(),result=decodeCalendarTool(fixture(),now);
 expect(result.status).toBe('ready');expect(result.calendarBoard?.bookings[0]?.title).toBe('Fictional study session');
 expect(boardCovers(result.calendarBoard,'2042-05-15')).toBe(false);
 expect(onDay(result.calendarBoard,result.calendarBoard?.busy??[],'2042-05-09')).toEqual([]);
 const withoutMeta={structuredContent:fixture().structuredContent};
 expect(decodeCalendarTool(withoutMeta,now).status).toBe('unavailable');
});
test('disconnect, invalid scope shape and expired response do not retain rows',()=>{
 const now=performance.now(),wrong=fixture();wrong.structuredContent.connection='reauthorize';
 expect(decodeCalendarTool(wrong,now).calendarBoard).toBeUndefined();
 const invalid=fixture();invalid._meta.calendarBoard.calendars[0].selected=false;
 expect(decodeCalendarTool(invalid,now).status).toBe('unavailable');
 expect(decodeCalendarTool(fixture(),now-5001).status).toBe('unavailable');
 const extra=fixture();Object.assign(extra._meta.calendarBoard,{unreviewedField:'fictional'});
 expect(decodeCalendarTool(extra,now).status).toBe('unavailable');
});
