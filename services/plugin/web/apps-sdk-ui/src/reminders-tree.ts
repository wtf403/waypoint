// Optional read-only graph: locally verified typed selected-list aliases, not a
// guarantee of account completeness, recurrence, schedule or historical coverage.
export type ReminderGroup = 'overdue'|'today'|'upcoming'|'undated';
export type LegacyReminder = {title:string;listTitle:string;dueDate:string|null;group:ReminderGroup};
export type ReminderNode = {key:string;parentKey:string|null;title:string;dueDate:string|null;group:ReminderGroup;done:boolean};
export type ReminderList = {key:string;title:string;nodes:ReminderNode[]};
export type ReminderTree = {schemaVersion:1;kind:'verified-selected-list-graph';lists:ReminderList[]};

const obj=(x:unknown):x is Record<string,unknown>=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const exact=(x:unknown,keys:string[]):x is Record<string,unknown>=>obj(x)&&Object.keys(x).length===keys.length&&keys.every(key=>Object.hasOwn(x,key));
const title=(x:unknown):x is string=>typeof x==='string'&&x.length>0&&x.length<=256&&!/[\u0000-\u001f\u007f]/.test(x);
const key=(x:unknown,prefix:'list'|'task'):x is string=>typeof x==='string'&&new RegExp('^'+prefix+'-[0-9a-f]{64}$').test(x);
const date=(x:unknown):x is string=>{
  if(typeof x!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(x))return false;
  const d=new Date(x+'T00:00:00Z');
  return Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===x;
};
const group=(x:unknown):x is ReminderGroup=>x==='overdue'||x==='today'||x==='upcoming'||x==='undated';
const rowKey=(x:LegacyReminder)=>JSON.stringify([x.title,x.listTitle,x.dueDate,x.group]);

export function decodeReminderTree(value:unknown,legacy:LegacyReminder[],truncated:boolean):ReminderTree|undefined{
  if(!exact(value,['schemaVersion','kind','lists'])||value.schemaVersion!==1||value.kind!=='verified-selected-list-graph'
    ||!Array.isArray(value.lists)||!value.lists.length||value.lists.length>30)return;
  const lists:ReminderList[]=[];
  const listKeys=new Set<string>(),taskKeys=new Set<string>();
  const open=new Map<string,number>();let total=0,openCount=0;
  for(const row of value.lists){
    if(!exact(row,['key','title','nodes'])||!key(row.key,'list')||listKeys.has(row.key)||!title(row.title)
      ||!Array.isArray(row.nodes)||row.nodes.length>120)return;
    listKeys.add(row.key);
    const nodes:ReminderNode[]=[];
    const nodeMap=new Map<string,ReminderNode>();
    for(const raw of row.nodes){
      if(!exact(raw,['key','parentKey','title','dueDate','group','done'])||!key(raw.key,'task')||taskKeys.has(raw.key)||
        !(raw.parentKey===null||key(raw.parentKey,'task'))||!title(raw.title)||!group(raw.group)||typeof raw.done!=='boolean'||
        (raw.group==='undated'?raw.dueDate!==null:!date(raw.dueDate))||++total>120)return;
      const node:ReminderNode={key:raw.key,parentKey:raw.parentKey as string|null,title:raw.title,dueDate:raw.dueDate as string|null,group:raw.group,done:raw.done};
      taskKeys.add(node.key);nodeMap.set(node.key,node);nodes.push(node);
      if(!node.done){
        const k=rowKey({title:node.title,listTitle:row.title,dueDate:node.dueDate,group:node.group});
        open.set(k,(open.get(k)??0)+1);openCount++;
      }
    }
    // Scope: parent must exist in same selected list. No cycles, orphan promotion,
    // cross-list links, guessed title grouping, or collapsed unsupported depth.
    for(const n of nodes){
      const seen=new Set([n.key]);let parent=n.parentKey,depth=0;
      while(parent!==null){
        if(++depth>8||seen.has(parent))return;
        const p=nodeMap.get(parent);if(!p)return;seen.add(parent);parent=p.parentKey;
      }
    }
    lists.push({key:row.key,title:row.title,nodes});
  }
  // Optional graph cannot contradict the independently validated legacy rows.
  // A truncated flat view is a subset; an untruncated view must match all open nodes.
  if(truncated?(legacy.length!==30||openCount<=30):legacy.length!==openCount)return;
  for(const row of legacy){
    const k=rowKey(row),n=open.get(k)??0;if(n<=0)return;open.set(k,n-1);
  }
  return {schemaVersion:1,kind:'verified-selected-list-graph',lists};
}

// The filter matches only returned current records. Ancestors are retained as
// context but never counted as matching records or used to infer coverage.
export type ReminderFilter = 'open'|'today'|'completed'|'all';
export function filterReminderNodes(nodes:ReminderNode[],filter:ReminderFilter):{visible:ReminderNode[];matched:Set<string>}{
  const byKey=new Map(nodes.map(n=>[n.key,n])),keep=new Set<string>(),matched=new Set<string>();
  for(const row of nodes){
    if(filter==='open'&&row.done||filter==='today'&&(row.done||row.group!=='today')||filter==='completed'&&!row.done)continue;
    matched.add(row.key);
    let next:ReminderNode|undefined=row;
    while(next&&!keep.has(next.key)){keep.add(next.key);next=next.parentKey===null?undefined:byKey.get(next.parentKey);}
  }
  return {visible:nodes.filter(node=>keep.has(node.key)),matched};
}

// Existing callers keep the same selection behavior.
export function visibleReminderNodes(nodes:ReminderNode[],includeCompleted:boolean):ReminderNode[]{
  if(includeCompleted)return nodes;
  return filterReminderNodes(nodes,'open').visible;
}
