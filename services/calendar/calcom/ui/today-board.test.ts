import {expect,test} from 'bun:test';
import {readFileSync} from 'node:fs';
import {decodeCalcomToday,visibleCalcomToday,calcomTodayLabels,calcomTodaySections} from './today-board';
const fixture=JSON.parse(readFileSync(process.env.CALCOM_TODAY_UI_FIXTURE!,'utf8'));
const original=fixture.projection,wall=Date.parse(fixture.wallNow),begin=1000,received=1200;
const dup=()=>structuredClone(original);
const decode=(v:unknown=original,start=begin,end=received,now=wall)=>decodeCalcomToday(v,start,end,now);
test('actual Python fictional projection preserves typed busy and neutral account-host bookings',()=>{
 const x=decode();
 expect(x.provider).toBe('calcom');expect(x.calendarEvents).toBe('not-provided');
 expect(x).not.toHaveProperty('events');
 expect(x.busy.status).toBe('ready');expect(x.bookings.status).toBe('ready');
 if(x.busy.status!=='ready'||x.bookings.status!=='ready')throw Error('missing fixture');
 expect(x.busy.coverage).toBe('selected-busy-intervals-only');expect(x.bookings.coverage).toBe('account-host-bookings-partial');
 expect(x.busy.rows.length).toBe(2);expect(x.bookings.rows.length).toBe(4);
 expect(x.busy.rows.every(row=>Object.keys(row).sort().join(',')==='end,key,start')).toBe(true);
 expect(x.bookings.rows.every(row=>row.label==='Cal.com booking'&&!Object.hasOwn(row,'title'))).toBe(true);
 expect(x.bookings.rows.some(row=>row.status==='pending')).toBe(true);
 expect(x.bookings.rows.map(r=>[r.start,r.end])).toEqual(original.bookings.items.map((r:any)=>[r.start,r.end]));
 expect(x.busy.rows.at(-1)?.end).toBe('2030-04-15T22:00:00.000Z');
});
test('no result, invalid envelope, unknown zone, future day or generic Calendar data fail closed',()=>{
 for(const value of [null,{}, {schemaVersion:1,view:'calendar'}, {...dup(),events:[]},{...dup(),calendarEvents:'complete'},
  {...dup(),timeZone:'invalid/zone'},{...dup(),day:'2030-04-16'},{...dup(),view:'calendar'}]){
  const x=decode(value);expect(x.busy.status).toBe('unavailable');expect(x.bookings.status).toBe('unavailable');expect(x.calendarEvents).toBe('not-provided');
  expect(x.busy).not.toHaveProperty('rows');
 }
 expect(decode(original,2000,1000).busy.status).toBe('unavailable');
});
test('invalid private fields, duplicate or out-of-window intervals deny only that lane',()=>{
 const a=dup();a.busy.items[0].title='Invented event';let x=decode(a);
 expect(x.busy.status).toBe('unavailable');expect(x.bookings.status).toBe('ready');
 const b=dup();b.busy.items[1].key=b.busy.items[0].key;x=decode(b);expect(x.busy.status).toBe('unavailable');
 const c=dup();c.busy.items[0].start='2030-04-14T00:00:00.000Z';x=decode(c);expect(x.busy.status).toBe('unavailable');
 const overlapping=dup();overlapping.busy.items[1].start=overlapping.busy.items[0].end;expect(decode(overlapping).busy.status).toBe('unavailable');
 const d=dup();d.bookings.items[0].title='Unapproved name';x=decode(d);expect(x.bookings.status).toBe('unavailable');expect(x.busy.status).toBe('ready');
 const e=dup();e.bookings.items[0].email='fake@example.invalid';x=decode(e);expect(x.bookings.status).toBe('unavailable');
 const f=dup();f.bookings.coverage='complete';x=decode(f);expect(x.bookings.status).toBe('unavailable');
});
test('empty, partial and unavailable stay distinct; none implies a free calendar',()=>{
 const v=dup();v.busy.items=[];v.busy.coverage='selected-busy-intervals-partial';
 v.bookings={status:'unavailable',reason:'provider-unavailable'};
 const x=decode(v);
 expect(x.busy.status).toBe('ready');if(x.busy.status!=='ready')throw Error('busy missing');
 expect(x.busy.coverage).toBe('selected-busy-intervals-partial');expect(x.busy.rows).toEqual([]);
 expect(x.bookings).toEqual({status:'unavailable'});expect(x.calendarEvents).toBe('not-provided');
 expect(calcomTodayLabels.busyEmpty).toBe('No busy intervals returned');expect(calcomTodayLabels.bookingsEmpty).toBe('No bookings returned');
 const sections=calcomTodaySections(x,received,wall);expect(sections.calendarNotice).toBe('Calendar events not provided by Cal.com');
 expect(sections.busy).toMatchObject({heading:'Busy blocks',status:'ready',coverageText:calcomTodayLabels.busyPartial,emptyText:calcomTodayLabels.busyEmpty,rows:[]});
 expect(sections.bookings).toEqual({heading:'Cal.com bookings',status:'unavailable',message:'Unavailable'});
});
test('conservative RTT, wall clock age, expiry boundary and midnight never retain stale rows',()=>{
 const x=decode();
 if(x.busy.status!=='ready')throw Error('busy missing');
 expect(x.busy.expiresAt).toBeLessThanOrEqual(begin+original.busy.expiresInMs);
 expect(visibleCalcomToday(x,x.busy.expiresAt-1,wall).busy.status).toBe('ready');
 expect(visibleCalcomToday(x,x.busy.expiresAt,wall).busy).toEqual({status:'stale'});
 expect(calcomTodaySections(x,x.busy.expiresAt,wall).busy).toEqual({heading:'Busy blocks',status:'stale',message:'Out of date'});
 expect(visibleCalcomToday(x,received-1,wall).busy.status).toBe('unavailable');
 expect(visibleCalcomToday(x,received,wall+300000).busy.status).toBe('stale');
 const expired=dup();expired.busy.expiresInMs=100;expect(decode(expired).busy.status).toBe('stale');
 expect(decode(original,begin,received,Date.parse('2030-04-15T22:00:00.000Z')).busy.status).toBe('stale');
 expect(visibleCalcomToday(x,received,Date.parse('2030-04-15T22:00:00.000Z')).busy.status).toBe('stale');
});
test('DST spring day bounds keep a clipped anonymous busy interval and a cross-midnight booking separate',()=>{
 const day='2027-03-14',timeZone='America/New_York',at='2027-03-14T12:00:00.000Z';
 const sample={schemaVersion:1,view:'today-calcom',calendarEvents:'not-provided',day,timeZone,
 busy:{status:'ready',coverage:'selected-busy-intervals-only',observedAt:at,expiresInMs:30000,items:[{key:'calcom-busy-1',start:'2027-03-14T05:00:00.000Z',end:'2027-03-15T04:00:00.000Z'}]},
 bookings:{status:'ready',coverage:'account-host-bookings-partial',observedAt:at,expiresInMs:30000,items:[{key:'calcom-booking-1',title:'Cal.com booking',status:'accepted',start:'2027-03-14T03:30:00.000Z',end:'2027-03-14T05:30:00.000Z'}]}};
 const x=decode(sample,1000,1200,Date.parse(at));
 expect(x.busy.status).toBe('ready');expect(x.bookings.status).toBe('ready');
 if(x.busy.status!=='ready'||x.bookings.status!=='ready')throw Error('DST fixture denied');
 expect((Date.parse(x.busy.rows[0].end)-Date.parse(x.busy.rows[0].start))/3600000).toBe(23);
 expect(x.bookings.rows[0].start).toBe(sample.bookings.items[0].start);
 const v=structuredClone(sample);v.busy.items[0].end='2027-03-15T04:00:00.001Z';
 expect(decode(v,1000,1200,Date.parse(at)).busy.status).toBe('unavailable');
});
