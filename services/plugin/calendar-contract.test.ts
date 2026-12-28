import {test,expect} from 'bun:test';
import {decode} from './web/apps-sdk-ui/src/contracts';
import {dayOffset,itemsOn,coveredBy,decodeDeviceTodayEvents,deployedCalendarAccess} from './web/apps-sdk-ui/src/calendar-contract';
const date='2027-03-08', zone='UTC';
const event=(id:number,title:string,start:string,end:string,allDay=false)=>({id,kind:'event',recurrenceId:null,key:JSON.stringify(['event',id,null]),title,start,end,allDay,startHome:start,endHome:end});
const fixture={status:'ready',schemaVersion:1,view:'calendar',day:date,timeZone:zone,data:{items:[event(1,'Fictional timed','2027-03-08T15:30:00Z','2027-03-08T16:00:00Z'),event(2,'Fictional all day','2027-03-09','2027-03-10',true),event(3,'Fictional crossing overnight','2027-03-11T23:30:00Z','2027-03-12T01:00:00Z'),event(4,'Fictional ends at midnight','2027-03-12T23:30:00Z','2027-03-13T00:00:00Z')],truncated:false}};
test('strict existing v1 type preserves day and timezone and overlaps',()=>{const result=decode('calendar',fixture);expect(result.status).toBe('ready');let s=result.calendar!;expect(itemsOn(s,date).length).toBe(1);expect(itemsOn(s,dayOffset(date,1))[0].allDay).toBe(true);expect(itemsOn(s,'2027-03-10')).toEqual([]);expect(itemsOn(s,'2027-03-12').length).toBe(2);expect(itemsOn(s,'2027-03-13')).toEqual([]);expect(coveredBy(s,'2027-03-14')).toBe(true);expect(coveredBy(s,'2027-03-15')).toBe(false)});
test('unknown/unavailable vs empty, no guessing data',()=>{expect(decode('calendar',{status:'disconnected',view:'calendar'}).status).toBe('disconnected');expect(decode('calendar',{...fixture,data:{items:[],truncated:false}}).calendar?.items).toEqual([]);expect(decode('calendar',{...fixture,data:{items:[],truncated:true}}).calendar?.truncated).toBe(true);expect(decode('calendar',{...fixture,schemaVersion:2}).status).toBe('unavailable')});
test('invalid dates, duplicate ids, invalid timezone, non-window row, extra fields and expired snapshot denied',()=>{for(const bad of [{...fixture,day:'2027-02-30'},{...fixture,timeZone:'fake/zone'},{...fixture,data:{items:[fixture.data.items[0],fixture.data.items[0]],truncated:false}},{...fixture,data:{items:[event(5,'invalid','2027-02-30','2027-03-02',true)],truncated:false}},{...fixture,data:{items:[event(5,'outside','2027-04-01','2027-04-02',true)],truncated:false}},{...fixture,data:{items:[{...fixture.data.items[0],private:'bad'}],truncated:false}}])expect(decode('calendar',bad).status).toBe('unavailable');expect(decode('calendar',fixture,performance.now()-301000).status).toBe('unavailable')});

const dDay='2027-03-14',dZone='America/New_York',dWall=Date.parse('2027-03-14T16:00:00Z'),startMono=1000,receiveMono=1200;
const deviceEvent=(id:number,allDay:boolean,start:string,end:string,firstDay=dDay,lastDay=dDay)=>({key:'event-'+id.toString(16).padStart(64,'0'),title:'Fictional device event',allDay,start,end,firstDay,lastDay});
const dFixture={status:'ready',observedAt:'2027-03-14T15:59:59Z',expiresInMs:180000,coverage:'selected-device-query-only',truncated:false,items:[
 deviceEvent(1,true,'2027-03-13','2027-03-15','2027-03-13',dDay),
 deviceEvent(2,false,'2027-03-14T15:00:00.000Z','2027-03-14T16:00:00.000Z'),
 deviceEvent(3,false,'2027-03-14T23:00:00.000Z','2027-03-15T04:00:00.000Z')
]};
const readDevice=(fixture:unknown=dFixture,day=dDay,zone=dZone,wall=dWall,received=receiveMono)=>decodeDeviceTodayEvents(day,zone,fixture,startMono,received,wall);
test('separately typed device Today projection is one day only, not iCloud or CalDAV',()=>{
 const v=readDevice()!;expect(v.coverage).toBe('selected-device-query-only');
 expect(v.expiresAt).toBe(startMono+dFixture.expiresInMs);
 expect(itemsOn(v,dDay).length).toBe(3);
 expect(coveredBy(v,'2027-03-13')).toBe(false);
 expect(coveredBy(v,'2027-03-15')).toBe(false);
 expect(itemsOn(v,'2027-03-15')).toEqual([]);
 expect(deployedCalendarAccess()).toBe('off');
 // Existing generic Calendar v1 decode must stay separate and deny.
 expect(decode('calendar',{status:'ready',schemaVersion:1,view:'today-agenda',day:dDay,timeZone:dZone,events:dFixture}).status).toBe('unavailable');
});
test('device valid empty, stale/incomplete/invalid dates and fallback deny',()=>{
 expect(readDevice({...dFixture,items:[]})?.items).toEqual([]);
 for(const bad of [
  {...dFixture,status:'stale'},{...dFixture,coverage:'selected-calendar-window'},
  {...dFixture,coverage:'calcom-busy'},
  {...dFixture,expiresInMs:300001},{...dFixture,expiresInMs:0},{...dFixture,expiresInMs:199},
  {...dFixture,observedAt:'2027-03-15T12:00:00Z'},
  {...dFixture,observedAt:'2027-03-14T15:00:00Z'},
  {...dFixture,observedAt:'2027-03-14T16:02:00Z'},
  {...dFixture,truncated:true,items:[]},
  {...dFixture,items:[{...dFixture.items[1],start:'2027-03-14T15:00:00.000001Z'}]},
  {...dFixture,items:[{...dFixture.items[0],calendarAlias:'not-allowed'}]},
  {...dFixture,items:[dFixture.items[0],dFixture.items[0]]},
  {...dFixture,items:[deviceEvent(5,true,'2027-03-15','2027-03-16','2027-03-15','2027-03-15')]},
  {...dFixture,items:[deviceEvent(6,false,'2027-03-15T04:00:00Z','2027-03-15T04:00:00Z')]},
  {...dFixture,items:[{...dFixture.items[1],firstDay:'2027-03-13'}]},
  {source:'eventkit-device-calendar-v1',status:'ready',coverage:'selected-device-query-only',eventCount:3}
 ])expect(readDevice(bad)).toBeNull();
 expect(readDevice(dFixture,dDay,'bad/zone')).toBeNull();
 expect(readDevice(dFixture,dDay,dZone,Date.parse('2027-03-15T04:00:00.000Z'))).toBeNull();
});
test('device Today TTL subtracts round-trip and expires by home midnight',()=>{
 const almostMidnight=Date.parse('2027-03-15T03:59:59.000Z');
 expect(readDevice({...dFixture,observedAt:'2027-03-15T03:59:58.000Z'},dDay,dZone,almostMidnight)!.expiresAt).toBe(receiveMono+1000);
 expect(readDevice(dFixture,dDay,dZone,dWall,startMono+180000)).toBeNull();
});
