import type {TileKey} from './home-overview';
export const initialNavOrder:readonly TileKey[]=['goals','tasks','calendar','memory','health','learning'];
export function validNavOrder(input:unknown):TileKey[]{
 return Array.isArray(input)&&input.length===initialNavOrder.length&&input.every(v=>initialNavOrder.includes(v as TileKey))&&new Set(input).size===input.length?[...input]:[...initialNavOrder];
}
export function reorderNav(order:readonly TileKey[],from:TileKey,to:TileKey):TileKey[]{
 const a=order.indexOf(from),b=order.indexOf(to),next=[...order];
 if(a===-1||b===-1||a===b)return next;
 next.splice(a,1);next.splice(b,0,from);return next;
}
