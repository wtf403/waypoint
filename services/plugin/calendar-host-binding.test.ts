import {test,expect} from 'bun:test';
import {connectHost} from './web/apps-sdk-ui/src/host';
import {deployedCalendarAccess,type CalendarAccess} from './web/apps-sdk-ui/src/calendar-contract';
import type {Result} from './web/apps-sdk-ui/src/contracts';
const sample={status:'ready',schemaVersion:1,view:'calendar',day:'2027-03-08',timeZone:'UTC',data:{truncated:false,items:[{id:1,kind:'event',recurrenceId:null,key:JSON.stringify(['event',1,null]),title:'Fictional reading',allDay:true,start:'2027-03-09',end:'2027-03-10',startHome:'2027-03-09',endHome:'2027-03-10'}]}};
function fixture(access?:CalendarAccess){
 const priorWindow=Object.getOwnPropertyDescriptor(globalThis,'window'),priorDoc=Object.getOwnPropertyDescriptor(globalThis,'document');
 const messages:any[]=[];const results:Result[]=[];const listeners=new Map<string,(m:any)=>void>();const docListeners=new Map<string,()=>void>();
 const parent={postMessage:(value:any,origin:string)=>messages.push({value,origin})};
 const doc={visibilityState:'visible',addEventListener:(key:string,handler:()=>void)=>docListeners.set(key,handler),removeEventListener:(key:string)=>docListeners.delete(key)};
 const win={parent,addEventListener:(key:string,handler:(m:any)=>void)=>listeners.set(key,handler),removeEventListener:(key:string)=>listeners.delete(key),setTimeout:globalThis.setTimeout,clearTimeout:globalThis.clearTimeout};
 Object.defineProperty(globalThis,'window',{value:win,configurable:true});
 Object.defineProperty(globalThis,'document',{value:doc,configurable:true});
 const bridge=connectHost(r=>results.push(r),()=>{},undefined,undefined,access);
 const receive=(data:any,origin='https://fixture.example',source:any=parent)=>listeners.get('message')?.({source,origin,data:{jsonrpc:'2.0',...data}});
 const ack=()=>receive({id:1,result:{protocolVersion:'2026-01-26'}});
 const last=()=>messages.at(-1)!.value;
 const reply=(id:number,structuredContent:any,origin?:string)=>receive({id,result:{structuredContent}},origin);
 const close=()=>{bridge.dispose();if(priorWindow)Object.defineProperty(globalThis,'window',priorWindow);else Reflect.deleteProperty(globalThis,'window');if(priorDoc)Object.defineProperty(globalThis,'document',priorDoc);else Reflect.deleteProperty(globalThis,'document')};
 return {bridge,messages,results,last,reply,ack,close,receive,hide:()=>{doc.visibilityState='hidden';docListeners.get('visibilitychange')?.()},callCount:()=>messages.filter(x=>x.value.method==='tools/call').length};
}
test('shipping default stays passive; no calls on initialization or tab selection',()=>{
 const f=fixture();try{expect(deployedCalendarAccess()).toBe('off');f.ack();f.bridge.load('calendar');expect(f.results.at(-1)?.status).toBe('disconnected');expect(f.callCount()).toBe(0)}finally{f.close()}
});
test('future read mode requests exact existing read only on selection; bounded result retained',()=>{
 const f=fixture('read');try{f.ack();expect(f.callCount()).toBe(0);f.bridge.load('calendar');expect(f.callCount()).toBe(1);expect(f.last().params).toEqual({name:'life_os.read',arguments:{view:'calendar'}});f.bridge.load('calendar');expect(f.callCount()).toBe(1);
 f.reply(f.last().id,sample);expect(f.results.at(-1)?.calendar?.items[0]?.title).toBe('Fictional reading');expect(f.callCount()).toBe(1)}finally{f.close()}
});
test('future UI gate cannot fake grant or data: disconnected/unavailable stay disconnected/unavailable',()=>{
 const f=fixture('read');try{f.ack();f.bridge.load('calendar');f.reply(f.last().id,{status:'disconnected',view:'calendar'});expect(f.results.at(-1)?.status).toBe('disconnected');
 f.bridge.load('calendar');f.reply(f.last().id,{status:'unavailable',view:'calendar'});expect(f.results.at(-1)?.status).toBe('unavailable');
 f.bridge.load('calendar');f.reply(f.last().id,{...sample,data:{...sample.data,items:[{...sample.data.items[0],start:'not-a-date'}]}});expect(f.results.at(-1)?.status).toBe('unavailable');expect(f.results.at(-1)?.calendar).toBeUndefined()}finally{f.close()}
});
test('wrong origin, tab switch and hidden late replies cannot restore prior event data',()=>{
 const f=fixture('read');try{f.ack();f.bridge.load('calendar');const id=f.last().id;
 f.reply(id,sample,'https://wrong.example');expect(f.results.at(-1)?.status).toBe('loading');
 f.bridge.load('goals');f.reply(id,sample);expect(f.results.at(-1)?.calendar).toBeUndefined();
 f.bridge.load('calendar');const hiddenId=f.last().id;f.hide();f.reply(hiddenId,sample);expect(f.results.at(-1)?.status).toBe('idle');expect(f.results.at(-1)?.calendar).toBeUndefined();
 const count=f.callCount();f.bridge.load('calendar');expect(f.callCount()).toBe(count);
 }finally{f.close()}
});
