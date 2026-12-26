import type {RemindersResult,Result} from './contracts';

type ReadyItems = Extract<RemindersResult['items'],{status:'ready'}>;
type ReadyAggregate = Extract<RemindersResult['aggregate'],{status:'ready'}>;

/** UI-only adapter. The remote host owns verified identity, consent and
 * selected-list scope. This function cannot connect a reminders provider or
 * infer that an unavailable account/list has zero tasks. */
export type RemindersPresentation = {
  items?:ReadyItems;
  aggregate?:ReadyAggregate;
  nextExpiry:number;
  message?:string;
  readOnly:boolean;
  scopeNote?:string;
  observedDay?:string;
  observedTimeZone?:string;
};

function fresh<T extends {status:string;expiresAt?:number}>(part:T|undefined,now:number):part is T & {status:'ready';expiresAt:number}{
  return part?.status==='ready'&&typeof part.expiresAt==='number'&&
    Number.isFinite(part.expiresAt)&&part.expiresAt>now;
}

export function presentReminders(result:Result,now:number):RemindersPresentation{
  // Explicit host/connection transitions win over any stale embedded result.
  // Never retain or display data across a disconnected/closed/loading tab.
  const empty=(message:string):RemindersPresentation=>({message,nextExpiry:Infinity,readOnly:false});
  if(!Number.isFinite(now)||now<0)return empty('Reminders unavailable.');
  if(result.status==='disconnected')return empty('Reminders source isn’t connected.');
  if(result.status==='closed')return empty('Reminders closed.');
  if(result.status==='idle')return empty('Open Reminders to load the read-only view.');
  if(result.status==='loading')return empty('Loading reminders…');
  const items=result.reminders?.items;
  const aggregate=result.reminders?.aggregate;
  const stale=items?.status==='stale'||(items?.status==='ready'&&Number.isFinite(items.expiresAt)&&items.expiresAt<=now)
    ||aggregate?.status==='stale'||(aggregate?.status==='ready'&&Number.isFinite(aggregate.expiresAt)&&aggregate.expiresAt<=now);
  const freshItems=result.status==='ready'&&fresh(items,now)?items as ReadyItems:undefined;
  const freshAggregate=result.status==='ready'&&fresh(aggregate,now)?aggregate as ReadyAggregate:undefined;
  const nextExpiry=Math.min(freshItems?.expiresAt??Infinity,freshAggregate?.expiresAt??Infinity);
  if(freshItems)return {items:freshItems,nextExpiry,readOnly:true,
    observedDay:freshItems.observedDay,observedTimeZone:freshItems.timeZone,
    scopeNote:freshItems.tree?'Selected lists · Coverage unverified':'Selected lists · Structure and coverage unverified'};
  if(freshAggregate)return {aggregate:freshAggregate,nextExpiry,readOnly:true,
    observedDay:freshAggregate.observedDay,observedTimeZone:freshAggregate.timeZone,
    message:stale?'Reminder list snapshot expired.':'Reminder list unavailable.',
    scopeNote:'Selected lists · Snapshot-day aggregate only · Coverage unverified'};
  return empty(stale?'Reminders snapshot expired.':'Reminders unavailable.');
}
