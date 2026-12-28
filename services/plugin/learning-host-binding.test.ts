import {test,expect} from 'bun:test';
import {connectHost} from './web/apps-sdk-ui/src/host';
import {decodeLearningSnapshot,decodeLearningProposal,learningConfirmationUrl,validLearningRequest,deployedLearningAccess,
  type LearningCreateRequest,type LearningAccess} from './web/apps-sdk-ui/src/learning-contract';
import type {Result} from './web/apps-sdk-ui/src/contracts';
const sample={schemaVersion:1,status:'ready',observedAt:'2027-03-08T15:00:00Z',expiresInMs:60000,
  folders:[{id:'fixture-folder',title:'Fictional',version:0}],items:[]};
const proposalUrl='https://waypoint.403.wtf/learning/confirm/'+'A'.repeat(32);
const request:LearningCreateRequest={requestId:'0123456789abcdef'.repeat(2),action:'create_item',
  payload:{folderId:'fixture-folder',title:'Fictional course',url:'https://example.com/course',kind:'course'}};

function fixture(access?:LearningAccess,notebookEnabled?:boolean){
 const oldWindow=Object.getOwnPropertyDescriptor(globalThis,'window');
 const oldDocument=Object.getOwnPropertyDescriptor(globalThis,'document');
 const messages:any[]=[];const results:Result[]=[];const ready:boolean[]=[];
 const listeners=new Map<string,(m:any)=>void>();const docListeners=new Map<string,()=>void>();
 const parent={postMessage:(value:any,origin:string)=>messages.push({value,origin})};
 const fakeDoc={visibilityState:'visible',addEventListener:(key:string,handler:()=>void)=>docListeners.set(key,handler),removeEventListener:(key:string)=>docListeners.delete(key)};
 const w={parent,addEventListener:(key:string,handler:(m:any)=>void)=>listeners.set(key,handler),removeEventListener:(key:string)=>listeners.delete(key),setTimeout:globalThis.setTimeout,clearTimeout:globalThis.clearTimeout};
 Object.defineProperty(globalThis,'window',{value:w,configurable:true});
 Object.defineProperty(globalThis,'document',{value:fakeDoc,configurable:true});
 const bridge=connectHost(r=>results.push(r),v=>ready.push(v),access,undefined,undefined,'off',notebookEnabled);
 const receive=(data:any,origin='https://fixture.example',source:any=parent)=>listeners.get('message')?.({source,origin,data:{jsonrpc:'2.0',...data}});
 const ack=()=>receive({id:1,result:{protocolVersion:'2026-01-26'}});
 const last=()=>messages.at(-1)!.value;
 const complete=(structuredContent:any)=>receive({id:last().id,result:{structuredContent}});
 const close=()=>{bridge.dispose();if(oldWindow)Object.defineProperty(globalThis,'window',oldWindow);else Reflect.deleteProperty(globalThis,'window');if(oldDocument)Object.defineProperty(globalThis,'document',oldDocument);else Reflect.deleteProperty(globalThis,'document')};
 return {bridge,messages,results,ready,receive,ack,last,complete,close,hidden:()=>{fakeDoc.visibilityState='hidden';docListeners.get('visibilitychange')?.()}};
}
test('shipping default sends no Learning read, proposal or external navigation',async()=>{
 const f=fixture();try{
  expect(deployedLearningAccess()).toBe('off');f.ack();const prior=f.messages.length;
  f.bridge.load('learning');expect(f.results.at(-1)?.status).toBe('disconnected');
  expect(await f.bridge.prepareLearning(request)).toEqual({status:'unavailable'});
  expect(await f.bridge.openLearningConfirmation(request.requestId,proposalUrl)).toBe(false);
  expect(f.messages.length).toBe(prior);
 }finally{f.close()}
});
test('future explicit read mode requests only exact live tool, and cannot prepare',async()=>{
 const f=fixture('read');try{
  f.ack();expect(f.messages.filter(m=>m.value.method==='tools/call')).toHaveLength(0);
  f.bridge.load('learning');expect(f.last().params).toEqual({name:'learning.list',arguments:{}});
  f.complete(sample);expect(f.results.at(-1)?.learning?.folders[0].id).toBe('fixture-folder');
  expect(await f.bridge.prepareLearning(request)).toEqual({status:'unavailable'});
 }finally{f.close()}
});
test('future proposal is exact app-only, explicit URL opening only, exact retry and receipt',async()=>{
 const f=fixture('prepare');try{
  f.ack();expect(await f.bridge.prepareLearning(request)).toEqual({status:'unavailable'});
  f.bridge.load('learning');f.complete(sample);
  const pending=f.bridge.prepareLearning(request);
  expect(f.last().params).toEqual({name:'learning.prepare_create',arguments:request});
  const count=f.messages.length;
  expect(await f.bridge.prepareLearning(request)).toEqual({status:'unavailable'});
  f.complete({status:'confirmation_required',confirmationUrl:proposalUrl,expiresInMs:60000});
  expect((await pending).status).toBe('confirmation_required');
  expect(f.messages.length).toBe(count);
  expect(await f.bridge.openLearningConfirmation(request.requestId,proposalUrl+'?x=1')).toBe(false);
  expect(await f.bridge.openLearningConfirmation('other',proposalUrl)).toBe(false);
  const open=f.bridge.openLearningConfirmation(request.requestId,proposalUrl);
  expect(f.last()).toMatchObject({method:'ui/open-link',params:{url:proposalUrl}});
  f.receive({id:f.last().id,result:{}});expect(await open).toBe(true);
  // Only an explicit subsequent same-request action gets a prior receipt.
  const retry=f.bridge.prepareLearning(request);expect(f.last().params.arguments).toEqual(request);
  f.complete({status:'already_committed',receipt:{status:'created',resourceType:'item',resourceId:'fictional-item',version:0}});
  expect((await retry).status).toBe('already_committed');
  expect(f.results.at(-1)?.learning?.items).toEqual([]); // never fake a saved read
 }finally{f.close()}
});
test('wrong origin and hidden teardown fail closed; late proposal ignored',async()=>{
 const f=fixture('prepare');try{
  f.ack();f.bridge.load('learning');f.complete(sample);
  const pending=f.bridge.prepareLearning(request);const id=f.last().id;
  f.receive({id,result:{structuredContent:{status:'confirmation_required',confirmationUrl:proposalUrl,expiresInMs:60000}}},'https://wrong.example');
  f.hidden();expect(await pending).toEqual({status:'unavailable'});
  f.receive({id,result:{structuredContent:{status:'confirmation_required',confirmationUrl:proposalUrl,expiresInMs:60000}}});
  expect(await f.bridge.openLearningConfirmation(request.requestId,proposalUrl)).toBe(false);
  expect(await f.bridge.prepareLearning(request)).toEqual({status:'unavailable'});
 }finally{f.close()}
});
test('request and response contracts reject wrong owner folder, types, links, forged save',()=>{
 const snapshot=decodeLearningSnapshot(sample,performance.now())!;
 expect(validLearningRequest(request,snapshot)).toBe(true);
 for(const p of [{...request,payload:{...request.payload,folderId:'unselected'}},
                 {...request,payload:{...request.payload,title:null}}, {...request,payload:{...request.payload,url:null}},
                 {...request,payload:{...request.payload,url:'https://example.com/?token=fixture'}},
                 {...request,action:'delete_folder'}])expect(validLearningRequest(p,snapshot)).toBe(false);
 for(const url of [proposalUrl+'#fragment',proposalUrl+'?token=x',proposalUrl.replace('waypoint.403.wtf','example.com'),proposalUrl.replace('https:','http:')])
   expect(learningConfirmationUrl(url)).toBe(false);
 for(const reply of [{status:'created',receipt:{}},{status:'confirmation_required',confirmationUrl:proposalUrl,expiresInMs:240001},
                     {status:'already_committed',receipt:{status:'created',resourceType:'folder',resourceId:'fixture',version:0}}])
    expect(decodeLearningProposal(reply,0,'create_item')).toEqual({status:'unavailable'});
 expect(decodeLearningSnapshot({...sample,folders:[{id:'folder',title:null,version:0}]},0)).toBeNull();
});

