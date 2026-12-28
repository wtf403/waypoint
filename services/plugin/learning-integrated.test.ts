import {test,expect} from 'bun:test';
import {decodeLearningSnapshot,learningUrl,learningTitle} from './web/apps-sdk-ui/src/learning-contract';
import {decode} from './web/apps-sdk-ui/src/contracts';
import {readFileSync} from 'node:fs';
const input={schemaVersion:1,status:'ready',observedAt:'2027-03-08T15:00:00Z',expiresInMs:1000,folders:[{id:'folder-1',title:'Fictional',version:0}],items:[{id:'item-1',folderId:'folder-1',kind:'course',title:'Fictional study',url:'https://example.com/course',version:0}]};
test('strict library accepts only bounded selected data; unknown graph and URL denied',()=>{
 const now=performance.now();expect(decodeLearningSnapshot(input,now)?.expiresAt).toBe(now+1000);
 for(const url of ['javascript:alert(1)','file:///private','http://example.com','https://user:pass@example.com','https://example.com/a b','https://example.com/\\x'])expect(learningUrl(url)).toBe(null);
 expect(learningTitle('  ')).toBe(null);expect(decodeLearningSnapshot({...input,items:[{...input.items[0],folderId:'unknown'}]},now)).toBe(null);
 expect(decodeLearningSnapshot({...input,items:[input.items[0],input.items[0]]},now)).toBe(null);
});
test('exact schema decodes but shipping host activation is default-off',()=>{
 expect(decode('learning',input).status).toBe('ready');
 const src=readFileSync('web/apps-sdk-ui/src/learning-contract.ts','utf8');expect(src.includes("LEARNING_ACCESS: LearningAccess = 'off'")).toBe(true);
 const app=readFileSync('web/apps-sdk-ui/src/App.tsx','utf8');expect(app.includes("view==='learning'?<Learning snapshot={result.learning}")).toBe(true);
});
