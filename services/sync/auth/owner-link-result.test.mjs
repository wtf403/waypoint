import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {generateKeyPair,SignJWT} from 'jose';
import {createNativeAppleRoute} from './native-apple-route.mjs';
import {createPersistentNativeAppleAdapters} from './native-apple-store.mjs';
import {APPLE_ISSUER,NATIVE_SCOPE} from './native-apple-policy.mjs';

const ORIGIN='https://waypoint.403.wtf', AUD='com.wtf403.waypoint';
const A='fictional-apple-subject-a', B='fictional-apple-subject-b', OWNER='fictional-owner';
const authority=Object.freeze({fixture:true});
const {privateKey,publicKey}=await generateKeyPair('RS256');
const {privateKey:wrongKey}=await generateKeyPair('RS256');
const exactId=/^[A-Za-z0-9_-]{43}$/;

async function fixture(t,options={}) {
 const db=new DatabaseSync(':memory:');
 let now=1_800_000_000,seq=0,ownerActive=true;
 const provider=new Map();
 const clock=()=>now;
 const keys=async header=>{
   assert.equal(header.kid,'fixture-kid');
   return publicKey;
 };
 const mint=async(subject,{nonce,key=privateKey,iat=now,exp=now+300}={})=>{
   const payload=nonce===undefined?{}:{nonce};
   return new SignJWT(payload).setProtectedHeader({alg:'RS256',kid:'fixture-kid'})
     .setIssuer(APPLE_ISSUER).setAudience(AUD).setSubject(subject)
     .setIssuedAt(iat).setExpirationTime(exp).sign(key);
 };
 const adapters=createPersistentNativeAppleAdapters({
   database:db,ownerSubject:OWNER,audience:AUD,storageKey:Buffer.alloc(32,4),
   appleClient:{exchangeCode:async({authorizationCode,audience})=>{
     assert.equal(audience,AUD);
     const identityToken=provider.get(authorizationCode);
     if(!identityToken)throw Error('fixture rejected code');
     return {identityToken,refreshToken:'fictional-provider-refresh'};
   }},
   authorizeOwnerApproval:async(a,d)=>a===authority&&d.ownerSubject===OWNER&&['inspect-pending','approve-link','disable-binding'].includes(d.action),
   verifyOwnerActive:async()=>ownerActive,renewalEnabled:true,clock,
 });
 const wired=options.override?{...adapters,...options.override(adapters)}:adapters;
 const route=createNativeAppleRoute({enabled:true,renewalEnabled:true,audience:AUD,keys,adapters:wired,clock});
 t.after(()=>db.close());
 const path=(name,v2=true)=>'/api/native/apple/'+(v2?'v2/':'')+name;
 async function post(name,body,{v2=true,cookie}={}){
   const rawPath=path(name,v2);
   return route(new Request(ORIGIN+rawPath,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}),
     {rawPath,authorizationValues:[],cookieValues:cookie?[cookie]:[],contentTypes:['application/json']});
 }
 async function begin(v2=true) {
   const r=await post('challenge',{}, {v2});
   assert.equal(r.status,200);
   return {body:await r.json(),cookie:r.headers.get('set-cookie').split(';')[0],v2};
 }
 async function prepare(beginning,subject=A,options={}){
   const {body}=beginning;
   const code=options.code??'fixture-code-'+(++seq);
   provider.set(code,await mint(options.providerSubject??subject,{key:options.providerKey??privateKey}));
   const identityToken=await mint(subject,{nonce:options.nonce??body.nonce,key:options.deviceKey??privateKey});
   return {challengeId:body.challengeId,identityToken,authorizationCode:code,state:body.state,user:options.user??subject};
 }
 async function exchange(beginning,body){
   return post('exchange',body,{v2:beginning.v2,cookie:beginning.cookie});
 }
 async function attempt(subject=A,options={}){
   const ch=await begin(options.v2!==false);
   const body=await prepare(ch,subject,options);
   const r=await exchange(ch,body);
   return {ch,r};
 }
 const count=table=>db.prepare('SELECT COUNT(*) AS n FROM '+table).get().n; // fictional tables only
 return {db,adapters,attempt,begin,prepare,exchange,post,count,clock,advance:n=>now+=n,deactivate:()=>ownerActive=false};
}
async function linkResult(r,expectedId,expectedExpiry){
 assert.equal(r.status,409);
 assert.match(r.headers.get('content-type'),/^application\/json/);
 assert.equal(r.headers.get('cache-control'),'private, no-store');
 assert.match(r.headers.get('set-cookie'),/^__Host-waypoint-native=;.*Max-Age=0/);
 const value=await r.json();
 assert.deepEqual(Object.keys(value).sort(),['error','expiresAt','requestId']);
 assert.equal(value.error,'owner_link_required');
 assert.match(value.requestId,exactId);
 if(expectedId)assert.equal(value.requestId,expectedId);
 if(expectedExpiry)assert.equal(value.expiresAt,expectedExpiry);
 assert(!JSON.stringify(value).includes('fictional-apple-subject'));
 return value;
}
async function denied(r) {
 assert.equal(r.status,401);
 assert.equal(await r.text(),'');
}
function notLinked(f){
 assert.equal(f.count('wp_native_binding'),0);
 assert.equal(f.count('wp_native_session'),0);
 assert.equal(f.count('wp_native_refresh_family'),0);
 assert.equal(f.count('wp_native_stage'),0);
}

