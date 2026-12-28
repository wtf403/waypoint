import {test,expect} from 'bun:test';
import {decodePrivateRows,validSelection,decodePrivateRecentRows,decodePrivateDatedRows,filterMemoryRows,prepareMemoryText,prepareMemoryFile,acceptedMemoryFile,linkCapture,MEMORY_RECENT_ENABLED,MEMORY_CAPTURE_ENABLED} from './web/apps-sdk-ui/src/memory-selected';
import {connectHost} from './web/apps-sdk-ui/src/host';
import {findLearning} from './web/apps-sdk-ui/src/learning-search';
import {fictionalLearningLibrary} from './web/apps-sdk-ui/src/learning-contract';
const ids=['00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002'];
const rows=ids.map((id,i)=>({id,text:'Fictional project '+i}));
const sample={content:[],structuredContent:{status:'ready',count:2},_meta:{memoryPreviews:rows}};
test('private display loads only from exact ordered IDs and UI-only envelope',()=>{
 expect(decodePrivateRows(sample,ids)).toEqual(rows);
 for(const r of [null,{...sample,isError:true},{...sample,content:[{type:'text',text:'do not show'}]},{...sample,structuredContent:{...sample.structuredContent,text:'do not show'}},{...sample,_meta:{memoryPreviews:rows.slice().reverse()}},{...sample,_meta:{memoryPreviews:[{...rows[0],text:'hello\u202e'},rows[1]]}},{...sample,_meta:{memoryPreviews:[{...rows[0],text:'😀'.repeat(181)},rows[1]]}},{...sample,_meta:undefined},{...sample,_meta:{memoryPreviews:[{...rows[0],url:'https://example.com'},rows[1]]}}])expect(decodePrivateRows(r,ids)).toBeNull();
 for(const s of [[],[...ids,ids[0]],[ids[0]+'\n'],Array(6).fill('x')])expect(validSelection(s)).toBe(false);
});
function host(enabled:boolean){
 const events=new Map<string,Function>(),ds=new Map<string,Function>(),sent:any[]=[],updates:any[]=[];
 const ww=Object.getOwnPropertyDescriptor(globalThis,'window'),dd=Object.getOwnPropertyDescriptor(globalThis,'document');
 const doc={visibilityState:'visible',addEventListener:(k:string,f:Function)=>ds.set(k,f),removeEventListener:(k:string)=>ds.delete(k)};
 const parent={postMessage:(m:any)=>sent.push(m)};
 Object.defineProperty(globalThis,'window',{configurable:true,value:{parent,addEventListener:(k:string,f:Function)=>events.set(k,f),removeEventListener:(k:string)=>events.delete(k),setTimeout,clearTimeout}});
 Object.defineProperty(globalThis,'document',{configurable:true,value:doc});
 const b=connectHost(v=>updates.push(v),()=>{},'off',enabled);
 const recv=(m:any,origin='https://fixture.invalid')=>events.get('message')?.({source:parent,origin,data:{jsonrpc:'2.0',...m}});
 recv({id:1,result:{protocolVersion:'2026-01-26'}}); const metadata=()=>{b.load('memory');recv({id:sent.at(-1).id,result:{structuredContent:{schemaVersion:1,state:'ready',items:ids.map(id=>({id}))}}})};
 return {b,sent,updates,recv,metadata,hidden:()=>{doc.visibilityState='hidden';ds.get('visibilitychange')?.()},done:()=>{b.dispose();if(ww)Object.defineProperty(globalThis,'window',ww);else Reflect.deleteProperty(globalThis,'window');if(dd)Object.defineProperty(globalThis,'document',dd);else Reflect.deleteProperty(globalThis,'document')}};
}
test('default-off correctly refuses even a valid snapshot; only explicit single selected request when enabled',async()=>{
 for(const enabled of [false,true]){
 const f=host(enabled);try{
 expect(await f.b.readMemoryPreviews(ids)).toBeNull();f.metadata();
 expect(f.sent.filter(x=>x.params?.name==='memory.preview_selected')).toHaveLength(0);
 expect(await f.b.readMemoryPreviews(ids.slice().reverse())).toBeNull();
 const a=f.b.readMemoryPreviews(ids);
 if(enabled){
 const m=f.sent.at(-1);expect(m.params).toEqual({name:'memory.preview_selected',arguments:{ids}});
 expect(await f.b.readMemoryPreviews(ids)).toBeNull();
 f.recv({id:m.id,result:{...sample,isError:true}},'https://other.invalid');
 f.recv({id:m.id,result:sample});expect(await a).toEqual(rows);
 expect(JSON.stringify(f.updates)).not.toContain('Fictional project');
 }else expect(await a).toBeNull();
 }finally{f.done()}}
});
test('ignore later reply after tab change, background, host-context change, or teardown',async()=>{
 for(const mode of ['tab','hidden','context','close']){
 const f=host(true);try{
 f.metadata();const a=f.b.readMemoryPreviews(ids),id=f.sent.at(-1).id;
 if(mode==='tab')f.b.load('goals');if(mode==='hidden')f.hidden();if(mode==='context')f.recv({method:'ui/notifications/host-context-changed',params:{}});if(mode==='close')f.recv({method:'ui/resource-teardown',id:999});
 f.recv({id,result:sample});expect(await a).toBeNull();expect(await f.b.readMemoryPreviews(ids)).toBeNull();expect(JSON.stringify(f.updates)).not.toContain('Fictional');
 }finally{f.done()}}
});
test('search within local authorized library by title, folder, source kind or displayed hostname only',()=>{
 const lib=fictionalLearningLibrary();
 expect(findLearning(lib,'  ')).toBeNull();expect(findLearning(lib,'LANGUAGES')?.folders[0].id).toBe('example-languages');
 expect(findLearning(lib,'language Spanish')?.items.map(i=>i.title)).toEqual(['Spanish essentials']);
 expect(findLearning(lib,'example.com course')?.items.length).toBeGreaterThanOrEqual(2);
 expect(findLearning(lib,'/courses/product-design')?.items).toEqual([]);
 expect(findLearning(lib,'not-present')?.folders).toEqual([]);
});

