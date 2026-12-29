import {disconnected,type BrowserHomeAggregate,type Result,type View} from './contracts';
import type {LearningCreateRequest,LearningProposal} from './learning-contract';
import type {PreviewRow} from './memory-selected';
import type {AccountCurrentList} from './reminders-account-contract';
import type {NotebookLearningProjection} from './learning-notebook';
const ROOT='https://waypoint.403.wtf/';
const AGGREGATE_PATH='/owner/home/aggregate';
const MAX_BYTES=128;
const trustedRoot=()=>window.parent===window&&location.href===ROOT;

function decodeAggregate(value:unknown):BrowserHomeAggregate|null{
 if(value===null||typeof value!=='object'||Array.isArray(value))return null;
 const record=value as Record<string,unknown>;
 if(Object.keys(record).length!==3||!['schemaVersion','done','total'].every(key=>Object.hasOwn(record,key)))return null;
 const {schemaVersion,done,total}=record;
 if(schemaVersion!==1||typeof done!=='number'||typeof total!=='number'||
    !Number.isSafeInteger(done)||!Number.isSafeInteger(total)||done<0||total<done||total>4096)return null;
 return {done,total};
}

async function readAggregate(signal:AbortSignal):Promise<BrowserHomeAggregate|null>{
 const response=await fetch(AGGREGATE_PATH,{
  method:'GET',mode:'same-origin',credentials:'same-origin',redirect:'error',cache:'no-store',signal,
  headers:{accept:'application/json'},
 });
 if(response.status!==200||response.headers.get('content-type')?.split(';',1)[0]?.trim()!=='application/json'||!response.body){
  await response.body?.cancel();
  return null;
 }
 const reader=response.body.getReader();
 const bytes=new Uint8Array(MAX_BYTES);
 let size=0;
 try{
  for(;;){
   const {done,value}=await reader.read();
   if(done)break;
   if(value.length>MAX_BYTES-size){await reader.cancel();return null;}
   bytes.set(value,size);
   size+=value.length;
  }
 }finally{reader.releaseLock();}
 return decodeAggregate(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,size))));
}

export function connectHost(update:(result:Result)=>void,setReady:(ready:boolean)=>void){
 const trusted=trustedRoot();
 let disposed=false,closed=false;
 let view:View|undefined;
 let pending:AbortController|undefined;
 const cancel=()=>{pending?.abort();pending=undefined;};
 const visible=()=>document.visibilityState==='visible';
 const hidden=()=>{
  if(visible()||disposed||closed)return;
  cancel();
  update(view==='today'?{status:'idle',browserHome:{state:'paused'}}:{status:'idle',message:'Dashboard paused.'});
 };
 const pagehide=()=>{if(!disposed){closed=true;cancel();update({status:'closed'});setReady(false)}};
 const restore=(event:PageTransitionEvent)=>{if(event.persisted)location.reload()};
 if(trusted){setReady(true);document.addEventListener('visibilitychange',hidden);window.addEventListener('pagehide',pagehide);window.addEventListener('pageshow',restore)}
 function load(next:View){
  cancel();
  if(disposed||closed)return;
  view=next;
  if(next!=='today'||!trusted||!trustedRoot()){update(disconnected(next));return;}
  if(!visible()){update({status:'idle',browserHome:{state:'paused'}});return;}
  const request=new AbortController();
  pending=request;
  const current=()=>pending===request&&!disposed&&!closed&&visible()&&trustedRoot();
  update({status:'loading',browserHome:{state:'loading'}});
  const unavailable=()=>{if(current())update({status:'unavailable',browserHome:{state:'unavailable'}})};
  void readAggregate(AbortSignal.any([request.signal,AbortSignal.timeout(5000)])).then(aggregate=>{
   if(!current())return;
   if(aggregate)update({status:'ready',browserHome:{state:'ready',aggregate}});
   else unavailable();
  }).catch(unavailable).finally(()=>{if(pending===request)pending=undefined;});
 }
 return {
  load,
  loadInitialHome(){load('today')},
  readMemoryPreviews(_ids:readonly string[]):Promise<readonly PreviewRow[]|null>{return Promise.resolve(null)},
  readAccountList(_key:string):Promise<AccountCurrentList|null>{return Promise.resolve(null)},
  readNotebookSelected():Promise<NotebookLearningProjection>{return Promise.resolve({status:'disconnected'})},
  prepareLearning(_request:LearningCreateRequest):Promise<LearningProposal>{return Promise.resolve({status:'unavailable'})},
  canOpenAppleReminders(){return false},openAppleReminders(){return Promise.resolve(false)},
  openLearningConfirmation(_requestId:string,_url:string){return Promise.resolve(false)},
  dispose(){disposed=true;cancel();document.removeEventListener('visibilitychange',hidden);window.removeEventListener('pagehide',pagehide);window.removeEventListener('pageshow',restore)}
 }
}
