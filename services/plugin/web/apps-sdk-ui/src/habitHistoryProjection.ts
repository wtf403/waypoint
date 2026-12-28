import {habitDates, habitDay, type RemindersHabits} from './habitsProjection';

export type HistoryState = 'unknown'|'unscheduled'|'completed'|'missed'|'pending';
export type HabitHistoryRow = {key:string;title:string;days:ReadonlyMap<string,HistoryState>};
export type HabitHistory = {
  firstDate:string;lastDate:string;expiresAt:number;rows:readonly HabitHistoryRow[];
};
type Obj = Record<string,unknown>;
const object=(v:unknown):v is Obj=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const exact=(v:unknown,keys:string[]):v is Obj=>object(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const dateKey=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)
  &&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
const title=(v:unknown):v is string=>typeof v==='string'&&v.length>0&&v.length<=256&&v===v.trim()&&!/[\u0000-\u001f\u007f]/.test(v);
const key=(v:unknown):v is string=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,128}$/.test(v);
const states=new Set<HistoryState>(['unknown','unscheduled','completed','missed','pending']);

// An optional server-certified projection. No historical completion is inferred from a current checklist.
// All rows and dates must be explicit, bounded and reconcile with the same selected-list aggregate.
export function decodeHabitHistory(value:unknown,coverage:RemindersHabits,startedAt:number,
  todayRows:readonly {title:string;done?:boolean}[],now=performance.now()):HabitHistory|null{
  if(!exact(value,['schemaVersion','coverage','timeZone','lastSyncedAt','expiresInMs','firstDate','lastDate','rows'])
    ||value.schemaVersion!==1||value.coverage!=='verified-selected-lists'
    ||value.timeZone!==coverage.timeZone||value.lastSyncedAt!==coverage.lastSyncedAt
    ||typeof value.expiresInMs!=='number'||!Number.isSafeInteger(value.expiresInMs)||value.expiresInMs<1||value.expiresInMs>900000
    ||!Number.isFinite(startedAt)||!Number.isFinite(now)||startedAt>now||startedAt+value.expiresInMs<=now
    ||!dateKey(value.firstDate)||!dateKey(value.lastDate)||value.lastDate!==coverage.date
    ||value.firstDate>value.lastDate||value.firstDate<habitDates(coverage.date,365)[0]
    ||!Array.isArray(value.rows)||value.rows.length<1||value.rows.length>30)return null;
  const firstDate=value.firstDate,lastDate=value.lastDate;
  const dates=habitDates(lastDate,Math.round((Date.parse(lastDate)-Date.parse(firstDate))/86400000)+1);
  const dateSet=new Set(dates), keys=new Set<string>(), rows:HabitHistoryRow[]=[];
  for(const row of value.rows){
    if(!exact(row,['key','title','days'])||!key(row.key)||keys.has(row.key)||!title(row.title)
      ||!Array.isArray(row.days)||row.days.length!==dates.length)return null;
    const days=new Map<string,HistoryState>();
    for(const cell of row.days){
      if(!exact(cell,['date','state'])||!dateKey(cell.date)||!dateSet.has(cell.date)||days.has(cell.date)
        ||!states.has(cell.state as HistoryState)||(cell.state==='pending'&&cell.date!==lastDate)
        ||(cell.state==='missed'&&cell.date===lastDate))return null;
      days.set(cell.date,cell.state as HistoryState);
    }
    keys.add(row.key);rows.push({key:row.key,title:row.title,days});
  }
  for(const date of dates){
    const aggregate=habitDay(coverage,date), cells=rows.map(row=>row.days.get(date)!);
    if(aggregate.state==='unknown'){
      if(cells.some(state=>state!=='unknown'))return null;
      continue;
    }
    if(cells.includes('unknown'))return null;
    const scheduled=cells.filter(state=>state!=='unscheduled').length;
    const done=cells.filter(state=>state==='completed').length;
    if(aggregate.state==='unscheduled' ? scheduled!==0 : scheduled!==aggregate.total||done!==aggregate.done)return null;
  }
  const today=habitDay(coverage,lastDate);
  if(today.state==='covered'){
    // Opaque row keys may differ from instance IDs; compare exact title/completion multiset, not identity guesses.
    const actual=rows.flatMap(row=> {
      const state=row.days.get(lastDate);
      return state==='completed'||state==='pending'?[JSON.stringify([row.title,state==='completed'])]:[];
    }).sort();
    const expected=todayRows.map(row=>JSON.stringify([row.title,row.done===true])).sort();
    if(actual.length!==expected.length||actual.some((v,i)=>v!==expected[i]))return null;
  }
  return {firstDate,lastDate,expiresAt:startedAt+value.expiresInMs,rows};
}

export function historyDates(history:HabitHistory,length:number){
  // Exclude dates outside the certified window entirely. Unknown days *inside* it stay visible.
  return habitDates(history.lastDate,length).filter(date=>date>=history.firstDate);
}

export function rowState(row:HabitHistoryRow,date:string):HistoryState {
  return row.days.get(date)??'unknown';
}
