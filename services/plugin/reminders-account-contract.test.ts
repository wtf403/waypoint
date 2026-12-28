import {test,expect} from 'bun:test';
import {decodeAccountCatalog,decodeAccountCurrentList,decodePrivateAccountCatalogResult,decodePrivateAccountCurrentListResult,deployedAccountRemindersAccess} from './web/apps-sdk-ui/src/reminders-account-contract';
import {connectHost} from './web/apps-sdk-ui/src/host';
import type {Result} from './web/apps-sdk-ui/src/contracts';
const list='list-'+'a'.repeat(64), other='list-'+'b'.repeat(64),task='task-'+'a'.repeat(64);
const catalog={schemaVersion:3,status:'ready',kind:'owner-private-reminders-catalog',coverage:'unknown',expiresInMs:60000,lists:[{listAlias:list,title:'Fiction A'},{listAlias:other,title:'Fiction A'}]};
const node={id:task,list_id:list,title:'Fiction reminder',due_date:'2026-12-26',completed:false,completed_at:null,parent_id:null,recurrence:{kind:'linked-rule',frequency:'daily',interval:1},due_source:'provider-record',completion_source:'provider-record-only'};
const detail={schemaVersion:3,status:'ready',kind:'owner-private-reminders-current-list',listAlias:list,title:'Fiction A',expiresInMs:60000,timeZone:'UTC',day:'2026-12-26',currentRecords:{schema_version:2,status:'ready',observation:'current-provider-records',coverage:'unknown',occurrence_coverage:'unknown',items:[node]}};
test('deployed account access remains off; exact returned list identity, no counts inferred',()=>{expect(deployedAccountRemindersAccess()).toBe('off');const c=decodeAccountCatalog(catalog,performance.now())!;expect(c.lists.length).toBe(2);expect(c.lists[0].key!==c.lists[1].key).toBe(true);expect(decodeAccountCatalog({...catalog,coverage:'complete'},performance.now())).toBeNull();expect(decodeAccountCatalog({...catalog,lists:[catalog.lists[0],catalog.lists[0]]},performance.now())).toBeNull();expect(decodeAccountCatalog({...catalog,expiresInMs:0},performance.now())).toBeNull()});
test('current recurrence display is observed due day only; not inferred history',()=>{const l=decodeAccountCurrentList(detail,performance.now(),list)!;expect(l.nodes[0].group).toBe('today');expect(l.nodes[0].repeatLabel).toBe('Repeats every day');expect(l.nodes[0].done).toBe(false);expect(decodeAccountCurrentList(detail,performance.now(),other)).toBeNull();expect(decodeAccountCurrentList({...detail,currentRecords:{...detail.currentRecords,occurrence_coverage:'complete'}},performance.now(),list)).toBeNull()});
test('strict duplicate history fields, foreign records, cycle, stale, or bad dates fail closed',()=>{for(const n of [{...node,list_id:other},{...node,parent_id:task},{...node,due_date:'2026-02-31'},{...node,streak_days:3},{...node,completed_at:'2026-12-26T09:00:00Z'},{...node,recurrence:{kind:'linked-rule',frequency:'weird',interval:1}}])expect(decodeAccountCurrentList({...detail,currentRecords:{...detail.currentRecords,items:[n]}},performance.now(),list)).toBeNull();expect(decodeAccountCurrentList({...detail,expiresInMs:1},performance.now()-1000,list)).toBeNull()});

