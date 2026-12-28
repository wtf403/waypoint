import {applyHostTheme} from './appearance';
import {deployedAccountRemindersAccess,accountListAlias,decodePrivateAccountCatalogResult,decodePrivateAccountCurrentListResult,type AccountCatalog,type AccountCurrentList,type AccountRemindersAccess} from './reminders-account-contract';
import {decode,disconnected,type View,type Result} from './contracts';
import {deployedCalendarAccess,type CalendarAccess} from './calendar-contract';
import {LEARNING_ACCESS,validLearningRequest,decodeLearningProposal,learningConfirmationUrl,type LearningAccess,type LearningCreateRequest,type LearningProposal,type LearningSnapshot} from './learning-contract';
import {NOTEBOOK_LEARNING_ENABLED,decodePrivateNotebookResult,type NotebookLearningProjection} from './learning-notebook';
import {MEMORY_PREVIEWS_ENABLED,validSelection,decodePrivateRows,type PreviewRow} from './memory-selected';
// Vite production app excludes parked provider transports; source tests and
// explicitly separate web-review builds retain them, still subject to default-off access.
const reviewProviderUI=import.meta.env.WAYPOINT_OPTIONAL_UI!=='off';


export function connectHost(update:(result:Result)=>void,setReady:(ready:boolean)=>void,learningAccess:LearningAccess=LEARNING_ACCESS,memoryEnabled:boolean=MEMORY_PREVIEWS_ENABLED,calendarAccess:CalendarAccess=deployedCalendarAccess(),accountAccess:AccountRemindersAccess=deployedAccountRemindersAccess(),notebookEnabled:boolean=NOTEBOOK_LEARNING_ENABLED){
 let host:string|null=null,origin='*',active=false,disposed=false,next=10,view:View|null=null;
 let pending:{id:number;view:View;startedAt:number}|null=null,timer:number|undefined;
 let memoryIds:readonly string[]|undefined,memoryDeadline=0,memTimer:number|undefined;
 let memPending:{id:number;ids:readonly string[];finish:(rows:readonly PreviewRow[]|null)=>void}|null=null;
 const clearMemory=()=>{memoryIds=undefined;memoryDeadline=0;window.clearTimeout(memTimer);const p=memPending;memPending=null;p?.finish(null)};
 let account:AccountCatalog|null=null,accountTimer:number|undefined;
 let accountPending:{id:number;alias:string;startedAt:number;finish:(value:AccountCurrentList|null)=>void}|null=null;
 const clearAccountRead=()=>{window.clearTimeout(accountTimer);accountTimer=undefined;const p=accountPending;accountPending=null;p?.finish(null)};
 const clearAccount=()=>{account=null;clearAccountRead()};
 const canReadAccount=()=>accountAccess==='read'&&!disposed&&active&&view==='tasks'&&document.visibilityState==='visible'&&!!account&&account.expiresAt>performance.now();
 let notebookPending:{id:number;startedAt:number;finish:(reply:NotebookLearningProjection)=>void}|null=null,notebookTimer:number|undefined;
 const clearNotebook=()=>{window.clearTimeout(notebookTimer);const p=notebookPending;notebookPending=null;notebookTimer=undefined;p?.finish({status:'unavailable'})};
 const canReadNotebook=()=>notebookEnabled&&!disposed&&active&&view==='learning'&&document.visibilityState==='visible';
 let learning:LearningSnapshot|undefined;
 let supportsOpenLinks=false;
 let proposal:{requestId:string;reply:Extract<LearningProposal,{status:'confirmation_required'}>}|null=null;
 let writePending:{id:number;request:LearningCreateRequest;startedAt:number;finish:(reply:LearningProposal)=>void}|null=null,writeTimer:number|undefined;
 let openPending:{id:number;source:'learning'|'habits';finish:(ok:boolean)=>void}|null=null,openTimer:number|undefined;
 const send=(m:object)=>window.parent.postMessage({jsonrpc:'2.0',...m},origin);
 const clear=()=>{window.clearTimeout(timer);pending=null;timer=undefined};
 const clearWrite=()=>{window.clearTimeout(writeTimer);const p=writePending;writePending=null;writeTimer=undefined;p?.finish({status:'unavailable'})};
 const clearOpen=()=>{window.clearTimeout(openTimer);const p=openPending;openPending=null;openTimer=undefined;p?.finish(false)};
 const clearLearning=()=>{learning=undefined;proposal=null;clearWrite();clearOpen()};
 const reset=()=>{view=null;clear();clearMemory();clearLearning();if(reviewProviderUI){clearAccount();clearNotebook();}update({status:'idle',message:'Open a tab to load its read-only view.'})};
 const canReadMemory=()=>memoryEnabled&&!disposed&&active&&view==='memory'&&document.visibilityState==='visible'&&performance.now()<memoryDeadline;
 const canPrepare=()=>!disposed&&active&&view==='learning'&&learningAccess==='prepare'&&document.visibilityState==='visible';
 const receive=(e:MessageEvent)=>{
  if(disposed||e.source!==window.parent||!e.data||typeof e.data!=='object'||e.data.jsonrpc!=='2.0'||(host!==null&&e.origin!==host))return;
  const m=e.data;
  if(m.id===1&&host===null&&m.result&&typeof m.result.protocolVersion==='string'){host=e.origin;origin=host==='null'?'*':host;active=true;
   const links=m.result.hostCapabilities?.openLinks;supportsOpenLinks=!!links&&typeof links==='object'&&!Array.isArray(links);applyHostTheme(m.result.hostContext);send({method:'ui/notifications/initialized'});setReady(true);return}
  if(host===null)return;
  if(m.method==='ui/notifications/host-context-changed'){applyHostTheme(m.params);if((memoryEnabled&&view==='memory')||(reviewProviderUI&&(notebookEnabled&&view==='learning'||accountAccess==='read'&&view==='tasks')))reset();return}
  if(reviewProviderUI&&notebookPending&&m.id===notebookPending.id){
    const p=notebookPending;notebookPending=null;window.clearTimeout(notebookTimer);notebookTimer=undefined;
    p.finish(canReadNotebook()&&!m.error?decodePrivateNotebookResult(m.result,p.startedAt):{status:'unavailable'});return;
  }
  if(memPending&&m.id===memPending.id){
    const p=memPending;memPending=null;window.clearTimeout(memTimer);
    p.finish(canReadMemory()&&!m.error?decodePrivateRows(m.result,p.ids):null);return;
  }
  if(writePending&&m.id===writePending.id){
    const p=writePending;writePending=null;window.clearTimeout(writeTimer);writeTimer=undefined;
    if(!canPrepare()){p.finish({status:'unavailable'});return}
    const r=m.error||!m.result||m.result.isError?{status:'unavailable'} as const:decodeLearningProposal(m.result.structuredContent,p.startedAt,p.request.action);
    const reply=r.status==='confirmation_required'&&r.expiresAt<=performance.now()?{status:'unavailable'} as const:r;
    proposal=reply.status==='confirmation_required'?{requestId:p.request.requestId,reply}:null;
    p.finish(reply);return;
  }
  if(openPending&&m.id===openPending.id){
    const p=openPending;openPending=null;window.clearTimeout(openTimer);openTimer=undefined;
    const valid=p.source==='learning'?canPrepare():active&&!disposed&&(view===null||view==='today')&&document.visibilityState==='visible';
    p.finish(valid&&!m.error&&!!m.result&&!m.result.isError);return;
  }
  if(reviewProviderUI&&accountPending&&m.id===accountPending.id){const p=accountPending;accountPending=null;window.clearTimeout(accountTimer);accountTimer=undefined;p.finish(canReadAccount()&&!m.error&&!!m.result&&!m.result.isError?decodePrivateAccountCurrentListResult(m.result,p.startedAt,p.alias):null);return}
  if(pending&&m.id===pending.id){
    const {view:v,startedAt}=pending;clear();if(document.visibilityState!=='visible')return;
    let result:Result;
    if(reviewProviderUI&&v==='tasks'&&accountAccess==='read'){account=m.error||!m.result||m.result.isError?null:decodePrivateAccountCatalogResult(m.result,startedAt);result=account?{status:'ready',accountReminders:account}:{status:'unavailable',message:'Account Reminders unavailable.'};}
    else result=m.error||!m.result||m.result.isError?{status:'unavailable',message:'View unavailable.'}:decode(v,m.result.structuredContent,startedAt);
    if(v==='memory'&&memoryEnabled&&result.status==='ready'&&result.memory&&validSelection(result.memory.ids)){
      memoryIds=[...result.memory.ids];memoryDeadline=startedAt+60000;
    }
    if(v==='learning')learning=result.status==='ready'?result.learning:undefined;
    update(result);return;
  }
  if(m.method==='ui/resource-teardown'&&Object.hasOwn(m,'id')){send({id:m.id,result:{}});disposed=true;active=false;clear();clearMemory();clearLearning();if(reviewProviderUI){clearAccount();clearNotebook();}setReady(false);update({status:'closed'});return}
  if(m.method==='ping'&&Object.hasOwn(m,'id'))send({id:m.id,result:{}});
 };
 const hidden=()=>{if(document.visibilityState!=='visible')reset()};
 window.addEventListener('message',receive);document.addEventListener('visibilitychange',hidden);
 if(window.parent!==window)send({id:1,method:'ui/initialize',params:{protocolVersion:'2026-01-26',appInfo:{name:'Waypoint',version:'0.2.7'},appCapabilities:{availableDisplayModes:['fullscreen','inline']}}});
 return {
  load(v:View){
    if(disposed)return;
    if(pending?.view===v)return;
    view=v;clearMemory();clearLearning();if(reviewProviderUI){clearAccount();clearNotebook();}
    if(v==='health'||(v==='calendar'&&calendarAccess!=='read')||(v==='learning'&&learningAccess==='off')||!active||document.visibilityState!=='visible'){clear();update(disconnected(v));return}
    clear();const id=++next;pending={id,view:v,startedAt:performance.now()};update({status:'loading'});
    const params=(reviewProviderUI&&v==='tasks'&&accountAccess==='read')?{name:'reminders.account_catalog',arguments:{}}:v==='learning'?{name:'learning.list',arguments:{}}:v==='memory'?{name:'memory.metadata_list',arguments:{}}:v==='today'?{name:'waypoint.progress',arguments:{}}:{name:'life_os.read',arguments:{view:v}};
    send({id,method:'tools/call',params});
    timer=window.setTimeout(()=>{if(pending?.id===id){clear();update({status:'unavailable',message:'No response.'})}},reviewProviderUI&&v==='tasks'&&accountAccess==='read'?26000:8000)
  },
  readAccountList(alias:string):Promise<AccountCurrentList|null>{
    if(!reviewProviderUI||!canReadAccount()||pending||!accountListAlias(alias)||!account!.lists.some(l=>l.key===alias))return Promise.resolve(null);
    clearAccountRead();return new Promise(finish=>{const id=++next;accountPending={id,alias,startedAt:performance.now(),finish};send({id,method:'tools/call',params:{name:'reminders.account_current_list',arguments:{list_alias:alias}}});accountTimer=window.setTimeout(()=>{if(accountPending?.id===id)clearAccountRead()},26000)});
  },
  readMemoryPreviews(ids:readonly string[]):Promise<readonly PreviewRow[]|null>{
    if(!canReadMemory()||pending||memPending||!memoryIds||!validSelection(ids)
       ||memoryIds.length!==ids.length||!ids.every((id,i)=>id===memoryIds![i]))return Promise.resolve(null);
    return new Promise(finish=>{
      const id=++next,selection=[...ids];memPending={id,ids:selection,finish};
      send({id,method:'tools/call',params:{name:'memory.preview_selected',arguments:{ids:selection}}});
      memTimer=window.setTimeout(()=>{if(memPending?.id===id){memPending=null;finish(null)}},8000);
    });
  },
  readNotebookSelected():Promise<NotebookLearningProjection>{
    // Explicit human UI click, independently gated from local Learning CRUD.
    // Owner/share/session/app-only scoped authorization is server verified;
    // this is never invoked on mount, view load, visibility or timer.
    if(!reviewProviderUI||!notebookEnabled)return Promise.resolve({status:'disconnected'});
    if(!canReadNotebook()||pending||notebookPending||writePending||openPending)return Promise.resolve({status:'unavailable'});
    return new Promise(finish=>{
      const id=++next;notebookPending={id,startedAt:performance.now(),finish};
      send({id,method:'tools/call',params:{name:'notebook.learning.selected',arguments:{}}});
      notebookTimer=window.setTimeout(()=>{if(notebookPending?.id===id)clearNotebook()},8000);
    });
  },
  prepareLearning(request:LearningCreateRequest):Promise<LearningProposal>{
    // Only explicit UI form or exact request retry calls this function. The
    // build policy is not authorization: the endpoint still enforces owner,
    // client, scope, and confirmation. No direct commit tool in this app.
    if(!canPrepare()||!learning||learning.expiresAt<=performance.now()||!validLearningRequest(request,learning)||writePending||openPending)
      return Promise.resolve({status:'unavailable'});
    proposal=null;
    return new Promise(finish=>{
      const id=++next;writePending={id,request,startedAt:performance.now(),finish};
      send({id,method:'tools/call',params:{name:'learning.prepare_create',arguments:request}});
      writeTimer=window.setTimeout(()=>{if(writePending?.id===id)clearWrite()},8000);
    });
  },
  // This opens Apple's first-party website only. No habit, account ID, list ID, or credentials are transmitted.
  canOpenAppleReminders(){return supportsOpenLinks&&active&&!disposed},
  openAppleReminders():Promise<boolean>{
    if(!supportsOpenLinks||!active||disposed||(view!==null&&view!=='today')||
       document.visibilityState!=='visible'||openPending)return Promise.resolve(false);
    return new Promise(finish=>{
      const id=++next;openPending={id,source:'habits',finish};
      send({id,method:'ui/open-link',params:{url:'https://www.icloud.com/reminders/'}});
      openTimer=window.setTimeout(()=>{if(openPending?.id===id)clearOpen()},5000);
    });
  },
  openLearningConfirmation(requestId:string,url:string):Promise<boolean>{
    // A separate explicit user click, only the verified live tool's exact URL.
    if(!canPrepare()||writePending||openPending||!proposal||proposal.requestId!==requestId||proposal.reply.expiresAt<=performance.now()||
      url!==proposal.reply.confirmationUrl||!learningConfirmationUrl(url))return Promise.resolve(false);
    return new Promise(finish=>{
      const id=++next;openPending={id,source:'learning',finish};
      send({id,method:'ui/open-link',params:{url}});
      openTimer=window.setTimeout(()=>{if(openPending?.id===id)clearOpen()},8000);
    });
  },
  dispose(){disposed=true;active=false;clear();clearMemory();clearLearning();if(reviewProviderUI){clearAccount();clearNotebook();}window.removeEventListener('message',receive);document.removeEventListener('visibilitychange',hidden)}
 }
}
