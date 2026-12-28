// Demo-only source. Imported by the isolated fictional host, never by the
// real app or browser owner host. One structured agenda drives both views.
import type {AddDraft} from './HomeAddDialog';
import type {TileItem,TileSummary} from './home-overview';
import type {CalendarSnapshot,CalendarItem} from './calendar-contract';
import {civilDate} from './calendar-contract';
import {fictionalCalendar} from './calendar-sample';

type AgendaRow={key:string;title:string;start:string;location?:string}&(
 {kind:'event';end:string}|{kind:'reminder';end?:never});
export type MockAgenda=readonly AgendaRow[];
const validTime=(x:string)=>/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(x);
const original:MockAgenda=[
 {key:'demo-team',kind:'event',title:'Team sync',start:'09:00',end:'09:30',location:'Studio'},
 {key:'demo-return',kind:'reminder',title:'Return library book',start:'11:00'},
 {key:'demo-lunch',kind:'event',title:'Lunch with a friend',start:'12:30',end:'13:15'},
 {key:'demo-library',kind:'event',title:'Library pickup',start:'14:30',end:'15:00',location:'Central Library'},
 {key:'demo-groceries',kind:'reminder',title:'Pick up groceries',start:''},
 {key:'demo-feedback',kind:'reminder',title:'Review design feedback',start:''},
];
export function initialMockCalendar():MockAgenda{return original.map(row=>({...row}))}
const sortRows=(rows:MockAgenda)=>[...rows].sort((a,b)=>(a.start||'24:00').localeCompare(b.start||'24:00'));
const clock=(time:string)=>{const [h,m]=time.split(':').map(Number);return (h%12||12)+':'+String(m).padStart(2,'0')+' '+(h<12?'AM':'PM')};
function range(start:string,end:string){const a=clock(start),b=clock(end);return (a.slice(-2)===b.slice(-2)?a.slice(0,-3):a)+' – '+b}
export function addMockCalendar(rows:MockAgenda,draft:AddDraft,day:string):MockAgenda{
 const title=draft.title.trim();
 if(!civilDate(day)||draft.date!==day||!title||title.length>120||/[\u0000-\u001f\u007f]/.test(title)||rows.length>=30)return rows;
 const key='demo-added-'+rows.length;
 if(rows.some(row=>row.key===key))return rows;
 if(draft.kind==='event'){
  if(!validTime(draft.start)||!validTime(draft.end)||draft.end<=draft.start)return rows;
  return sortRows([...rows,{key,kind:'event',title,start:draft.start,end:draft.end}]);
 }
 if(draft.kind==='reminder'&&(!draft.start||validTime(draft.start)))return sortRows([...rows,{key,kind:'reminder',title,start:draft.start}]);
 return rows;
}
export function mockCalendarTile(rows:MockAgenda,now=performance.now()):TileSummary{
 const items:TileItem[]=sortRows(rows).map(row=>({title:row.title,kind:row.kind,detail:row.kind==='reminder'&&!row.start?'Due today · No time':'',
  when:row.kind==='event'?range(row.start,row.end):row.start?clock(row.start):'',...(row.location?{location:row.location}:{})}));
 return {value:rows.length+' today',detail:'Fictional agenda',items,expiresAt:now+900000};
}
export function mockCalendarSnapshot(rows:MockAgenda,day:string):CalendarSnapshot{
 // Replace only the demo's anchor-day events. Keep the other explicitly
 // fictional days (including all-day and crossing-midnight date fixtures).
 const base=fictionalCalendar(day);
 const anchor:CalendarItem[]=sortRows(rows).flatMap(row=>row.kind==='event'?[{key:row.key,title:row.title,kind:'event',allDay:false,
  start:base.day+'T'+row.start+':00Z',end:base.day+'T'+row.end+':00Z',firstDay:base.day,lastDay:base.day}]:[]);
 return {...base,items:[...anchor,...base.items.filter(event=>event.firstDay>base.day||event.lastDay<base.day)]};
}