const noteRow={id:'a'.repeat(64),kind:'notebook',provider:'gemini-notebook',title:'Fictional private notebook',createdAt:null,
 sourceCount:1,sourceCountTruncated:true,openUrl:null,thumbnailKind:'notebook-placeholder'};
const noteWire={schemaVersion:1,kind:'waypoint.notebook.learning',status:'ready',observedAt:'2027-01-01T00:30:00.000Z',expiresInMs:10000,courses:[noteRow]};
const privateNote={content:[],structuredContent:{status:'ready',count:1},_meta:{notebookLearningV1:noteWire}};
test('Notebook shipping gate OFF has no request even when the local Learning view is deliberately opened',async()=>{
 const f=fixture();try{f.ack();const before=f.messages.length;f.bridge.load('learning');
  expect(await f.bridge.readNotebookSelected()).toEqual({status:'disconnected'});expect(f.messages.length).toBe(before);
 }finally{f.close()}
});
test('enabled independent Notebook path requests exactly one app-only zero-argument read on explicit action, not mount or folder load',async()=>{
 const f=fixture('off',true);try{
  f.ack();expect(await f.bridge.readNotebookSelected()).toEqual({status:'unavailable'});
  const before=f.messages.length;f.bridge.load('learning');expect(f.messages.length).toBe(before);
  const p=f.bridge.readNotebookSelected();expect(f.last().params).toEqual({name:'notebook.learning.selected',arguments:{}});
  const id=f.last().id;expect(await f.bridge.readNotebookSelected()).toEqual({status:'unavailable'});
  f.receive({id,result:privateNote},'https://wrong.example');
  f.receive({id,result:privateNote});const result=await p;expect(result.status).toBe('ready');
  if(result.status==='ready')expect(result.courses[0].title).toBe(noteRow.title);
  expect(f.results.at(-1)?.learning).toBeUndefined(); // notebook never pollutes local library/tiles.
 }finally{f.close()}
});
test('Notebook public rows or wrong counts fail closed, hidden/navigate/context reset cancel late responses',async()=>{
 for(const mode of ['bad-public','navigate','hidden','context'] as const){
  const f=fixture('off',true);try{f.ack();f.bridge.load('learning');const p=f.bridge.readNotebookSelected();const id=f.last().id;
   if(mode==='bad-public')f.receive({id,result:{content:[],structuredContent:noteWire}});
   else if(mode==='navigate')f.bridge.load('goals');
   else if(mode==='hidden')f.hidden();
   else f.receive({method:'ui/notifications/host-context-changed',params:{}});
   expect(await p).toEqual({status:'unavailable'});
   f.receive({id,result:privateNote}); // late/invalid result never updates local Result.
   expect(f.results.at(-1)?.learning).toBeUndefined();
  }finally{f.close()}
 }
});
