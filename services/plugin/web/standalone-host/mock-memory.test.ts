// Test in the isolated demo source copy, where the normal UI decoder lives.
import {expect,test} from 'bun:test';
import {addMockMemory,initialMockMemory,mockMemoryRecent,mockMemoryTile} from './mock-memory';
import {rowDate} from './memory-selected';

const now=Date.parse('2026-12-26T12:00:00Z');
test('Home and detail project the same five newest fictional rows and dates',()=>{
 const data=initialMockMemory(now),home=mockMemoryTile(data,now,100),detail=mockMemoryRecent(data,now)!;
 expect(home.items?.length).toBe(7);expect(detail.rows.length).toBe(5);
 expect(home.items?.slice(0,5).map(x=>[x.title,x.when])).toEqual(detail.rows.map(row=>[row.text,rowDate(row)]));
});
test('one local addition appears first in each projection with a stable new ID',()=>{
 const before=initialMockMemory(now),next=addMockMemory(before,'New fictional note',now);
 expect(next).not.toBe(before);expect(before.rows.length).toBe(7);expect(next.rows.length).toBe(8);
 const home=mockMemoryTile(next,now,100),detail=mockMemoryRecent(next,now)!;
 expect(home.items?.[0].title).toBe('New fictional note');expect(detail.rows[0].text).toBe('New fictional note');
 expect(home.items?.[0].when).toBe(rowDate(detail.rows[0]));
 expect(detail.rows[0].id).not.toBe(before.rows[0].id);
 expect(detail.rows.length).toBe(5);
});
test('no fake remote fetch or unsupported capture; normalized link is just a local reference',()=>{
 const data=initialMockMemory(now);
 for(const rejected of ['', 'http://example.com', 'https://example.com/?q=x', 'a'.repeat(181)])expect(addMockMemory(data,rejected,now)).toBe(data);
 const added=addMockMemory(data,'https://example.com/fictional',now);
 expect(added.rows[0].text).toBe('Link reference (content not fetched): https://example.com/fictional');
});
test('fixture remains bounded, unique, newest-first and same-window in both views',()=>{
 let data=initialMockMemory(now);
 for(let n=0;n<40;n++)data=addMockMemory(data,'Fictional note '+n,now+n);
 expect(data.rows.length).toBe(30);expect(new Set(data.rows.map(row=>row.id)).size).toBe(30);
 const later=now+100;
 const home=mockMemoryTile(data,later,100),detail=mockMemoryRecent(data,later)!;
 expect(home.items?.slice(0,5).map(x=>[x.title,x.when])).toEqual(detail.rows.map(row=>[row.text,rowDate(row)]));
 expect(detail.rows[0].text).toBe('Fictional note 39');
 expect(mockMemoryTile(data,now+31*86400000,100).items?.length).toBe(0);
 expect(mockMemoryRecent(data,now+31*86400000)?.rows.length).toBe(0);
});
