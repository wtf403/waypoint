import {useEffect,useRef,useState,type RefObject} from 'react';
import {tileLabels,type TileKey} from './home-overview';
import {initialNavOrder,validNavOrder,reorderNav} from './nav-order';
const key='waypoint-navigation-order-v1';
function readNavOrder(){try{localStorage.removeItem('waypoint-home-order-v1');return validNavOrder(JSON.parse(localStorage.getItem(key)??'null'))}catch{return [...initialNavOrder]}}
export function useNavOrder(nav:RefObject<HTMLElement|null>){
 const [order,setOrder]=useState<TileKey[]>(readNavOrder);
 const [target,setTarget]=useState<TileKey|null>(null);
 const [announcement,setAnnouncement]=useState('');
 const drag=useRef<TileKey|null>(null);
 const orderRef=useRef(order);orderRef.current=order;
 const suppressClickUntil=useRef(0);
 const move=(from:TileKey,to:TileKey,focus=false)=>{
  if(from===to||!orderRef.current.includes(from)||!orderRef.current.includes(to))return;
  setOrder(prev=>{const next=reorderNav(prev,from,to);try{localStorage.setItem(key,JSON.stringify(next))}catch{}return next;});
  setAnnouncement(tileLabels[from]+' moved to '+tileLabels[to]+' position.');
  if(focus)requestAnimationFrame(()=>nav.current?.querySelector<HTMLElement>('[data-nav-key='+from+']')?.focus());
 };
 const end=()=>{drag.current=null;setTarget(null);};
 const targetAt=(x:number,y:number)=>{
  const node=document.elementFromPoint(x,y)?.closest<HTMLElement>('[data-nav-key]');
  const candidate=node?.dataset.navKey as TileKey;
  return orderRef.current.includes(candidate)?candidate:null;
 };
 useEffect(()=>{
  // Touch hold-then-drag; normal horizontal swipe and taps remain native.
  const el=nav.current;if(!el)return;
  type TouchDrag={key:TileKey;id:number;x:number;y:number;armed:boolean;timer:number};
  let t:TouchDrag|null=null;
  const cancel=()=>{if(t){window.clearTimeout(t.timer);t=null}end()};
  const start=(e:TouchEvent)=>{
   if(e.touches.length!==1)return cancel();
   const touch=e.changedTouches[0];const item=(e.target as Element|null)?.closest<HTMLElement>('[data-nav-key]')?.dataset.navKey as TileKey;
   if(!orderRef.current.includes(item))return;
   cancel();
   const state:TouchDrag={key:item,id:touch.identifier,x:touch.clientX,y:touch.clientY,armed:false,timer:0};
   t=state;state.timer=window.setTimeout(()=>{if(t!==state)return;state.armed=true;drag.current=state.key;setTarget(state.key)},350);
  };
  const track=(e:TouchEvent)=>{
   if(!t)return;const point=Array.from(e.changedTouches).find(x=>x.identifier===t!.id);if(!point)return;
   if(!t.armed){if(Math.hypot(point.clientX-t.x,point.clientY-t.y)>10)cancel();return;}
   e.preventDefault();setTarget(targetAt(point.clientX,point.clientY));
  };
  const finish=(e:TouchEvent)=>{
   if(!t)return;const state=t;const point=Array.from(e.changedTouches).find(x=>x.identifier===state.id);
   if(point&&state.armed){e.preventDefault();suppressClickUntil.current=performance.now()+500;const next=targetAt(point.clientX,point.clientY);if(next)move(state.key,next);}
   cancel();
  };
  el.addEventListener('touchstart',start,{passive:true});
  el.addEventListener('touchmove',track,{passive:false});
  el.addEventListener('touchend',finish,{passive:false});
  el.addEventListener('touchcancel',cancel);
  return()=>{el.removeEventListener('touchstart',start);el.removeEventListener('touchmove',track);el.removeEventListener('touchend',finish);el.removeEventListener('touchcancel',cancel);cancel()};
 },[nav]);
 return {order,target,announcement,allowClick:()=>!drag.current&&performance.now()>=suppressClickUntil.current,
  start:(from:TileKey,e:React.DragEvent<HTMLButtonElement>)=>{if(!e.nativeEvent.isTrusted)return;drag.current=from;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',from);setTarget(from)},
  over:(to:TileKey,e:React.DragEvent<HTMLButtonElement>)=>{if(!drag.current)return;e.preventDefault();e.dataTransfer.dropEffect='move';setTarget(to)},
  drop:(to:TileKey,e:React.DragEvent<HTMLButtonElement>)=>{if(!drag.current)return;e.preventDefault();move(drag.current,to);suppressClickUntil.current=performance.now()+200;end()},
  end,
  keyboard:(from:TileKey,e:React.KeyboardEvent<HTMLButtonElement>)=>{if(!e.nativeEvent.isTrusted||!e.altKey||!['ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();const next=order[order.indexOf(from)+(e.key==='ArrowLeft'?-1:1)];if(next)move(from,next,true)}
 };
}
