// Demo-only memory source. Never loaded by the owner or MCP UI.
import {decodePrivateRecentRows,prepareMemoryText,rowDate,validDisplayRow,type DatedPreviewRow} from './memory-selected';
import type {TileSummary} from './home-overview';

type MockRow=DatedPreviewRow&Readonly<{createdAt:string}>;
export type MockMemory=Readonly<{rows:readonly MockRow[];nextId:number}>;
const day=86400000;
const maxRows=30;
const memoryId=(n:number)=>'00000000-0000-4000-8000-'+String(n).padStart(12,'0');
export function initialMockMemory(now=Date.now()):MockMemory{
 const notes=[
  ['Design feedback from Hana',2],['Hike trail recommendations',3],['Spanish vocabulary notes',4],
  ['Weekly review',5],['Ideas for a creative project',7],['Book club discussion notes',8],['Photos from the exhibition',9],
 ] as const;
 return {rows:notes.map(([text,offset],i)=>({id:memoryId(i+1),text,createdAt:new Date(now-offset*day).toISOString()})),nextId:notes.length+1};
}
function recentRows(memory:MockMemory,now:number){
 return memory.rows.filter(row=>{const t=Date.parse(row.createdAt);return t<=now&&t>=now-30*day;});
}
export function addMockMemory(memory:MockMemory,title:string,now=Date.now()):MockMemory{
 const draft=prepareMemoryText(title.trim());
 if(!draft||!Number.isFinite(now)||memory.nextId>=1e12)return memory;
 // A single-line display preview, not an uploaded file or fetched link.
 const row={id:memoryId(memory.nextId),text:draft.text.replace(/[\r\n\t]+/g,' ').trim(),createdAt:new Date(now).toISOString()};
 if(!validDisplayRow(row))return memory;
 return {rows:[row,...recentRows(memory,now)].sort((a,b)=>Date.parse(b.createdAt)-Date.parse(a.createdAt)).slice(0,maxRows),nextId:memory.nextId+1};
}
export function mockMemoryTile(memory:MockMemory,now=Date.now(),elapsed=performance.now()):TileSummary{
 const rows=recentRows(memory,now);
 return {value:rows.length+' fictional memories',detail:'Fictional local example',expiresAt:elapsed+900000,
  items:rows.map(row=>({title:row.text,detail:'Local example',when:rowDate(row)}))};
}
export function mockMemoryRecent(memory:MockMemory,now=Date.now()){
 const rows=recentRows(memory,now).slice(0,5);
 return decodePrivateRecentRows({content:[],structuredContent:{status:'ready',count:rows.length},
  _meta:{memoryRecentRowsV1:rows,observedAt:new Date(now).toISOString(),windowDays:30,
   coverage:'selected-owner-namespace-eligible-dated-window'}},now)??undefined;
}
