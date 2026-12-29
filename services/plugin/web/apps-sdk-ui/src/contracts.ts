import type {AccountCatalog} from './reminders-account-contract';
import {decodeLearningSnapshot,type LearningSnapshot} from './learning-contract';
import {decodeReminderTree,type ReminderTree} from './reminders-tree';
import {decodeRemindersHabits,type RemindersHabits} from './habitsProjection';
import {decodeHabitHistory,type HabitHistory} from './habitHistoryProjection';
import {decodeGoals,type GoalsData} from './goals-contract';
import {decodeCalendar,type CalendarSnapshot} from './calendar-contract';
// Exact read-only response contract projection from pinned app/index.html.
export type View = 'today'|'goals'|'tasks'|'calendar'|'memory'|'health'|'learning';
export type Status = 'idle'|'loading'|'ready'|'disconnected'|'unavailable'|'closed';
export type Row = { key:string; title:string; detail:string; done?:boolean };
export type Group = {title:string;items:Row[];truncated:boolean};
export type MemorySnapshot = {ids:readonly string[];receivedAt:number};
export type BrowserHomeAggregate = {done:number;total:number};
export type BrowserHome = {state:'loading'|'unavailable'|'paused'} | {state:'ready';aggregate:BrowserHomeAggregate};
export type Result = {status:Status; browserHome?:BrowserHome; groups?:Group[]; stats?:{done:number;total:number;streak:number|null;date:string}; message?:string; reminders?:RemindersResult; accountReminders?:AccountCatalog; habitCoverage?:RemindersHabits; habitHistory?:HabitHistory; goals?:GoalsData; memory?:MemorySnapshot; calendar?:CalendarSnapshot; learning?:LearningSnapshot};
type Obj=Record<string,unknown>;
const record=(v:unknown):v is Obj=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const exact=(v:unknown,keys:string[]):v is Obj=>record(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const str=(v:unknown):v is string=>typeof v==='string'&&v.length<=4096;
const integer=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0;
const id=(v:unknown):v is number=>integer(v)&&v>0;
const nullable=(v:unknown)=>v===null||str(v);
const invalid:Result={status:'unavailable',message:'View unavailable under the current read-only limits.'};
export const disconnected=(view:View):Result=>({status:'disconnected',message:{
 today:'No authorized Waypoint connection.',
 goals:'Goals aren’t connected.',
 tasks:'Apple Reminders isn’t connected.',
 calendar:'Calendar isn’t connected.',
 memory:'Mem0 isn’t connected.',
 health:'Health is not connected. No measurements loaded.',
 learning:'Learning library isn’t connected.',
}[view]});
export const reminderGroups = [
  ['overdue', 'Overdue'], ['today', 'Today'], ['upcoming', 'Upcoming'], ['undated', 'No due date'],
] as const;

type ReminderGroup = typeof reminderGroups[number][0];
type OpenReminder = { title:string; listTitle:string; dueDate:string|null; group:ReminderGroup };
type ReminderFreshness = { observedAt:string; timeZone:string; expiresAt:number };
type ReminderPart<T> = { status:'unavailable'|'stale' } | ({ status:'ready' } & ReminderFreshness & T);
type ReminderItems = { coverage:'unknown'; rows:OpenReminder[]; truncated:boolean; tree?:ReminderTree };
type ReminderAggregate = { done:number; total:number; streakDays:number|null };

export type RemindersResult = {
  items:ReminderPart<ReminderItems>;
  aggregate:ReminderPart<ReminderAggregate>;
};

function reminderPart<T>(
  value:unknown,
  keys:string[],
  startedAt:number,
  parse:(value:Obj)=>T|null,
):ReminderPart<T>|null {
  if(exact(value,['status'])&&(value.status==='unavailable'||value.status==='stale')) {
    return {status:value.status};
  }
  if(!exact(value,['status','observedAt','timeZone','expiresInMs',...keys])||value.status!=='ready'
    ||!str(value.observedAt)||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value.observedAt)
    ||!Number.isFinite(Date.parse(value.observedAt))
    ||!str(value.timeZone)||value.timeZone.length>80
    ||!integer(value.expiresInMs)||value.expiresInMs===0||value.expiresInMs>900000) return null;
  try {
    new Intl.DateTimeFormat(undefined,{timeZone:value.timeZone});
  } catch {
    return null;
  }
  const payload=parse(value);
  return payload===null?null:{
    ...payload, status:'ready', observedAt:value.observedAt, timeZone:value.timeZone,
    // Deduct the full tool round trip from server freshness.
    expiresAt:startedAt+value.expiresInMs,
  };
}

