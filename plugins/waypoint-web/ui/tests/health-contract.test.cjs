/** Synthetic fixtures only; compile health-contract/example to an isolated CJS directory. */
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const build = process.env.HEALTH_TEST_BUILD;
if (!build) throw new Error('HEALTH_TEST_BUILD must point to the isolated compiled fixture');
const {
  disconnectedHealth, localHealthView, parseFictionalHealthExample, parseHealthReadScope, healthMetrics,
} = require(path.join(build,'health-contract.js'));
const {fictionalHealthExample: fixture} = require(path.join(build,'health-example.js'));
const clone = () => JSON.parse(JSON.stringify(fixture));
const scope = {metrics:['sleep'],fromDay:'2042-05-08',toDay:'2042-05-14',timeZone:'UTC'};

test('default view is disconnected; does not render stored or invented measurements',()=>{
  assert.equal(disconnectedHealth.kind,'disconnected');
  assert.equal(disconnectedHealth.connected,false);
  for(const metric of healthMetrics) assert.deepEqual(disconnectedHealth.readings[metric],{state:'disconnected'});
  assert.equal(localHealthView(false,fixture),disconnectedHealth);
  assert.equal(localHealthView(true,null),disconnectedHealth);
});

test('explicit fictional view remains disconnected from devices; seven synthetic days, no real source names',()=>{
  assert.ok(fixture);
  assert.equal(localHealthView(true,fixture).kind,'fictional');
  assert.equal(fixture.connected,false);
  assert.equal(fixture.synthetic,true);
  assert.equal(fixture.history.length,6);
  for(const row of [fixture.latest,...fixture.history]){
    assert.match(row.day,/^2042-/);
    for(const metric of healthMetrics){
      const r=row.readings[metric];
      if(r.state==='reported') assert.match(r.source,/^Example /);
    }
  }
  assert.equal(localHealthView(false,fixture).kind,'disconnected');
});

test('typed units and zero are preserved; pending and missing are not zero',()=>{
  assert.equal(fixture.latest.readings.sleep.unit,'min');
  assert.equal(fixture.latest.readings.recovery.unit,'percent');
  assert.equal(fixture.latest.readings.hrv.unit,'ms');
  assert.deepEqual(fixture.latest.readings.strain,{state:'pending'});
  const zero=fixture.history[0].readings.strain;
  assert.equal(zero.state,'reported'); assert.equal(zero.value,0); assert.equal(zero.unit,'score');
  assert.deepEqual(fixture.history[1].readings.hrv,{state:'missing'});
});

test('read scope validates explicit metric subset, short range and valid timezone',()=>{
  assert.deepEqual(parseHealthReadScope(scope),scope);
  assert.deepEqual(parseHealthReadScope({...scope,metrics:['hrv','strain'],timeZone:'America/New_York'}).metrics,['hrv','strain']);
  for(const bad of [
    {...scope,metrics:[]},{...scope,metrics:['sleep','sleep']},{...scope,metrics:['unrequested']},
    {...scope,toDay:'2042-05-15'},{...scope,fromDay:'2042-05-15'},
    {...scope,fromDay:'2042-02-30'},{...scope,timeZone:'invalid-zone'},
    {...scope,unrelated:'synthetic'},
  ]) assert.equal(parseHealthReadScope(bad),null);
});

test('local fixture parser will not admit a live or unverified provider payload',()=>{
  for(const delta of [{kind:'authorized-aggregate'},{connected:true},{synthetic:false},{opaqueProviderField:'synthetic'},{timeZone:'America/New_York'}]){
    const bad=Object.assign(clone(),delta);
    assert.equal(parseFictionalHealthExample(bad),null);
    assert.equal(localHealthView(true,parseFictionalHealthExample(bad)).kind,'disconnected');
  }
  const bad=clone();
  bad.latest.readings.sleep.source='Unverified example provider';
  assert.equal(parseFictionalHealthExample(bad),null);
});

test('fixture limits data shape, units, dates, scope, and reading scalars',()=>{
  const changes=[
    d=>{d.latest.readings.sleep.extra='synthetic';},
    d=>{d.latest.readings.sleep.unit='ms';},
    d=>{d.latest.readings.sleep.value=-1;},
    d=>{d.latest.readings.recovery.value=101;},
    d=>{d.history[0].readings.strain.value=22;},
    d=>{d.latest.readings.hrv.value=NaN;},
    d=>{d.latest.readings.hrv.measurement.at='2042-05-13T07:05:00Z';},
    d=>{d.latest.day='2042-05-15';},
    d=>{d.history[1].day=d.history[0].day;},
    d=>{d.scope.metrics=['sleep'];},
    d=>{d.history.pop();},
    d=>{d.latest.readings.strain.value=0;},
  ];
  for(const change of changes){const d=clone();change(d);assert.equal(parseFictionalHealthExample(d),null);}
});

test('invalid accessor data is rejected without evaluation',()=>{
  let evaluated=0; const d=clone();
  Object.defineProperty(d.latest.readings.sleep,'source',{enumerable:true,get(){evaluated++;return 'Example wearable A';}});
  assert.equal(parseFictionalHealthExample(d),null);
  assert.equal(evaluated,0);
});
