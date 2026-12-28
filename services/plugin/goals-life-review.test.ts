import {test,expect} from 'bun:test';
import {decodeLifeProjection,lifeAreas,lifeRadarModel,projectSelectedLifeAreas} from './web/apps-sdk-ui/src/goals-life';
const ratings=Object.fromEntries(lifeAreas.map(([id],i)=>[id,i===0?7:null]));
const fixture={schemaVersion:1,kind:'waypoint.goals.life-areas',status:'ready',review:{date:'2027-01-01',ratings},plans:[{goalId:1,areaId:'learning',horizon:'multi-year'}]};
test('accept exact owner-rated partial wheel and plan',()=>expect(decodeLifeProjection(fixture)?.review?.ratings.health).toBe(7));
test('null is missing, no fake zero or out-of-range score',()=>{
 expect(decodeLifeProjection({...fixture,review:null})?.review).toBeNull();
 for(const score of [0,11,2.5,true,'8'])expect(decodeLifeProjection({...fixture,review:{...fixture.review,ratings:{...ratings,health:score}}})).toBeNull();
});
test('unknown areas, duplicate goals, untrusted horizons, and impossible dates denied',()=>{
 expect(decodeLifeProjection({...fixture,review:{...fixture.review,date:'2027-02-30'}})).toBeNull();
 expect(decodeLifeProjection({...fixture,review:{...fixture.review,ratings:{...ratings,other:8}}})).toBeNull();
 expect(decodeLifeProjection({...fixture,plans:[...fixture.plans,...fixture.plans]})).toBeNull();
 expect(decodeLifeProjection({...fixture,plans:[{goalId:1,areaId:'secret',horizon:'multi-year'}]})).toBeNull();
 expect(decodeLifeProjection({...fixture,plans:[{goalId:1,areaId:'health',horizon:'soon'}]})).toBeNull();
});

test('a selected dated life review and plan cannot change after validated wire mutation',()=>{
 const raw=structuredClone(fixture);
 const model=decodeLifeProjection(raw)!;
 raw.review.ratings.health=10;raw.plans[0].horizon='near';
 expect(model.review?.ratings.health).toBe(7);
 expect(model.plans[0].horizon).toBe('multi-year');
 expect(Object.isFrozen(model.review)).toBe(true);
 expect(Object.isFrozen(model.review?.ratings)).toBe(true);
 expect(Object.isFrozen(model.plans)).toBe(true);
 expect(Object.isFrozen(model.plans[0])).toBe(true);
 // The pure selected-read projection is off unless a future verified gateway selects it.
 expect(projectSelectedLifeAreas(raw)).toBeNull();
 expect(projectSelectedLifeAreas({...raw,review:{...raw.review,ratings:{...raw.review.ratings,mind:0}}},'owner-selected')).toBeNull();
 const selected=projectSelectedLifeAreas({...raw,review:{...raw.review,ratings:{...raw.review.ratings,mind:6,purpose:5}}},'owner-selected')!;
 const radar=lifeRadarModel(selected.review);
 expect(radar.values[0]).toBe(10);expect(radar.values[2]).toBeNull();
 expect(radar.complete).toBe(false);expect(radar.adjacent[0]).toBe(true);expect(radar.adjacent[1]).toBe(false);expect(radar.adjacent[11]).toBe(true);
 expect(lifeRadarModel(null).values.every(v=>v===null)).toBe(true);
 expect(lifeRadarModel(null).adjacent.some(Boolean)).toBe(false);
});
