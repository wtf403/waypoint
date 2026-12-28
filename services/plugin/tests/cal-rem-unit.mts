import {test} from 'node:test';
import assert from 'node:assert/strict';
import {itemsOn,decodeCalendar} from '../web/apps-sdk-ui/src/calendar-contract.ts';
import {visibleReminderNodes,type ReminderNode} from '../web/apps-sdk-ui/src/reminders-tree.ts';
const node=(key:string,parentKey:string|null,done:boolean):ReminderNode=>({key,parentKey,done,group:'undated',dueDate:null,title:key});
const nodes=[node('A',null,true),node('B','A',true),node('C','B',false),node('D','B',true),node('E',null,true)];
test('Open filter keeps completed ancestors in source order, not completed siblings',()=>assert.deepEqual(visibleReminderNodes(nodes,false).map(x=>x.key),['A','B','C']));
test('Show completed preserves original order and never edits source',()=>{assert.deepEqual(visibleReminderNodes(nodes,true),nodes);assert.equal(nodes.length,5)});
test('Open-only lists retain true emptiness when all returned items are completed',()=>assert.deepEqual(visibleReminderNodes(nodes.filter(x=>x.done),false),[]));
test('Event ordering uses instants rather than textual offsets, all-day first',()=>{
 const event=(id:number,start:string,end:string,allDay=false)=>({id,kind:'event',recurrenceId:null,key:JSON.stringify(['event',id,null]),title:String(id),start,end,startHome:allDay?start:'Mar 8',endHome:allDay?end:'Mar 8',allDay});
 const snapshot=decodeCalendar('2027-03-08','UTC',{truncated:false,items:[event(11,'2027-03-08T10:00:00Z','2027-03-08T11:00:00Z'),event(22,'2027-03-08T11:00:00+03:00','2027-03-08T12:00:00+03:00'),event(33,'2027-03-08','2027-03-09',true)]},performance.now());assert.ok(snapshot);assert.deepEqual(itemsOn(snapshot,'2027-03-08').map(x=>x.title),['33','22','11']);assert.deepEqual(itemsOn(snapshot,'2027-03-09'),[]);
});
