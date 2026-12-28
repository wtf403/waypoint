import type {Result} from './contracts';
import type {TileItem} from './home-overview';
import {Calendar} from './Calendar';
import type {CalendarSnapshot} from './calendar-contract';

// Preserve the existing host entrypoint and demo seam. Real Calendar and
// Reminders remain independent; no extra provider request or inferred list.
export function TodayAgenda({result,fictionalItems,fictionalDay,fictionalSnapshot}:{result:Result;fictionalItems?:readonly TileItem[];fictionalDay?:string;fictionalSnapshot?:CalendarSnapshot}){
 return <Calendar result={result} fictionalItems={fictionalItems} fictionalDay={fictionalDay} fictionalSnapshot={fictionalSnapshot}/>;
}