test('recent memory projection bound to UI-only count, recorded UTC dates, sorted bounded window',()=>{
 const now=Date.parse('2026-12-26T12:00:00Z');
 const recent=ids.map((id,i)=>({id,text:'Fictional note '+i,createdAt:`2026-12-${25-i}T10:00:00.000000Z`}));
 const meta={memoryRecentRowsV1:recent,observedAt:'2026-12-26T12:00:00.000000Z',windowDays:30,coverage:'selected-owner-namespace-eligible-dated-window'};
 const payload={content:[],structuredContent:{status:'ready',count:2},_meta:meta};
 expect(decodePrivateRecentRows(payload,now)?.rows).toEqual(recent);
 expect(MEMORY_RECENT_ENABLED).toBe(false);expect(MEMORY_CAPTURE_ENABLED).toBe(false);
 for(const bad of [{...payload,content:[{type:'text',text:'no'}]},{...payload,structuredContent:{status:'ready',count:3}},
  {...payload,_meta:{...meta,memoryRecentRowsV1:recent.slice().reverse()}},
  {...payload,_meta:{...meta,memoryRecentRowsV1:[{...recent[0],createdAt:'2026-02-30T10:00:00Z'},recent[1]]}},
  {...payload,_meta:{...meta,memoryRecentRowsV1:[{...recent[0],createdAt:'2025-10-10T10:00:00Z'},recent[1]]}},
  {...payload,_meta:{...meta,memoryRecentRowsV1:[{...recent[0],text:'bad\u202e'},recent[1]]}},
  {...payload,_meta:{...meta,memoryRecentRowsV1:[{...recent[0],owner:'foreign'},recent[1]]}},
  {...payload,_meta:{...meta,observedAt:'2026-12-26T11:59:00Z'}}])expect(decodePrivateRecentRows(bad,now)).toBeNull();
 const empty={...payload,structuredContent:{status:'ready',count:0},_meta:{...meta,memoryRecentRowsV1:[]}};
 expect(decodePrivateRecentRows(empty,now)?.rows).toEqual([]);
});
test('dated selected rows retain missing dates and search only shown text/date, not UUID',()=>{
 const dated=[{id:ids[0],text:'Spanish lesson',createdAt:'2026-12-25T12:00:00Z'},{id:ids[1],text:'Calendar note',createdAt:null}];
 const e={content:[],structuredContent:{status:'ready',count:2},_meta:{memoryPreviewRowsV2:dated}};
 expect(decodePrivateDatedRows(e,ids,Date.parse('2026-12-26T12:00:00Z'))).toEqual(dated);
 expect(filterMemoryRows(dated,'spanish','en')).toEqual([dated[0]]);
 expect(filterMemoryRows(dated,'DATE UNKNOWN','en')).toEqual([dated[1]]);
 expect(filterMemoryRows(dated,ids[0],'en')).toEqual([]);
 expect(filterMemoryRows(dated,' ','en')).toEqual(dated);
});
test('local draft capture accepts bounded text, safe link reference and matching text file only',()=>{
 expect(prepareMemoryText('Example private draft')).toEqual({kind:'text',text:'Example private draft',sourceLabel:null});
 expect(prepareMemoryText('https://example.com/a')).toEqual({kind:'link_reference',text:'Link reference (content not fetched): https://example.com/a',sourceLabel:null});
 for(const link of ['http://example.com/','https://example.com/?token=x','https://example.com/#frag','https://user@example.com/','https://example.com:443/','https://example.local/','https://127.0.0.1/','https://example.com/%2e','https://example.com/a b'])expect(linkCapture(link)).toBeNull();
 expect(prepareMemoryText('😀'.repeat(513))).toBeNull();expect(prepareMemoryText('bad\u202e')).toBeNull();
 const bytes=new TextEncoder().encode('Fictional text file');
 const file={name:'note.txt',type:'text/plain',size:bytes.length};
 expect(acceptedMemoryFile(file)).toBe(true);
 expect(prepareMemoryFile(file,bytes)).toEqual({kind:'text_file',text:'Fictional text file',sourceLabel:'note.txt'});
 expect(prepareMemoryFile({...file,type:'application/pdf'},bytes)).toBeNull();
 expect(prepareMemoryFile({...file,name:'note.md'},bytes)).toBeNull();
 expect(prepareMemoryFile({name:'bad.txt',type:'text/plain',size:1},new Uint8Array([255]))).toBeNull();
 expect(acceptedMemoryFile({...file,name:'../secret.txt'})).toBe(false);
});