function openReminder(value:unknown):OpenReminder|null {
  if(!exact(value,['title','listTitle','dueDate','group'])
    ||!str(value.title)||!value.title.length||value.title.length>256
    ||!str(value.listTitle)||!value.listTitle.length||value.listTitle.length>256) return null;
  const group=reminderGroups.find(([key])=>key===value.group)?.[0];
  if(group===undefined) return null;
  const dueDate=value.dueDate;
  if(group==='undated') {
    if(dueDate!==null) return null;
    return {title:value.title,listTitle:value.listTitle,dueDate,group};
  }
  if(!str(dueDate)||!/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) return null;
  const date=new Date(dueDate);
  if(!Number.isFinite(date.getTime())||date.toISOString().slice(0,10)!==dueDate) return null;
  return {title:value.title,listTitle:value.listTitle,dueDate,group};
}

function decodeReminders(value:unknown,startedAt:number):Result {
  if(exact(value,['status','view'])&&value.view==='tasks'&&value.status==='disconnected') {
    return disconnected('tasks');
  }
  if(!exact(value,['schemaVersion','view','items','aggregate'])||value.schemaVersion!==1||value.view!=='tasks') {
    return invalid;
  }
  // Optional graph is validated independently so malformed nesting never
  // erases safe legacy rows or the independent aggregate.
  const itemKeys=record(value.items)&&Object.hasOwn(value.items,'tree')?['coverage','rows','truncated','tree']:['coverage','rows','truncated'];
  const items=reminderPart<ReminderItems>(value.items,itemKeys,startedAt,part=>{
    if(part.coverage!=='unknown'||!Array.isArray(part.rows)||part.rows.length>30
      ||typeof part.truncated!=='boolean') return null;
    const rows:OpenReminder[]=[];
    for(const value of part.rows) {
      const row=openReminder(value);
      if(row===null) return null;
      rows.push(row);
    }
    const tree=decodeReminderTree(part.tree,rows,part.truncated);
    return {coverage:part.coverage, rows, truncated:part.truncated,...(tree?{tree}:{})};
  });
  const aggregate=reminderPart<ReminderAggregate>(value.aggregate,['done','total','streakDays'],startedAt,part=>{
    if(!integer(part.total)||part.total>4096||!integer(part.done)||part.done>part.total
      ||!(part.streakDays===null||(integer(part.streakDays)&&part.streakDays<=36500))) return null;
    return {done:part.done, total:part.total, streakDays:part.streakDays};
  });
  return {
    status: items?.status==='ready'||aggregate?.status==='ready'?'ready':'unavailable',
    reminders:{items:items??{status:'unavailable'}, aggregate:aggregate??{status:'unavailable'}},
  };
}

const memoryId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const memoryUnavailable: Result = {status:'unavailable', message:'Couldn’t load memories. Refresh to retry.'};

function decodeMemory(response: unknown): Result {
  if (exact(response, ['state']) && response.state === 'disconnected') {
    return disconnected('memory');
  }
  if (!exact(response, ['state', 'schemaVersion', 'items']) ||
      response.state !== 'ready' || response.schemaVersion !== 1 ||
      !Array.isArray(response.items) || response.items.length > 30) {
    return memoryUnavailable;
  }

  const ids = new Set<string>();
  for (const item of response.items) {
    if (!exact(item, ['id']) || typeof item.id !== 'string' ||
        item.id.length !== 36 || !memoryId.test(item.id) || ids.has(item.id)) {
      return memoryUnavailable;
    }
    ids.add(item.id);
  }
  return {
    status:'ready',
    message:'Connected to Mem0.',
    memory:{ids:[...ids], receivedAt:Date.now()},
  };
}

