// Private Waypoint-auth bridge only. No browser/MCP credentials or general Mem0
// socket, no external network, no default connection, no credential file reads.
import net from 'node:net';
import {lstatSync,realpathSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {createHmac,randomBytes,timingSafeEqual} from 'node:crypto';
const AUDIENCE='waypoint-mem0-recent-v1',VERSION=1;
const SCOPE='memory.preview_recent_selected';
const names=Object.freeze({control:'recent-control.sock',read:'recent-read.sock'});
const DOMAIN=Buffer.from(AUDIENCE+'\0');
const REQUEST_MAX=2048,RESPONSE_MAX=8192;
const nonce=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{43}$/.test(x);
const opaque=x=>typeof x==='string'&&/^[-A-Za-z0-9_.:]{1,128}$/.test(x);
const exact=(x,keys)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const key=x=>Buffer.isBuffer(x)&&x.length===32;
const fail=()=>{throw Error('recent transport unavailable')};
const requireThat=x=>{if(!x)fail()};
const unavailable=()=>({status:'unavailable'});
const sec=ms=>Math.floor(ms/1000);
const integer=x=>Number.isSafeInteger(x)&&x>0;
const scope=SCOPE;
function b64(value){requireThat(typeof value==='string'&&/^[A-Za-z0-9_-]+$/.test(value));const buf=Buffer.from(value,'base64url');requireThat(buf.toString('base64url')===value);return buf;}
function mac(k,channel,direction,raw){requireThat(key(k)&&Object.hasOwn(names,channel)&&['request','response'].includes(direction));return createHmac('sha256',k).update(DOMAIN).update(channel+'\0'+direction+'\0').update(raw).digest();}
function canonicalJson(raw){
 const text=new TextDecoder('utf-8',{fatal:true}).decode(raw),value=JSON.parse(text);
 // Provider uses compact UTF-8 JSON; canonical reserialization detects duplicate
 // fields and ambiguity. Fixed response has only strings/integers/booleans.
 requireThat(value!==null&&typeof value==='object'&&!Array.isArray(value)&&JSON.stringify(value)===text);return value;
}
export function makeRequestFrame(value,channel,k){
 const raw=Buffer.from(JSON.stringify(value)),body=Buffer.from(JSON.stringify({body:raw.toString('base64url'),mac:mac(k,channel,'request',raw).toString('base64url')}));
 requireThat(body.length>0&&body.length<=REQUEST_MAX);const header=Buffer.alloc(4);header.writeUInt32BE(body.length);return Buffer.concat([header,body]);
}
export function openResponseFrame(frame,channel,k,request,now){
 requireThat(Buffer.isBuffer(frame)&&frame.length>4&&frame.length<=RESPONSE_MAX+4&&frame.readUInt32BE(0)===frame.length-4);
 const outer=canonicalJson(frame.subarray(4));requireThat(exact(outer,['body','mac'])&&nonce(outer.mac));
 const raw=b64(outer.body),digest=b64(outer.mac),expected=mac(k,channel,'response',raw);
 requireThat(digest.length===expected.length&&timingSafeEqual(digest,expected));
 const data=canonicalJson(raw);requireThat(exact(data,['version','audience','channel','nonce','issuedAt','result'])&&
  data.version===VERSION&&data.audience===AUDIENCE&&data.channel===channel&&data.nonce===request.nonce&&
  integer(data.issuedAt)&&request.issuedAt<=data.issuedAt&&data.issuedAt<=now+1&&data.issuedAt<request.expiresAt&&now<request.expiresAt);
 if(channel==='control'){
  requireThat(exact(data.result,['status'])&&['ok','unavailable'].includes(data.result.status));return data.result;
 }
 return validateResult(data.result,request,now);
}
function utc(s){return typeof s==='string'&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(s)&&Number.isFinite(Date.parse(s));}
function validateResult(value,req,now){
 if(exact(value,['status'])&&value.status==='unavailable')return unavailable();
 requireThat(exact(value,['status','rows','windowDays','observedAt'])&&value.status==='ready'&&[7,30,90].includes(value.windowDays)&&
    Array.isArray(value.rows)&&value.rows.length<=5&&utc(value.observedAt));
 const observed=Date.parse(value.observedAt);requireThat(observed>=req.issuedAt*1000&&observed<req.expiresAt*1000&&observed<=now*1000+1000&&observed>=now*1000-5000);
 let last=observed;const low=observed-value.windowDays*86400000,seen=new Set(),rows=[];
 for(const r of value.rows){
  requireThat(exact(r,['id','createdAt','text'])&&typeof r.id==='string'&&/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(r.id)&&!seen.has(r.id)&&
      utc(r.createdAt)&&Date.parse(r.createdAt)>=low&&Date.parse(r.createdAt)<=last&&typeof r.text==='string'&&r.text.trim()&&[...r.text].length<=180&&!/\p{C}/u.test(r.text));
  last=Date.parse(r.createdAt);seen.add(r.id);rows.push({id:r.id,createdAt:r.createdAt,text:r.text});
 }
 return {status:'ready',rows,windowDays:value.windowDays,observedAt:value.observedAt};
}
const statId=s=>[s.dev,s.ino].join(':');
function verifyPath(policy,channel){
 const parent=lstatSync(policy.directory,{bigint:true});
 requireThat(realpathSync(policy.directory)===policy.directory&&parent.isDirectory()&&!parent.isSymbolicLink()&&
    parent.uid===BigInt(policy.providerUid)&&parent.gid===BigInt(policy.bridgeGid)&&(parent.mode&0o7777n)===0o2750n);
 const path=join(policy.directory,names[channel]),st=lstatSync(path,{bigint:true});
 requireThat(st.isSocket()&&!st.isSymbolicLink()&&st.nlink===1n&&st.uid===BigInt(policy.providerUid)&&
    st.gid===BigInt(policy.bridgeGid)&&(st.mode&0o7777n)===0o660n);
 return {path,parent:statId(parent),socket:statId(st)};
}
function identical(a,b){return a.path===b.path&&a.parent===b.parent&&a.socket===b.socket;}
async function exchange(policy,channel,frame){
 const pre=verifyPath(policy,channel);
 return new Promise((resolveRequest,rejectRequest)=>{
  // One fixed-path AF_UNIX connect, then request half-close, one bounded
  // response and EOF. No reconnect, fallback/general socket or host URL.
  let done=false,total=0,expected=null,parts=[];
  const socket=net.createConnection({path:pre.path,allowHalfOpen:true});
  const finish=(value,err=false)=>{if(done)return;done=true;clearTimeout(timer);socket.destroy();err?rejectRequest(Error('recent transport unavailable')):resolveRequest(value);};
  const timer=setTimeout(()=>finish(null,true),9000);
  socket.once('error',()=>finish(null,true));
  socket.once('connect',()=>{try{requireThat(identical(pre,verifyPath(policy,channel)));socket.end(frame);}catch{finish(null,true);}});
  socket.on('data',chunk=>{if(done)return;try{
   total+=chunk.length;requireThat(total<=RESPONSE_MAX+4);parts.push(chunk);
   if(expected===null&&total>=4){expected=Buffer.concat(parts,total).readUInt32BE(0)+4;requireThat(expected>4&&expected<=RESPONSE_MAX+4);}
   if(expected!==null)requireThat(total<=expected);
  }catch{finish(null,true);}});
  socket.once('end',()=>{try{requireThat(expected!==null&&total===expected&&identical(pre,verifyPath(policy,channel)));finish(Buffer.concat(parts,total));}catch{finish(null,true);}});
  socket.once('close',()=>{if(!done)finish(null,true)});
 });
}
function validPolicy(x){
 return exact(x,['directory','providerUid','bridgeGid','authUid','authGid','accountRef','bindingRef'])&&
  typeof x.directory==='string'&&resolve(x.directory)===x.directory&&x.directory.startsWith('/')&&
  ['providerUid','bridgeGid','authUid','authGid'].every(k=>integer(x[k]))&&
  typeof process.geteuid==='function'&&typeof process.getegid==='function'&&process.geteuid()===x.authUid&&process.getegid()===x.authGid&&
  opaque(x.accountRef)&&opaque(x.bindingRef);
}
function disabled(){return Object.freeze({available:false,control:Object.freeze({approve:async()=>false,revoke:async()=>false}),read:async()=>unavailable(),close:()=>{}});}
export function createRecentBridge({approved=false,policy,controlKey,readKey,clock=Date.now,issue=()=>randomBytes(32).toString('base64url')}={}){
 if(approved!==true)return disabled();
 if(!validPolicy(policy)||!key(controlKey)||!key(readKey)||timingSafeEqual(controlKey,readKey)||typeof clock!=='function'||typeof issue!=='function')return disabled();
 // Copy externally provisioned dedicated key bytes. No credential files here.
 const fixed=Object.freeze({...policy}),keys={control:Buffer.from(controlKey),read:Buffer.from(readKey)};
 let closed=false;
 function grantCommon(grant){
  requireThat(grant&&grant.ownerRef===fixed.accountRef&&grant.bindingRef===fixed.bindingRef&&
    grant.scope===scope&&opaque(grant.sessionRef)&&opaque(grant.consentRef));
  return {accountRef:fixed.accountRef,sessionRef:grant.sessionRef,consentRef:grant.consentRef,bindingRef:fixed.bindingRef,scope};
 }
 async function invoke(channel,action,payload,reqNonce,issuedAt,expiresAt){
  requireThat(!closed&&nonce(reqNonce)&&integer(issuedAt)&&integer(expiresAt)&&issuedAt<=sec(clock())&&
    sec(clock())<expiresAt&&expiresAt-issuedAt<=30);
  const request={version:VERSION,audience:AUDIENCE,channel,action,nonce:reqNonce,issuedAt,expiresAt,payload};
  const frame=makeRequestFrame(request,channel,keys[channel]),result=await exchange(fixed,channel,frame);
  requireThat(!closed);return openResponseFrame(result,channel,keys[channel],request,sec(clock()));
 }
 async function control(action,grant){
  try{
   const common=grantCommon(grant);
   requireThat([7,30,90].includes(grant.windowDays)&&integer(grant.issuedAt)&&integer(grant.expiresAt)&&
     grant.expiresAt>grant.issuedAt&&grant.expiresAt-grant.issuedAt<=300000);
   const now=sec(clock()),d=sec(grant.issuedAt),expiry=sec(grant.expiresAt),n=issue();
   const result=await invoke('control',action,{...common,windowDays:grant.windowDays,decisionAt:d,grantExpiresAt:expiry},
       n,now,action==='approve'?Math.min(now+30,expiry):now+30);
   return result.status==='ok';
  }catch{return false;}
 }
 return Object.freeze({available:true,control:Object.freeze({approve:g=>control('approve',g),revoke:g=>control('revoke',g)}),
   read:async grant=>{try{
     const payload=grantCommon(grant);
     requireThat(integer(grant.proofIssuedAt)&&integer(grant.proofExpiresAt)&&nonce(grant.requestId)&&
       integer(grant.expiresAt)&&grant.proofExpiresAt<=grant.expiresAt&&grant.proofExpiresAt-grant.proofIssuedAt<=30000);
     return await invoke('read','recent',payload,grant.requestId,sec(grant.proofIssuedAt),sec(grant.proofExpiresAt));
   }catch{return unavailable()}},close:()=>{closed=true;keys.control.fill(0);keys.read.fill(0);}});
}
