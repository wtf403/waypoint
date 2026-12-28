import {test,expect} from 'bun:test';
import {decodeNotebookLearning,decodePrivateNotebookResult,NOTEBOOK_LEARNING_ENABLED,notebookCoursesByDate,displayLearningDate,isDriveLink} from './web/apps-sdk-ui/src/learning-notebook';
const first={id:'a'.repeat(64),kind:'notebook',provider:'gemini-notebook',title:'Fictional notebook',createdAt:'2027-01-01T00:28:20.000Z',sourceCount:1,sourceCountTruncated:true,openUrl:'https://notebook.google.com/notebook/11111111-1111-4111-8111-111111111111',thumbnailKind:'notebook-placeholder'};
const second={...first,id:'b'.repeat(64),title:null,createdAt:null,sourceCount:0,sourceCountTruncated:false,openUrl:null};
const raw={schemaVersion:1,kind:'waypoint.notebook.learning',status:'ready',observedAt:'2027-01-01T00:30:00.000Z',expiresInMs:1000,courses:[second,first]};
test('preserve exact projected fields, null metadata, bounded monotonic expiry and creation date order',()=>{
 const p=decodeNotebookLearning(raw,20);expect(p.status).toBe('ready');if(p.status!=='ready')throw Error();
 expect(p.expiresAt).toBe(1020);expect(notebookCoursesByDate(p.courses).map(c=>c.id)).toEqual([first.id,second.id]);expect(p.courses[0].title).toBeNull();
 expect(p.courses[1].sourceCountTruncated).toBe(true);expect(displayLearningDate(first.createdAt)).not.toBeNull();expect(displayLearningDate('unknown')).toBeNull();
});
test('exact disconnected and unavailable statuses project no rows',()=>{
 const base={schemaVersion:1,kind:'waypoint.notebook.learning'};
 expect(decodeNotebookLearning({...base,status:'disconnected'},20)).toEqual({status:'disconnected'});
 expect(decodeNotebookLearning({...base,status:'unavailable',courses:[]},20)).toEqual({status:'unavailable'});
});
test('reject unexpected fields, unbounded, duplicated, unsafe or malformed projections',()=>{
 for(const value of [{...raw,sourceTitles:[]},{...raw,expiresInMs:300001},{...raw,expiresInMs:0},{...raw,courses:[first,first]},{...raw,courses:Array.from({length:13},(_,i)=>({...first,id:i.toString(16).padStart(64,'0')}))},...[
  {openUrl:'https://notebook.google.com.evil.invalid/notebook/11111111-1111-4111-8111-111111111111'},
  {openUrl:first.openUrl+'?token=fixture'}, {openUrl:'https://user@notebook.google.com/notebook/11111111-1111-4111-8111-111111111111'},
  {openUrl:'javascript:noop()'}, {thumbnailKind:'https://example.com/image.png'},{sourceCount:51},{sourceCount:-1},
  {createdAt:'2027-02-30T00:00:00.000Z'},{createdAt:'not a date'}, {title:'\u202espoof'}, {title:'x'.repeat(501)}, {rawProviderId:'fictional'}, {sourceCountTruncated:1}
 ].map(c=>({...raw,courses:[{...first,...c}]}))])expect(decodeNotebookLearning(value,20).status).toBe('unavailable');
});
test('Drive is purely a local metadata label, never arbitrary subdomain or network',()=>{
 expect(isDriveLink('https://drive.google.com/file/d/fictional/view')).toBe(true);
 expect(isDriveLink('https://docs.google.com/document/d/fictional/edit')).toBe(true);
 expect(isDriveLink('https://drive.google.com.evil.invalid/file/d/fictional')).toBe(false);
});

test('private Notebook envelope only; strict status/count, expiry and no public row fallback',()=>{
 expect(NOTEBOOK_LEARNING_ENABLED).toBe(false);
 const envelope={content:[],structuredContent:{status:'ready',count:2},_meta:{notebookLearningV1:raw}};
 expect(decodePrivateNotebookResult(envelope,20,30).status).toBe('ready');
 for(const invalid of [
  {...envelope,content:[{type:'text',text:'Fictional notebook title'}]},
  {...envelope,structuredContent:raw},
  {...envelope,structuredContent:{status:'ready',count:1}},
  {...envelope,structuredContent:{status:'ready',count:2,title:'Fictional private title'}},
  {...envelope,_meta:{notebookLearningV1:raw,unexpected:'text'}},
  {...envelope,_meta:{notebookLearningV1:{...raw,sourceTitles:[]}}},
  {...envelope,isError:true},
  raw,
 ])expect(decodePrivateNotebookResult(invalid,20,30)).toEqual({status:'unavailable'});
 expect(decodePrivateNotebookResult(envelope,20,1020)).toEqual({status:'unavailable'});
 const disconnected={content:[],structuredContent:{status:'disconnected',count:0},_meta:{notebookLearningV1:{schemaVersion:1,kind:'waypoint.notebook.learning',status:'disconnected'}}};
 expect(decodePrivateNotebookResult(disconnected,20,30)).toEqual({status:'disconnected'});
});
