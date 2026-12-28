import test from 'node:test';
import assert from 'node:assert/strict';
import {createHmac} from 'node:crypto';
import {createRecentBridge, makeRequestFrame,openResponseFrame} from './bridge.mjs';
const now=1700000000,key=Buffer.alloc(32,42);
const request={version:1,audience:'waypoint-mem0-recent-v1',channel:'read',action:'recent',nonce:'n'.repeat(43),issuedAt:now,expiresAt:now+30,payload:{}};
function envelope(result,over={},secret=key){
 const value={version:1,audience:request.audience,channel:'read',nonce:request.nonce,issuedAt:now,result,...over};
 const raw=Buffer.from(JSON.stringify(value));
 const mac=createHmac('sha256',secret).update('waypoint-mem0-recent-v1\0read\0response\0').update(raw).digest('base64url');
 const body=Buffer.from(JSON.stringify({body:raw.toString('base64url'),mac})),header=Buffer.alloc(4);header.writeUInt32BE(body.length);
 return Buffer.concat([header,body]);
}
test('default inactive before reading policy or keys',async()=>{
 const a=createRecentBridge({policy:new Proxy({},{get(){throw Error('no access')}})});assert(!a.available);
 assert.equal(await a.control.approve({}),false);assert.deepEqual(await a.read({}),{status:'unavailable'});
});
test('request bounded and response HMAC/nonce/audience/direction enforced',()=>{
 assert.equal(makeRequestFrame(request,'read',key).readUInt32BE(0),makeRequestFrame(request,'read',key).length-4);
 const frame=envelope({status:'unavailable'});assert.deepEqual(openResponseFrame(frame,'read',key,request,now),{status:'unavailable'});
 for(const bad of [envelope({status:'unavailable'},{nonce:'x'.repeat(43)}),envelope({status:'unavailable'},{audience:'wrong'}),envelope({status:'unavailable'},{},Buffer.alloc(32,7)),Buffer.concat([frame,Buffer.from('x')]),frame.subarray(0,-1)]){
    assert.throws(()=>openResponseFrame(bad,'read',key,request,now));
 }
 assert.throws(()=>openResponseFrame(frame,'control',key,request,now));
 assert.throws(()=>openResponseFrame(frame,'read',key,request,now+30));
});
test('bounded exact ready row metadata and text, no vectors/raw provider fields',()=>{
 const value={status:'ready',rows:[{id:'00000000-0000-4000-8000-000000000001',createdAt:'2023-11-14T22:12:20.000000Z',text:'fictional'}],
   windowDays:30,observedAt:'2023-11-14T22:13:20.000000Z'};
 assert.deepEqual(openResponseFrame(envelope(value),'read',key,request,now),value);
 assert.throws(()=>openResponseFrame(envelope({...value,vectors:[1]}),'read',key,request,now));
 assert.throws(()=>openResponseFrame(envelope({...value,rows:[{...value.rows[0],owner:'foreign'}]}),'read',key,request,now));
 assert.throws(()=>openResponseFrame(envelope({...value,rows:[{...value.rows[0],text:'a'.repeat(181)}]}),'read',key,request,now));
});
