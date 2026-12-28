import type {View} from './contracts';

// Only the seven static view names, no account IDs, records, tokens, result
// payloads, or provider state. A saved view is not a permission or a read.
export const VIEW_PREFERENCE_KEY='waypoint-active-view-v1';
const views:readonly View[]=['today','goals','tasks','calendar','memory','health','learning'];
export function viewName(value:unknown):View|null {
 return typeof value==='string'&&views.includes(value as View)?value as View:null;
}
export function hashView(hash:unknown):View|null {
 if(typeof hash!=='string'||!hash.startsWith('#view='))return null;
 return viewName(hash.slice(6));
}
export function chooseView(hash:unknown,stored:unknown):View {
 return hashView(hash)??viewName(stored)??'today';
}
export function readActiveView():View {
 // The standalone local/web view can retain a static hash across reload,
 // but never change a ChatGPT host's enclosing URL. Storage may be denied
 // inside an opaque sandbox; fail closed to an ordinary Home view.
 let stored:string|null=null;
 try{stored=window.localStorage.getItem(VIEW_PREFERENCE_KEY)}catch{}
 return chooseView(window.parent===window?window.location.hash:null,stored);
}
export function saveActiveView(view:View):void {
 if(!viewName(view))return;
 try{window.localStorage.setItem(VIEW_PREFERENCE_KEY,view)}catch{}
 try{
  if(window.parent===window&&(!window.location.hash||hashView(window.location.hash)))
   window.history.replaceState(window.history.state,'','#view='+view);
 }catch{}
}
