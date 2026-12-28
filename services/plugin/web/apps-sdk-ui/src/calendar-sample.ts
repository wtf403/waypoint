type SampleEvent = {readonly id: string; readonly title: string} & (
  {readonly allDay: true; readonly date: string} |
  {readonly allDay: false; readonly start: string; readonly end: string}
);

// Timed samples are instants. All-day samples are calendar dates.
const events: readonly SampleEvent[] = [
  {id: 'studio', title: 'Studio planning', allDay: false, start: '2027-03-08T15:30:00Z', end: '2027-03-08T16:00:00Z'},
  {id: 'library', title: 'Library pickup', allDay: false, start: '2027-03-08T19:00:00Z', end: '2027-03-08T19:30:00Z'},
  {id: 'reading', title: 'Reading day', allDay: true, date: '2027-03-09'},
  {id: 'garden', title: 'Garden club', allDay: false, start: '2027-03-11T23:30:00Z', end: '2027-03-12T01:00:00Z'},
  {id: 'pottery', title: 'Pottery class', allDay: false, start: '2027-03-13T16:00:00Z', end: '2027-03-13T17:30:00Z'},
];

export const sampleDates = Array.from({length: 7}, (_, i) =>
  '2027-03-' + String(i + 8).padStart(2, '0'));

export function localDateKey(instant: string) {
  const date = new Date(instant);
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

export function groupSampleWeek() {
  const sorted = [...events].sort((a, b) => {
    if (a.allDay) return b.allDay ? a.date.localeCompare(b.date) : -1;
    if (b.allDay) return 1;
    return Date.parse(a.start) - Date.parse(b.start);
  });
  return sampleDates.map(date => ({
    date,
    events: sorted.filter(event => (event.allDay ? event.date : localDateKey(event.start)) === date),
  }));
}

export type SampleDay = ReturnType<typeof groupSampleWeek>[number];

// Explicit fictional example, independent from the live snapshot.
import type {CalendarSnapshot} from './calendar-contract';
import {civilDate,dayOffset,inZone} from './calendar-contract';
export function fictionalCalendar(anchor?:string):CalendarSnapshot{
  const detailed:readonly SampleEvent[]=[...events,
    {id:'walk',title:'Morning walk',allDay:false,start:'2027-03-08T09:00:00Z',end:'2027-03-08T10:00:00Z'},
    {id:'project',title:'Project focus',allDay:false,start:'2027-03-08T15:45:00Z',end:'2027-03-08T17:00:00Z'},
    {id:'journal',title:'Journal',allDay:true,date:'2027-03-08'},
  ];
  const day=civilDate(anchor)?anchor:sampleDates[0];
  const offset=Math.round((Date.parse(day)-Date.parse(sampleDates[0]))/86400000);
  const shift=(instant:string)=>new Date(Date.parse(instant)+offset*86400000).toISOString();
  return {day,timeZone:'UTC',truncated:false,expiresAt:Infinity,
    items:detailed.map(x=>x.allDay?{key:x.id,title:x.title,kind:'event',allDay:true,start:dayOffset(x.date,offset),end:dayOffset(x.date,offset+1),firstDay:dayOffset(x.date,offset),lastDay:dayOffset(x.date,offset)}:
      {key:x.id,title:x.title,kind:'event',allDay:false,start:shift(x.start),end:shift(x.end),firstDay:inZone(shift(x.start),'UTC'),lastDay:inZone(new Date(Date.parse(shift(x.end))-1).toISOString(),'UTC')})};
}