export function decode(view:View,x:unknown,startedAt=performance.now()):Result{
  if(view==='tasks')return decodeReminders(x,startedAt);
  if(view==='health')return disconnected(view);
  if(view==='learning'){
    if(exact(x,['schemaVersion','status'])&&x.schemaVersion===1&&x.status==='disconnected')return disconnected(view);
    const learning=decodeLearningSnapshot(x,startedAt);
    return learning?{status:'ready',learning}:{status:'unavailable',message:'Learning library unavailable.'};
  }
  if(view==='memory')return decodeMemory(x);
  if(view==='today'){
    if(exact(x,['status'])&&x.status==='disconnected')return disconnected(view);
    const withHistory=exact(x,['status','stats','habits','reminders','habitHistory']);
    const withReminders=withHistory||exact(x,['status','stats','habits','reminders']);
    if((!withReminders&&!exact(x,['status','stats','habits']))||x.status!=='ready')return invalid;
    const s=x.stats;if(!record(s)||s.schemaVersion!==1||s.kind!=='waypoint.widget-stats'||s.synthetic!==false||s.availability!=='ready'||!integer(s.done)||!integer(s.scheduled_total)||s.scheduled_total>4096||s.done>s.scheduled_total||!(s.streak_days===null||integer(s.streak_days))||!str(s.date)||!Array.isArray(x.habits)||x.habits.length>4096)return invalid;
    const rows:Row[]=[];for(const h of x.habits){if(!record(h)||!str(h.id)||!str(h.day)||h.day!==s.date||!integer(h.version)||!str(h.title)||typeof h.done!=='boolean')return invalid;rows.push({key:h.id,title:h.title,detail:h.day,done:h.done})}
    const reminders=withReminders?decodeRemindersHabits(x.reminders,s.date):null;
    if(withReminders&&!reminders)return invalid;
    const today=reminders?.days.get(s.date);
    if(today?.state==='unscheduled'&&(s.scheduled_total!==0||rows.length!==0))return invalid;
    if(today?.state==='covered'&&(today.total!==s.scheduled_total||today.done!==s.done
        ||rows.length!==today.total||new Set(rows.map(row=>row.key)).size!==rows.length
        ||rows.filter(row=>row.done).length!==today.done))return invalid;
    return {status:'ready',stats:{done:s.done,total:s.scheduled_total,streak:s.streak_days,date:s.date},
      groups:[{title:'Today',items:rows.slice(0,30),truncated:rows.length>30}],habitCoverage:reminders??undefined,
      habitHistory:withHistory&&reminders?decodeHabitHistory(x.habitHistory,reminders,startedAt,rows)??undefined:undefined};
  }
  if(exact(x,['status','view'])&&x.status==='disconnected'&&x.view===view)return disconnected(view);
  if(!exact(x,['status','schemaVersion','view','day','timeZone','data'])||x.status!=='ready'||x.view!==view||!str(x.day)||!str(x.timeZone))return invalid;
  if(view==='goals'){
    const goals=decodeGoals(x.schemaVersion,x.data);
    return goals===null?invalid:{status:'ready',goals};
  }
  if(x.schemaVersion!==1)return invalid;
  if(view==='calendar'){
    const calendar=decodeCalendar(x.day,x.timeZone,x.data,startedAt);
    if(!calendar)return invalid;
    return {status:'ready',calendar,groups:[{title:'Next 7 days',items:calendar.items.map(row=>({key:row.key,title:row.title,detail:row.allDay?'All day':row.start+' – '+row.end})),truncated:calendar.truncated}]};
  }
  return invalid;
}
