import {test,expect} from 'bun:test';
import {connectHost} from '../src/host';
import type {Result} from '../src/contracts';

test('resource-scoped JSON-RPC initialization and call IDs reject stale host replies across remount',()=>{
 const messages:any[]=[];const results:Result[]=[];const parent={postMessage:(m:any)=>messages.push(m)};
 const win:any=new EventTarget(),doc:any=new EventTarget();doc.visibilityState='visible';win.parent=parent;
 let next=0;const timers=new Map<number,()=>void>();win.setTimeout=(cb:()=>void)=>{timers.set(++next,cb);return next};win.clearTimeout=(n:number)=>timers.delete(n);
 const windowBefore=Object.getOwnPropertyDescriptor(globalThis,'window'),documentBefore=Object.getOwnPropertyDescriptor(globalThis,'document');
 const restore=(name:'window'|'document',descriptor:PropertyDescriptor|undefined)=>{if(descriptor)Object.defineProperty(globalThis,name,descriptor);else Reflect.deleteProperty(globalThis,name)};
 Object.defineProperty(globalThis,'window',{value:win,configurable:true});Object.defineProperty(globalThis,'document',{value:doc,configurable:true});
 const receive=(data:any,source:any=parent,origin='https://fixture-host.invalid')=>{const e=new Event('message');Object.defineProperties(e,{source:{value:source},origin:{value:origin},data:{value:{jsonrpc:'2.0',...data}}});win.dispatchEvent(e)};
 const last=(method:string)=>messages.filter(m=>m.method===method).at(-1)!;
 const meta={state:'ready',schemaVersion:2,items:[{id:'00000000-0000-4000-8000-000000000001'}],expiresInMs:5000};
 try{
   let active=false;
   const a=connectHost(r=>results.push(r),ready=>active=ready);
   const oldInit=last('ui/initialize');expect(oldInit.id).toMatch(/^wp-[a-f0-9]{32}-1$/);
   receive({id:oldInit.id,result:{protocolVersion:'fixture'}});
   expect(active).toBe(true);
   a.load('memory');const oldCall=last('tools/call');expect(oldCall.id).toMatch(/^wp-[a-f0-9]{32}-2$/);
   // Explicit teardown; old resource disposed, no responses applied afterward.
   receive({id:'fixture-teardown',method:'ui/resource-teardown'});const afterTeardown=results.length;
   receive({id:oldCall.id,result:{structuredContent:meta}});expect(results.length).toBe(afterTeardown);a.dispose();

   active=false;
   const b=connectHost(r=>results.push(r),ready=>active=ready);
   const newInit=last('ui/initialize');expect(newInit.id).not.toBe(oldInit.id);
   // A stale old host initialization cannot mark this new resource ready.
   receive({id:oldInit.id,result:{protocolVersion:'fixture'}});expect(active).toBe(false);
   receive({id:newInit.id,result:{protocolVersion:'fixture'}});expect(active).toBe(true);
   b.load('memory');const newCall=last('tools/call');
   expect(newCall.id).not.toBe(oldCall.id);
   // Trusted fake host accidentally forwards the old resource's response.
   // It is ignored even with the right source/origin and otherwise valid DTO.
   receive({id:oldCall.id,result:{structuredContent:meta}});expect(results.at(-1)?.status).toBe('loading');
   receive({id:newCall.id,result:{structuredContent:meta}},{});expect(results.at(-1)?.status).toBe('loading');
   receive({id:newCall.id,result:{structuredContent:meta}},parent,'https://other.invalid');expect(results.at(-1)?.status).toBe('loading');
   receive({id:newCall.id,result:{structuredContent:{state:'disconnected'}}});expect(results.at(-1)?.status).toBe('disconnected');
   b.dispose();
 }finally{restore('window',windowBefore);restore('document',documentBefore)}
});

test('missing Web Crypto fails closed without a predictable request ID or remote call',()=>{
 const before=Object.getOwnPropertyDescriptor(globalThis,'crypto');
 const calls:Result[]=[];let ready=true;
 Object.defineProperty(globalThis,'crypto',{value:undefined,configurable:true});
 try{const bridge=connectHost(r=>calls.push(r),v=>ready=v);bridge.load('calendar');bridge.previewMemory(['ignored']);
   expect(ready).toBe(false);expect(calls).toEqual([{status:'disconnected',message:'Calendar isn’t connected.'}]);bridge.dispose();
 }finally{if(before)Object.defineProperty(globalThis,'crypto',before);else Reflect.deleteProperty(globalThis,'crypto')}
});
