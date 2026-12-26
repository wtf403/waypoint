import {decodeCalendarTool} from './calcom-contract';
import {decode,disconnected,type View,type Result} from './contracts';
import {allowedSelection,decodeMemoryPreview,memoryMetadataPayload,type MemorySnapshot} from './memory-contract';
const colors=['--color-background-primary','--color-background-secondary','--color-text-primary','--color-text-secondary','--color-border-primary'];
function theme(context:any){if(!context||typeof context!=='object')return;const root=document.documentElement;if(['dark','light'].includes(context.theme)){root.dataset.theme=context.theme;root.classList.toggle('dark',context.theme==='dark');root.style.colorScheme=context.theme}const vars=context.styles?.variables;if(!vars||typeof vars!=='object')return;for(const k of colors){if(!Object.hasOwn(vars,k))continue;const v=vars[k];if(typeof v==='string'&&v.length<=128&&CSS.supports('color',v)&&!/[;{}]|url\s*\(/i.test(v))root.style.setProperty(k,v);else root.style.removeProperty(k)}const font=vars['--font-sans'];if(typeof font==='string'&&font.length<=192&&CSS.supports('font-family',font)&&!/[;{}()]/.test(font))root.style.setProperty('--font-sans',font)}
export function connectHost(update:(result:Result)=>void,setReady:(ready:boolean)=>void){
 // MCP JSON-RPC accepts string request IDs. Scope every outbound ID, including
 // initialization, to this resource instance so an accidentally misdelivered
 // response from a destroyed iframe cannot match a new pending request.
 let namespace:string|null=null;
 try{const random=globalThis.crypto.getRandomValues(new Uint8Array(16));namespace='wp-'+Array.from(random,b=>b.toString(16).padStart(2,'0')).join('')}catch{}
 if(namespace===null){
  // No predictable fallback. Keep local tabs available, with no remote calls.
  setReady(false);return {load:(view:View)=>update(disconnected(view)),previewMemory:(_ids:readonly string[])=>{},clearMemoryPreview:()=>{},dispose:()=>{}};
 }
 let next=0;const requestId=()=>namespace+'-'+(++next).toString(36);
 const initId=requestId();
 let host:string|null=null, origin='*', active=false, disposed=false, pending:{id:string;view:View;startedAt:number;previewIds?:readonly string[]}|null=null,timer:number|undefined;
 let currentView:View|null=null,memory:MemorySnapshot|undefined,memoryExpiry:number|undefined;
 const send=(m:object)=>window.parent.postMessage({jsonrpc:'2.0',...m},origin);
 const clear=()=>{window.clearTimeout(timer);pending=null;timer=undefined};
 const forgetMemory=()=>{window.clearTimeout(memoryExpiry);memoryExpiry=undefined;memory=undefined};
 const setMemory=(snapshot:MemorySnapshot)=>{forgetMemory();memory=snapshot;if(snapshot.expiresAt!==undefined){memoryExpiry=window.setTimeout(()=>{if(memory!==snapshot)return;clear();forgetMemory();if(currentView==='memory')update({status:'unavailable',message:'Memory authorization expired. Select Memory to retry.'})},Math.max(0,snapshot.expiresAt-performance.now()))}};
 const reset=()=>{clear();forgetMemory();currentView=null;update({status:'idle',message:'Open a tab to load its read-only view.'})};
 const receive=(e:MessageEvent)=>{if(disposed||e.source!==window.parent||!e.data||typeof e.data!=='object'||e.data.jsonrpc!=='2.0'||(host!==null&&e.origin!==host))return;const m=e.data;
  if(m.id===initId&&host===null&&m.result&&typeof m.result.protocolVersion==='string'){host=e.origin;origin=host==='null'?'*':host;active=true;theme(m.result.hostContext);send({method:'ui/notifications/initialized'});setReady(true);return}
  if(host===null)return;
  if(m.method==='ui/notifications/host-context-changed'){theme(m.params);return}
  if(pending&&m.id===pending.id){const {view:v,startedAt,previewIds}=pending;clear();if(document.visibilityState!=='visible'||currentView!==v)return;
   if(v==='memory'&&previewIds){const snapshot=memory;if(!snapshot||!allowedSelection(snapshot,previewIds)){forgetMemory();update({status:'unavailable',message:'Memory authorization expired.'});return}
    const previews=!m.error?decodeMemoryPreview(snapshot,previewIds,m.result,startedAt):undefined;
    if(!previews){update({status:'ready',memory:snapshot,memoryPreviewStatus:'unavailable'});return}
    const shortened={...snapshot,expiresAt:previews.expiresAt};setMemory(shortened);update({status:'ready',memory:shortened,memoryPreviewStatus:'ready',memoryPreviews:previews.rows});return}
   const result:Result=m.error||!m.result||m.result.isError?{status:'unavailable',message:'View unavailable.'}:(v==='calendar'?decodeCalendarTool(m.result,startedAt):decode(v,v==='memory'?memoryMetadataPayload(m.result):m.result.structuredContent,startedAt));
   if(v==='memory'&&result.status==='ready'&&result.memory)setMemory(result.memory);update(result);return}
  if(m.method==='ui/resource-teardown'&&Object.hasOwn(m,'id')){send({id:m.id,result:{}});disposed=true;active=false;clear();forgetMemory();currentView=null;setReady(false);update({status:'closed'});return}
  if(m.method==='ping'&&Object.hasOwn(m,'id'))send({id:m.id,result:{}});
 };
 const hidden=()=>{if(document.visibilityState!=='visible')reset()};
 window.addEventListener('message',receive);document.addEventListener('visibilitychange',hidden);
 if(window.parent!==window)send({id:initId,method:'ui/initialize',params:{protocolVersion:'2026-01-26',appInfo:{name:'Waypoint',version:'0.2.7'},appCapabilities:{availableDisplayModes:['fullscreen','inline']}}});
 return {load(view:View){if(disposed)return;currentView=view;if(view==='health'||view==='learning'||!active||document.visibilityState!=='visible'){clear();forgetMemory();update(disconnected(view));return}if(pending?.view===view&&!pending.previewIds)return;clear();forgetMemory();const id=requestId();pending={id,view,startedAt:performance.now()};update({status:'loading'});const params=view==='calendar'?{name:'waypoint.calendar_board',arguments:{}}:view==='memory'?{name:'memory.metadata_list',arguments:{}}:view==='today'?{name:'waypoint.progress',arguments:{}}:{name:'life_os.read',arguments:{view}};send({id,method:'tools/call',params});timer=window.setTimeout(()=>{if(pending?.id===id){clear();forgetMemory();update({status:'unavailable',message:'No response.'})}},8000)},
 previewMemory(ids:readonly string[]){if(disposed||!active||currentView!=='memory'||document.visibilityState!=='visible'||pending||!memory||!allowedSelection(memory,ids))return;
  const snapshot=memory,selected=[...ids],id=requestId();pending={id,view:'memory',startedAt:performance.now(),previewIds:selected};update({status:'ready',memory:snapshot,memoryPreviewStatus:'loading'});
  send({id,method:'tools/call',params:{name:'memory.preview_selected',arguments:{ids:selected}}});timer=window.setTimeout(()=>{if(pending?.id===id&&memory===snapshot){clear();update({status:'ready',memory:snapshot,memoryPreviewStatus:'unavailable'})}},8000)},
 clearMemoryPreview(){if(disposed||currentView!=='memory'||pending||!memory||document.visibilityState!=='visible')return;update({status:'ready',memory})},
 dispose(){disposed=true;active=false;clear();forgetMemory();currentView=null;window.removeEventListener('message',receive);document.removeEventListener('visibilitychange',hidden)}}
}