test('owner-browser recent model: exact dated rows without provider IDs, separate from MCP or capture',async()=>{
 const {decodeOwnerBrowserRecentRows,MEMORY_OWNER_BROWSER_RECENT_ENABLED,rowDate}=await import('./web/apps-sdk-ui/src/memory-selected');
 const {summarizeOwnerBrowserRecent}=await import('./web/apps-sdk-ui/src/home-overview');
 const now=Date.parse('2026-12-26T12:00:00Z'),observedAt='2026-12-26T12:00:00.000Z';
 const rows=[{createdAt:'2026-12-25T10:00:00Z',text:'Fictional recent note'},{createdAt:'2026-12-24T11:20:00Z',text:'Fictional previous note'}];
 const payload={status:'ready',windowDays:30,observedAt,rows};
 const model=decodeOwnerBrowserRecentRows(payload,30,now)!;
 expect(MEMORY_OWNER_BROWSER_RECENT_ENABLED).toBe(false);
 expect(MEMORY_RECENT_ENABLED).toBe(false);
 expect(MEMORY_CAPTURE_ENABLED).toBe(false);
 expect(model).toEqual(payload);expect(model.rows).not.toBe(payload.rows);
 expect(Object.keys(model.rows[0]).sort()).toEqual(['createdAt','text']);
 expect(decodePrivateRecentRows(payload,now)).toBeNull();
 expect(filterMemoryRows(model.rows,'recent note')).toEqual([rows[0]]);
 expect(summarizeOwnerBrowserRecent(model,30,10500,10000,now)).toBeUndefined();
 const overview=summarizeOwnerBrowserRecent(model,30,10500,10000,now,true)!;
 expect(overview.items?.map(x=>[x.title,x.when])).toEqual(rows.map(r=>[r.text,rowDate(r)]));
 expect(overview.expiresAt).toBe(10500);
 expect(summarizeOwnerBrowserRecent(model,30,10000,10000,now,true)).toBeUndefined();
 expect(summarizeOwnerBrowserRecent(model,30,310001,10000,now,true)).toBeUndefined();
 expect(summarizeOwnerBrowserRecent(model,30,100000,10000,now,true)?.expiresAt).toBe(40000);
 // No records in the approved window is an empty eligible result, not disconnected.
 const empty={...payload,rows:[]};
 expect(decodeOwnerBrowserRecentRows(empty,30,now)?.rows).toEqual([]);
 expect(summarizeOwnerBrowserRecent(empty,30,20000,10000,now,true)?.value).toBe('0 memories');
 for(const bad of [
   null,{...payload,status:'approved'},{...payload,windowDays:7},{...payload,coverage:'other'},{...payload,_meta:{}},
   {...payload,observedAt:'2026-12-26T11:59:30Z'},{...payload,observedAt:'2026-12-26T12:00:02Z'},
   {...payload,rows:[...rows].reverse()},{...payload,rows:Array(6).fill(rows[0])},
   {...payload,rows:[{...rows[0],id:ids[0]}]},{...payload,rows:[{...rows[0],owner:'foreign'}]},
   {...payload,rows:[{...rows[0],createdAt:'2026-02-30T10:00:00Z'}]},
   {...payload,rows:[{...rows[0],createdAt:'2026-12-26T13:00:00Z'}]},
   {...payload,rows:[{...rows[0],createdAt:'2026-11-20T10:00:00Z'}]},
   {...payload,rows:[{...rows[0],text:'bad\u202e'}]},{...payload,rows:[{...rows[0],text:'x'.repeat(181)}]},
 ])expect(decodeOwnerBrowserRecentRows(bad,30,now)).toBeNull();
 // Distinct provider records can share both date/text. No client-side fake IDs or dedup.
 expect(decodeOwnerBrowserRecentRows({...payload,rows:[rows[0],rows[0]]},30,now)?.rows).toEqual([rows[0],rows[0]]);
});
