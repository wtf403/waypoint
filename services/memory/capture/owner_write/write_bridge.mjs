// Separate fixed AF_UNIX write bridge for explicit first-party consent.
// No provider credential file, general socket, model tool or network fallback.
import net from 'node:net';
import {lstatSync,realpathSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {createHmac,timingSafeEqual} from 'node:crypto';
export const SCOPE='memory.ingest_explicit';
const AUD='waypoint-mem0-capture-v1',DOMAIN=Buffer.from(AUD+'\0'),PATH='/run/mem0-capture',NAME='write.sock';
const REQUEST_MAX=8192,RESPONSE_MAX=1024;
const exact=(v,k)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===k.length&&k.every(x=>Object.hasOwn(v,x));
const nonce=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{43}$/.test(x);
const opaque=x=>typeof x==='string'&&/^[-A-Za-z0-9_.:]{1,128}$/.test(x);
const integer=x=>Number.isSafeInteger(x)&&x>0;
const key=x=>Buffer.isBuffer(x)&&x.length===32;
const requireThat=x=>{if(!x)throw Error('Memory capture unavailable')};
const unavailable=()=>({status:'unavailable',count:0}),uncertain=()=>({status:'uncertain',count:0});
const sec=x=>Math.floor(x/1000);
export function captureResult(v){
 if(exact(v,['status','count'])&&((v.status==='saved'&&v.count===1)||(['denied','uncertain','unavailable'].includes(v.status)&&v.count===0)))return {status:v.status,count:v.count};
 return uncertain();
}
function mac(k,direction,raw){requireThat(key(k)&&['request','response'].includes(direction));return createHmac('sha256',k).update(DOMAIN).update(direction+'\0').update(raw).digest();}
function b64(v){requireThat(typeof v==='string'&&/^[A-Za-z0-9_-]+$/.test(v));const b=Buffer.from(v,'base64url');requireThat(b.toString('base64url')===v);return b}
function canonical(raw){const s=new TextDecoder('utf-8',{fatal:true}).decode(raw),v=JSON.parse(s);requireThat(v!==null&&typeof v==='object'&&!Array.isArray(v)&&JSON.stringify(v)===s);return v}
export function makeWriteFrame(request,k){
 const raw=Buffer.from(JSON.stringify(request),'utf8');
 const body=Buffer.from(JSON.stringify({body:raw.toString('base64url'),mac:mac(k,'request',raw).toString('base64url')}));
 requireThat(body.length>0&&body.length<=REQUEST_MAX);
 const h=Buffer.alloc(4);h.writeUInt32BE(body.length);return Buffer.concat([h,body]);
}
export function openWriteResponse(frame,k,req,now){
 requireThat(Buffer.isBuffer(frame)&&frame.length>4&&frame.length<=RESPONSE_MAX+4&&frame.readUInt32BE(0)===frame.length-4);
 const outer=canonical(frame.subarray(4));requireThat(exact(outer,['body','mac'])&&nonce(outer.mac));
 const raw=b64(outer.body),digest=b64(outer.mac),expected=mac(k,'response',raw);
 requireThat(digest.length===expected.length&&timingSafeEqual(digest,expected));
 const value=canonical(raw);
 requireThat(exact(value,['version','audience','nonce','issuedAt','result'])&&value.version===1&&value.audience===AUD&&value.nonce===req.nonce&&
  integer(value.issuedAt)&&req.issuedAt<=value.issuedAt&&value.issuedAt<=now+1&&value.issuedAt<req.expiresAt&&now<req.expiresAt);
 return captureResult(value.result);
}
const statId=s=>[s.dev,s.ino].join(':');
function pathIdentity(p){
 const parent=lstatSync(p.directory,{bigint:true});
 requireThat(realpathSync(p.directory)===p.directory&&parent.isDirectory()&&!parent.isSymbolicLink()&&parent.uid===BigInt(p.providerUid)&&parent.gid===BigInt(p.bridgeGid)&&(parent.mode&0o7777n)===0o2750n);
 const path=join(p.directory,NAME),st=lstatSync(path,{bigint:true});
 requireThat(st.isSocket()&&!st.isSymbolicLink()&&st.nlink===1n&&st.uid===BigInt(p.providerUid)&&st.gid===BigInt(p.bridgeGid)&&(st.mode&0o7777n)===0o660n);
 return {path,parent:statId(parent),socket:statId(st)};
}
const same=(a,b)=>a.path===b.path&&a.parent===b.parent&&a.socket===b.socket;
async function exchange(policy,frame){
 const before=pathIdentity(policy);
 return new Promise((resolveResult,reject)=>{
  let done=false,total=0,expected=null,parts=[];
  const socket=net.createConnection({path:before.path,allowHalfOpen:true});
  const finish=(value,failed=false)=>{if(done)return;done=true;clearTimeout(timer);socket.destroy();failed?reject(Error('Memory capture unavailable')):resolveResult(value)};
  const timer=setTimeout(()=>finish(null,true),9000);
  socket.once('error',()=>finish(null,true));socket.once('close',()=>{if(!done)finish(null,true)});
  socket.once('connect',()=>{try{requireThat(same(before,pathIdentity(policy)));socket.end(frame)}catch{finish(null,true)}});
  socket.on('data',chunk=>{if(done)return;try{total+=chunk.length;requireThat(total<=4+RESPONSE_MAX);parts.push(chunk);
   if(expected===null&&total>=4){expected=Buffer.concat(parts,total).readUInt32BE(0)+4;requireThat(expected>4&&expected<=4+RESPONSE_MAX)}
   if(expected!==null)requireThat(total<=expected);
  }catch{finish(null,true)}});
  socket.once('end',()=>{try{requireThat(expected!==null&&total===expected&&same(before,pathIdentity(policy)));finish(Buffer.concat(parts,total))}catch{finish(null,true)}});
 });
}
function policyOK(p,expected){
 return exact(p,['directory','providerUid','bridgeGid','authUid','authGid','accountRef','bindingRef'])&&
  p.directory===expected&&typeof p.directory==='string'&&resolve(p.directory)===p.directory&&
  ['providerUid','bridgeGid','authUid','authGid'].every(k=>integer(p[k]))&&p.authUid!==p.providerUid&&p.authGid!==p.bridgeGid&&
  typeof process.geteuid==='function'&&typeof process.getegid==='function'&&process.geteuid()===p.authUid&&process.getegid()===p.authGid&&
  opaque(p.accountRef)&&opaque(p.bindingRef);
}
const disabled=()=>Object.freeze({available:false,write:async()=>unavailable(),close:()=>{}});
function binding({approved=false,policy,writeKey,clock=Date.now,expected=PATH}={}){
 if(approved!==true||!policyOK(policy,expected)||!key(writeKey)||typeof clock!=='function')return disabled();
 const fixed=Object.freeze({...policy}),k=Buffer.from(writeKey);let closed=false;
 return Object.freeze({available:true,write:async grant=>{
  try{
   requireThat(!closed&&exact(grant,['accountRef','sessionRef','consentRef','bindingRef','scope','requestId','digest','text','decisionAt'])&&
    grant.accountRef===fixed.accountRef&&grant.bindingRef===fixed.bindingRef&&grant.scope===SCOPE&&
    opaque(grant.sessionRef)&&opaque(grant.consentRef)&&nonce(grant.requestId)&&typeof grant.digest==='string'&&/^[a-f0-9]{64}$/.test(grant.digest)&&
    typeof grant.text==='string'&&Buffer.byteLength(grant.text,'utf8')<=2048&&integer(grant.decisionAt));
   const issuedAt=sec(clock()),decisionAt=sec(grant.decisionAt);requireThat(decisionAt<=issuedAt&&decisionAt>=issuedAt-5);
   const request={version:1,audience:AUD,action:'save',nonce:grant.requestId,issuedAt,expiresAt:issuedAt+30,
    payload:{accountRef:grant.accountRef,sessionRef:grant.sessionRef,consentRef:grant.consentRef,bindingRef:grant.bindingRef,
     scope:grant.scope,digest:grant.digest,text:grant.text,decisionAt}};
   const frame=makeWriteFrame(request,k);
   // Once the request is handed to IPC, missing/ambiguous acknowledgement
   // may mean committed; never auto retry or claim cancellation.
   try{const r=await exchange(fixed,frame);requireThat(!closed);return openWriteResponse(r,k,request,sec(clock()));}
   catch{return uncertain();}
  }catch{return unavailable();}
 },close:()=>{closed=true;k.fill(0);}});
}
export function createCaptureBridge(options){return binding({...options,expected:PATH});}
export function fixtureCaptureBridge(options,fixtureDirectory){
 // Explicit local fixture only; never used by actual composition.
 return binding({...options,expected:fixtureDirectory});
}
