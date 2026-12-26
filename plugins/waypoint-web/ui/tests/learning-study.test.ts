import {test,expect} from 'bun:test';
import {decodeStudyPlans,createDraftStudyPlan,studyProgress,studyResourceUrl} from '../src/learning-study-contract';
import {decodeLearningSnapshot} from '../src/learning-contract';
const refs={folders:[{id:'f1',title:'Fixture',version:1},{id:'f2',title:'Another fixture',version:1}],
  items:[{id:'i1',folderId:'f1',kind:'course',title:'Fictional course',url:'https://example.invalid/course',version:1},
  {id:'i2',folderId:'f2',kind:'link',title:'Fictional notes',url:'https://example.invalid/notes',version:1}]};
const plan={id:'plan1',folderId:'f1',topic:'Fixture topic',outcome:'Fixture outcome',version:1,
  steps:[{id:'step1',title:'First step',estimatedMinutes:20,state:'completed',resourceIds:['i1']},
          {id:'step2',title:'Second step',estimatedMinutes:null,state:'unknown',resourceIds:[]}]};
const now=100;
const v1={schemaVersion:1,status:'ready',observedAt:'2026-12-26T00:00:00Z',expiresInMs:5000,...refs};
const v2={...v1,schemaVersion:2,plans:[plan]};
test('v1 read compatibility: no plan/progress data inferred',()=>{
  const result=decodeLearningSnapshot(v1,now);expect(result?.expiresAt).toBe(5100);expect(result?.plans).toBeUndefined();
  expect(decodeLearningSnapshot({...v1,plans:[plan]},now)).toBeNull();
  for(const bad of [{...v1,folders:[{...refs.folders[0],title:null}]},{...v1,items:[{...refs.items[0],title:null}]},{...v1,items:[{...refs.items[0],url:null}]}])expect(decodeLearningSnapshot(bad,now)).toBeNull();
});
test('v2 strictly validates selected folder and resource references; no data fetch',()=>{
  const r=decodeLearningSnapshot(v2,now);expect(r?.plans?.[0].steps[0].resourceIds).toEqual(['i1']);
  expect(studyProgress(r!.plans![0].steps)).toEqual({complete:1,unknown:1,total:2,percent:null});
  expect(decodeLearningSnapshot({...v2,plans:[]},now)?.plans).toEqual([]);
});
test('unknown/malformed states and duplicated or cross-folder references fail closed',()=>{
  const invalid=[
    {...plan,folderId:'unknown'},
    {...plan,topic:'  '},
    {...plan,steps:[{...plan.steps[0],state:'guessed'}]},
    {...plan,steps:[{...plan.steps[0],estimatedMinutes:-1}]},
    {...plan,steps:[{...plan.steps[0],resourceIds:['i2']}]},
    {...plan,steps:[{...plan.steps[0],resourceIds:['i1','i1']}]},
    {...plan,steps:[{...plan.steps[0],resourceIds:['missing']}]},
    {...plan,steps:[{...plan.steps[0],unexpected:'field'}]},
    {...plan,steps:[plan.steps[0],plan.steps[0]]},
    {...plan,providerAccount:'never accept'}];
  for(const x of invalid)expect(decodeStudyPlans([x],refs)).toBeNull();
  expect(decodeStudyPlans([plan,plan],refs)).toBeNull();
  expect(decodeStudyPlans(Array.from({length:101},(_,i)=>({...plan,id:'p'+i})),refs)).toBeNull();
  expect(decodeStudyPlans([{...plan,steps:Array.from({length:41},(_,i)=>({...plan.steps[0],id:'s'+i}))}],refs)).toBeNull();
  expect(decodeLearningSnapshot({...v2,expiresInMs:900001},now)).toBeNull();
});
test('progress denominator remains unknown if evidence missing',()=>{
  expect(studyProgress([]).percent).toBeNull();
  expect(studyProgress([{state:'unknown'}]).percent).toBeNull();
  expect(studyProgress([{state:'completed'},{state:'not_started'}])).toEqual({complete:1,unknown:0,total:2,percent:50});
  expect(studyProgress([{state:'not_started'}]).percent).toBe(0);
});
test('resource links display only, no credentials/query/fragment or unsafe scheme',()=>{
  for(const url of ['https://a:b@example.invalid/r','http://example.invalid','javascript:alert(1)','https://example.invalid/r?token=fictional','https://example.invalid/#fragment','https://example.invalid/\\x','https://example.invalid/a b'])expect(studyResourceUrl(url)).toBeNull();
  expect(studyResourceUrl('https://example.invalid/notes')).toBe('https://example.invalid/notes');
  expect(decodeLearningSnapshot({...v2,items:[{...refs.items[0],url:'https://example.invalid/r?test=one'}]},now)).toBeNull();
});
test('unsaved drafts only from explicit user input; no tracking or implied provider progress',()=>{
  const input={topic:'Synthetic topic',outcome:'Explain concept',minutes:'45',resourceTitle:'My fixture notes',resourceUrl:'https://example.invalid/notes'};
  const draft=createDraftStudyPlan(input)!;
  expect(draft.minutes).toBe(45);expect(draft.steps.reduce((n,s)=>n+s.estimatedMinutes,0)).toBe(45);
  expect(draft.resources).toEqual([{title:'My fixture notes',url:'https://example.invalid/notes'}]);
  for(const delta of [{topic:''},{outcome:''},{minutes:'14'},{minutes:'241'},{minutes:'15.5'},{resourceTitle:''},{resourceUrl:'https://user:pass@example.invalid'}])expect(createDraftStudyPlan({...input,...delta})).toBeNull();
  expect(createDraftStudyPlan({...input,resourceTitle:'',resourceUrl:''})?.resources).toEqual([]);
});

import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {RecordedStudyPlans} from '../src/LearningStudyPlan';
test('read-only recorded view displays only supplied evidence, no links/action or invented progress',()=>{
  const r=decodeLearningSnapshot(v2,now)!;
  const rendered=renderToStaticMarkup(createElement(RecordedStudyPlans,{plans:r.plans,items:r.items}));
  expect(rendered).toContain('1 of 2 steps recorded complete');
  expect(rendered).toContain('1 not recorded');
  expect(rendered).toContain('Fictional course');
  expect(rendered).toContain('Recorded progress · read-only');
  expect(rendered).not.toContain('<progress');
  expect(rendered).not.toContain('<a ');
  expect(rendered).not.toContain('<button');
  const unknown=renderToStaticMarkup(createElement(RecordedStudyPlans,{plans:undefined,items:[]}));
  expect(unknown).toContain('aren&#x27;t available');
  expect(unknown).not.toContain('%');
});