const privateReply=(wire:unknown)=>({content:[],structuredContent:{status:'ready'},_meta:{remindersAccountV3:wire}});
test('private MCP result accepts only exact app metadata; no model-visible titles, aliases or counts',()=>{
 const wrapped=privateReply(catalog),selected=privateReply(detail);
 expect(decodePrivateAccountCatalogResult(wrapped,performance.now())?.lists[1].key).toBe(other);
 expect(decodePrivateAccountCatalogResult({...wrapped,isError:false},performance.now())?.lists).toHaveLength(2);
 expect(decodePrivateAccountCatalogResult({...wrapped,isError:false,resultType:'complete'},performance.now())?.lists).toHaveLength(2);
 expect(decodePrivateAccountCurrentListResult(selected,performance.now(),list)?.nodes[0].title).toBe('Fiction reminder');
 expect(decodePrivateAccountCurrentListResult(selected,performance.now(),other)).toBeNull();
 for(const bad of [catalog,{structuredContent:catalog}, {...wrapped,structuredContent:catalog}, {...wrapped,structuredContent:{status:'ready',count:2}},
  {...wrapped,content:[{type:'text',text:'Fiction A'}]}, {...wrapped,isError:true},{...wrapped,isError:null},{...wrapped,resultType:'partial'},{...wrapped,resultType:null},{...wrapped,extra:1},
  {...wrapped,_meta:{remindersAccountV3:catalog,other:catalog}}, {...wrapped,_meta:{other:catalog}},
  {content:[],structuredContent:{status:'unavailable'}}, privateReply({...catalog,coverage:'complete'})])
  expect(decodePrivateAccountCatalogResult(bad,performance.now())).toBeNull();
 expect(decodePrivateAccountCurrentListResult({structuredContent:detail},performance.now(),list)).toBeNull();
 expect(decodePrivateAccountCurrentListResult(privateReply({...detail,expiresInMs:1}),performance.now()-1000,list)).toBeNull();
});
function bridgeFixture(access?:'off'|'read'){
 const oldWindow=Object.getOwnPropertyDescriptor(globalThis,'window'),oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document');
 const messages:any[]=[],results:Result[]=[];const listeners=new Map<string,(e:any)=>void>(),docListeners=new Map<string,()=>void>();
 const parent={postMessage:(m:any)=>messages.push(m)},doc={visibilityState:'visible',addEventListener:(k:string,fn:()=>void)=>docListeners.set(k,fn),removeEventListener:(k:string)=>docListeners.delete(k)};
 const w={parent,addEventListener:(k:string,fn:(e:any)=>void)=>listeners.set(k,fn),removeEventListener:(k:string)=>listeners.delete(k),setTimeout:globalThis.setTimeout,clearTimeout:globalThis.clearTimeout};
 Object.defineProperty(globalThis,'window',{value:w,configurable:true});Object.defineProperty(globalThis,'document',{value:doc,configurable:true});
 const bridge=connectHost(r=>results.push(r),()=>{},undefined,undefined,undefined,access);
 const receive=(m:any,origin='https://fixture.example',source:any=parent)=>listeners.get('message')?.({source,origin,data:{jsonrpc:'2.0',...m}});
 const ack=()=>receive({id:1,result:{protocolVersion:'2026-01-26'}}),last=()=>messages.at(-1)!;
 const finish=(result:unknown)=>receive({id:last().id,result});
 const close=()=>{bridge.dispose();if(oldWindow)Object.defineProperty(globalThis,'window',oldWindow);else Reflect.deleteProperty(globalThis,'window');if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else Reflect.deleteProperty(globalThis,'document')};
 return {bridge,messages,results,receive,ack,last,finish,close,hidden:()=>{doc.visibilityState='hidden';docListeners.get('visibilitychange')?.()}};
}
test('shipping V3 access remains OFF; selected legacy Reminders route is unchanged',async()=>{
 const f=bridgeFixture();try{f.ack();expect(f.messages.filter(m=>m.method==='tools/call')).toHaveLength(0);f.bridge.load('tasks');expect(f.last().params).toEqual({name:'life_os.read',arguments:{view:'tasks'}});
 const n=f.messages.length;expect(await f.bridge.readAccountList(list)).toBeNull();expect(f.messages).toHaveLength(n);
 }finally{f.close()}
});
test('future explicit account mode uses private envelope and only the returned selected list, rejecting leaked duplicate rows',async()=>{
 const f=bridgeFixture('read');try{f.ack();expect(f.messages.filter(m=>m.method==='tools/call')).toHaveLength(0);expect(await f.bridge.readAccountList(list)).toBeNull();f.bridge.load('tasks');expect(f.last().params).toEqual({name:'reminders.account_catalog',arguments:{}});
 f.finish({structuredContent:catalog});expect(f.results.at(-1)?.status).toBe('unavailable');expect(await f.bridge.readAccountList(list)).toBeNull();
 f.bridge.load('tasks');const id=f.last().id;f.receive({id,result:privateReply(catalog)},'https://wrong.example');expect(f.results.at(-1)?.status).toBe('loading');
 f.receive({id,result:privateReply(catalog)});expect(f.results.at(-1)?.accountReminders?.lists).toHaveLength(2);
 const n=f.messages.length;expect(await f.bridge.readAccountList('list-'+'c'.repeat(64))).toBeNull();expect(f.messages).toHaveLength(n);
 let pending=f.bridge.readAccountList(list);expect(f.last().params).toEqual({name:'reminders.account_current_list',arguments:{list_alias:list}});f.finish({structuredContent:detail});expect(await pending).toBeNull();
 pending=f.bridge.readAccountList(other);f.finish(privateReply(detail));expect(await pending).toBeNull();
 pending=f.bridge.readAccountList(list);f.finish(privateReply(detail));expect((await pending)?.nodes[0].title).toBe('Fiction reminder');
 }finally{f.close()}
});
test('private selected-list result is discarded on hidden/view change/teardown and cannot be replayed',async()=>{
 for(const exit of ['hidden','view','teardown'] as const){const f=bridgeFixture('read');try{f.ack();f.bridge.load('tasks');f.finish(privateReply(catalog));const pending=f.bridge.readAccountList(list),id=f.last().id;
 if(exit==='hidden')f.hidden();else if(exit==='view')f.bridge.load('goals');else f.receive({id:44,method:'ui/resource-teardown'});
 expect(await pending).toBeNull();f.receive({id,result:privateReply(detail)});expect(await f.bridge.readAccountList(list)).toBeNull();
 }finally{f.close()}}
});
