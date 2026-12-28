// Standalone first-party dashboard shell, held fully read-only/disconnected.
// This browser-specific build intentionally contains no API/MCP transport.
// Provider sessions, local-progress read and all writes remain off pending
// distinct owner-approved runtime gates, including local freshness review.
import {disconnected,type Result,type View} from './contracts';
import type {LearningCreateRequest,LearningProposal} from './learning-contract';
import type {PreviewRow} from './memory-selected';
import type {AccountCurrentList} from './reminders-account-contract';
import type {NotebookLearningProjection} from './learning-notebook';
const ORIGIN='https://waypoint.403.wtf';
export function connectHost(update:(result:Result)=>void,setReady:(ready:boolean)=>void){
 const trusted=window.parent===window&&location.origin===ORIGIN&&location.pathname==='/'&&!location.search;
 let disposed=false;
 const hidden=()=>{if(document.visibilityState!=='visible'&&!disposed)update({status:'idle',message:'Dashboard paused.'})};
 const pagehide=()=>{if(!disposed){update({status:'closed'});setReady(false)}};
 const restore=(event:PageTransitionEvent)=>{if(event.persisted)location.reload()};
 if(trusted){setReady(true);document.addEventListener('visibilitychange',hidden);window.addEventListener('pagehide',pagehide);window.addEventListener('pageshow',restore)}
 return {
  load(view:View){if(!disposed)update(disconnected(view))},
  readMemoryPreviews(_ids:readonly string[]):Promise<readonly PreviewRow[]|null>{return Promise.resolve(null)},
  readAccountList(_key:string):Promise<AccountCurrentList|null>{return Promise.resolve(null)},
  readNotebookSelected():Promise<NotebookLearningProjection>{return Promise.resolve({status:'disconnected'})},
  prepareLearning(_request:LearningCreateRequest):Promise<LearningProposal>{return Promise.resolve({status:'unavailable'})},
  canOpenAppleReminders(){return false},openAppleReminders(){return Promise.resolve(false)},
  openLearningConfirmation(_requestId:string,_url:string){return Promise.resolve(false)},
  dispose(){disposed=true;document.removeEventListener('visibilitychange',hidden);window.removeEventListener('pagehide',pagehide);window.removeEventListener('pageshow',restore)}
 }
}