test('first verified V2 attempt returns exact pending ID and expiry, no session or stage',async t=>{
 const f=await fixture(t);
 const {ch,r}=await f.attempt();
 const result=await linkResult(r,ch.body.challengeId,new Date((f.clock()+600)*1000).toISOString());
 assert.equal(f.count('wp_native_pending'),1);
 assert.deepEqual((await f.adapters.listPendingOwnerLinks(authority)).map(x=>({id:x.requestId,approved:x.approved})),[{id:result.requestId,approved:false}]);
 notLinked(f);
});

test('verified repeat retains first pending ID/expiry, not new challenge',async t=>{
 const f=await fixture(t);
 const first=await f.attempt(), pending=await linkResult(first.r,first.ch.body.challengeId);
 f.advance(530);
 const second=await f.attempt();
 assert.notEqual(second.ch.body.challengeId,pending.requestId);
 await linkResult(second.r,pending.requestId,pending.expiresAt);
 assert.equal(f.count('wp_native_pending'),1);notLinked(f);
});

test('expired pending is replaced with fresh verified request, old approval fails',async t=>{
 const f=await fixture(t);const first=await f.attempt(),p=await linkResult(first.r);
 f.advance(601);
 const second=await f.attempt();
 const next=await linkResult(second.r,second.ch.body.challengeId,new Date((f.clock()+600)*1000).toISOString());
 assert.notEqual(p.requestId,next.requestId);
 assert.equal(await f.adapters.approvePendingOwnerLink(p.requestId,authority),false);
 assert.equal(f.count('wp_native_pending'),1);notLinked(f);
});

test('concurrent same-subject verified exchanges return same retained request',async t=>{
 const f=await fixture(t);
 const c1=await f.begin(),c2=await f.begin();
 const b1=await f.prepare(c1),b2=await f.prepare(c2);
 const [a,b]=await Promise.all([f.exchange(c1,b1),f.exchange(c2,b2)]);
 const first=await linkResult(a),second=await linkResult(b);
 assert.equal(first.requestId,second.requestId);
 assert.equal(first.expiresAt,second.expiresAt);
 assert([c1.body.challengeId,c2.body.challengeId].includes(first.requestId));
 assert.equal(f.count('wp_native_pending'),1);notLinked(f);
});

test('one exact explicit approval, then same verified subject binds, wrong subject denied; refresh intact',async t=>{
 const f=await fixture(t);
 const a=await f.attempt(A),p=await linkResult(a.r);
 const b=await f.attempt(B),q=await linkResult(b.r,b.ch.body.challengeId);
 assert.notEqual(p.requestId,q.requestId);
 notLinked(f);
 await assert.rejects(f.adapters.approvePendingOwnerLink(p.requestId,{}));
 assert.equal(await f.adapters.approvePendingOwnerLink('x'.repeat(43),authority),false);
 assert.equal(await f.adapters.approvePendingOwnerLink(p.requestId,authority),true);
 assert.equal(await f.adapters.approvePendingOwnerLink(q.requestId,authority),false);
 // A different valid subject may neither retrieve the approved request nor bind.
 await denied((await f.attempt(B)).r);
 assert.equal(f.count('wp_native_binding'),0);
 const next=await f.attempt(A);assert.equal(next.r.status,200);
 const session=await next.r.json();
 assert.equal(session.scope,NATIVE_SCOPE);assert.equal(session.tokenType,'Bearer');
 assert.match(session.accessToken,/^wpn_[A-Za-z0-9_-]{43}$/);assert.match(session.refreshToken,/^wpr_[A-Za-z0-9_-]{43}$/);
 assert.equal(f.count('wp_native_binding'),1);assert.equal(f.count('wp_native_stage'),0);
 assert.equal(await f.adapters.approvePendingOwnerLink(p.requestId,authority),false);
 await denied((await f.attempt(B)).r);
 const refresh=await f.post('refresh',{refreshToken:session.refreshToken});
 assert.equal(refresh.status,200);const rotated=await refresh.json();
 assert.match(rotated.refreshToken,/^wpr_[A-Za-z0-9_-]{43}$/);
 assert.equal(await f.adapters.verifyNativeSession(['Bearer '+session.accessToken]),null);
 const revoke=await f.post('revoke',{refreshToken:rotated.refreshToken});assert.equal(revoke.status,204);
 assert.equal(await f.adapters.verifyNativeSession(['Bearer '+rotated.accessToken]),null);
});

test('unverified device signature, caller subject mismatch, nonce mismatch, provider subject/signature mismatch remain empty 401',async t=>{
 const f=await fixture(t);
 for(const options of [{deviceKey:wrongKey},{user:B},{nonce:'x'.repeat(43)},{providerSubject:B},{providerKey:wrongKey}]){
  await denied((await f.attempt(A,options)).r);
  assert.equal(f.count('wp_native_pending'),0);notLinked(f);
 }
});

test('replayed challenge/code and missing cookie cannot retrieve pending ID',async t=>{
 const f=await fixture(t);
 const c=await f.begin(),body=await f.prepare(c);
 await linkResult(await f.exchange(c,body));
 await denied(await f.exchange(c,body));
 await denied(await f.post('exchange',body));
 const second=await f.begin(),duplicate=await f.prepare(second,A,{code:body.authorizationCode});
 await denied(await f.exchange(second,duplicate));
 assert.equal(f.count('wp_native_pending'),1);notLinked(f);
});

test('legacy V1 owner-link failure stays empty401, V2 reports exact existing pending',async t=>{
 const f=await fixture(t);
 const first=await f.attempt(A,{v2:false});
 await denied(first.r);notLinked(f);
 assert.equal(f.count('wp_native_pending'),1);
 const second=await f.attempt(A);
 await linkResult(second.r,first.ch.body.challengeId);
});

test('inactive independently authenticated owner does not receive pending or typed link',async t=>{
 const f=await fixture(t);f.deactivate();
 await denied((await f.attempt()).r);
 assert.equal(f.count('wp_native_pending'),0);notLinked(f);
});

test('malformed trusted-adapter typed result cannot disclose surplus fields or invalid expiry',async t=>{
 for(const marker of [
   {kind:'owner_link_required',requestId:'q'.repeat(43),expiresAt:1_800_000_600,unexpected:'private'},
   {kind:'owner_link_required',requestId:'q'.repeat(42),expiresAt:1_800_000_600},
   {kind:'owner_link_required',requestId:'q'.repeat(43),expiresAt:1_800_000_601},
   {kind:'owner_link_required',requestId:'q'.repeat(43),expiresAt:1_800_000_000}
 ]){
  const f=await fixture(t,{override:()=>({commitOwnerBindingAndSession:async()=>marker})});
  await denied((await f.attempt()).r);
  notLinked(f);
 }
});

test('failed encrypted stage cleanup never emits owner-link-required result',async t=>{
 const f=await fixture(t,{override:()=>({abortStage:async()=>{throw Error('fixture cleanup failure');}})});
 await denied((await f.attempt()).r);
 assert.equal(f.count('wp_native_binding'),0);assert.equal(f.count('wp_native_session'),0);
});

test('disabled route remains invisible',async()=>{
 const route=createNativeAppleRoute({enabled:false});
 const r=await route(new Request(ORIGIN+'/api/native/apple/v2/challenge',{method:'POST'}));
 assert.equal(r.status,404);
});
