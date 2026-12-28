// Explicit private service composition. No request or account bearer can
// enable Notebook access. Never reuse an existing Drive/backup credential.
import {readFileSync,openSync,closeSync,fstatSync,lstatSync,realpathSync,constants} from 'node:fs';
import {resolve,join} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {hkdfSync} from 'node:crypto';
import {createNotebookGateway} from './notebook-gateway.mjs';
import {READ_SCOPE,CALLBACK} from '../integrations/notebook/adapter.mjs';

const CREDENTIALS_DIRECTORY='/run/credentials/waypoint-auth.service';
const STORAGE_DIRECTORY='/var/lib/waypoint-auth/notebook';
const CLIENT_ID='WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_ID';
const CLIENT_SECRET='WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_SECRET';
const STORAGE_KEY='WAYPOINT_NOTEBOOK_STORAGE_KEY';
const limits=Object.freeze({[CLIENT_ID]:512,[CLIENT_SECRET]:512,[STORAGE_KEY]:64});
const exact=(x,keys)=>x!==null&&typeof x==='object'&&Object.getPrototypeOf(x)===Object.prototype&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const clientId=x=>typeof x==='string'&&x.length<=512&&/^[0-9]+-[A-Za-z0-9_-]+\.apps\.googleusercontent\.com$/.test(x);
const visible=x=>typeof x==='string'&&x.length>0&&x.length<=512&&/^[!-~]+$/.test(x);
const unavailable=()=>{throw Error('Notebook activation unavailable');};
const requireThat=ok=>{if(!ok)unavailable();};

// Only the original systemd-protected config.json's notebookAccess field is
// supplied in service.mjs. No merged enrollment/client state or HTTP flag.
export function validateNotebookAccess(policy){
 if(!exact(policy,['schemaVersion','mode','dedicatedClientApproved','clientId','scope','callback'])||
    policy.schemaVersion!==1||policy.mode!=='owner-selected-readonly-v1'||policy.dedicatedClientApproved!==true||
    !clientId(policy.clientId)||policy.scope!==READ_SCOPE||policy.callback!==CALLBACK)return null;
 return Object.freeze({...policy});
}
function dedicatedCredential(name,read){
 requireThat(Object.hasOwn(limits,name)&&process.env.CREDENTIALS_DIRECTORY===CREDENTIALS_DIRECTORY);
 let fd;
 try{
  fd=openSync(join(CREDENTIALS_DIRECTORY,name),constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
  const st=fstatSync(fd);
  requireThat(st.isFile()&&st.nlink===1&&(st.uid===0||st.uid===process.getuid())&&(st.mode&0o077)===0&&st.size>0&&st.size<=limits[name]);
  // Startup checks metadata only for client ID/secret. Values stay unread until
  // verified explicit owner action in the existing gateway (storage key only
  // after this separate trusted service activation was approved).
  if(!read)return true;
  const bytes=readFileSync(fd);requireThat(bytes.length===st.size);
  try{return bytes.toString('utf8').replace(/\r?\n$/,'');}finally{bytes.fill(0);}
 }finally{if(fd!==undefined)closeSync(fd);}
}
function probeCredential(name){try{return dedicatedCredential(name,false)===true;}catch{return false;}}
function readCredential(name){return dedicatedCredential(name,true);}
function privateMode(st,mode){return st.uid===process.getuid()&&st.gid===process.getgid()&&(st.mode&0o7777)===mode;}
// Test-only path argument, not accepted from settings, http or user input.
export function openNotebookDatabase(directory=STORAGE_DIRECTORY){
 requireThat(typeof directory==='string'&&resolve(directory)===directory&&realpathSync(directory)===directory);
 const dir=lstatSync(directory);requireThat(dir.isDirectory()&&privateMode(dir,0o700));
 const file=join(directory,'state.sqlite');let fd;
 try{fd=openSync(file,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW|constants.O_NONBLOCK,0o600);}
 catch(e){if(e?.code!=='EEXIST')unavailable();}
 finally{if(fd!==undefined)closeSync(fd);}
 const st=lstatSync(file);requireThat(st.isFile()&&st.nlink===1&&privateMode(st,0o600)&&realpathSync(file)===file);
 const db=new DatabaseSync(file);
 try{
  // No writable PRAGMA here: the existing grant-store checks its dedicated
  // schema before mutation. Reject filesystem identity drift after open.
  const next=lstatSync(file);requireThat(next.dev===st.dev&&next.ino===st.ino&&next.isFile()&&next.nlink===1&&privateMode(next,0o600));
  return db;
 }catch{db.close();unavailable();}
}
const notFound=()=>new Response(null,{status:404,headers:{'cache-control':'private, no-store','x-content-type-options':'nosniff'}});
const disabled=()=>Object.freeze({available:false,route:undefined,close:()=>{}});

export async function createActivatedNotebook({policy,issuer,probe=probeCredential,read=readCredential,
 openDatabase=openNotebookDatabase,fetcher=globalThis.fetch,clock=Date.now}={}){
 const approved=validateNotebookAccess(policy);
 if(!approved)return disabled(); // zero owner, credential, DB or network access
 let db,rawKey,boundKey;
 try{
  requireThat(typeof issuer?.resolveOwnerSubject==='function'&&typeof issuer.ownerOnly==='function'&&typeof issuer.auth?.api?.getSession==='function'&&
    typeof probe==='function'&&typeof read==='function'&&typeof openDatabase==='function'&&typeof fetcher==='function'&&typeof clock==='function');
  for(const name of Object.keys(limits))requireThat(await probe(name)===true);
  const owner=await issuer.resolveOwnerSubject();requireThat(typeof owner==='string'&&owner.length>0&&await issuer.ownerOnly(owner)===true);
  const encoded=await read(STORAGE_KEY);requireThat(typeof encoded==='string'&&/^[A-Za-z0-9_-]{43}$/.test(encoded));
  rawKey=Buffer.from(encoded,'base64url');requireThat(rawKey.length===32&&rawKey.toString('base64url')===encoded);
  // Bind storage to the explicitly approved *dedicated client identity*.
  // Changing the OAuth client does not decrypt/reuse a historical grant.
  boundKey=Buffer.from(hkdfSync('sha256',rawKey,Buffer.from('waypoint-notebook-activation-v1'),Buffer.from(approved.clientId),32));
  db=openDatabase();
  const ensureClient=async()=>{requireThat(await probe(CLIENT_ID)===true);const actual=await read(CLIENT_ID);requireThat(clientId(actual)&&actual===approved.clientId);return actual;};
  const readProtected=async name=>{
   if(name===CLIENT_ID)return ensureClient();
   if(name!==CLIENT_SECRET)unavailable();
   await ensureClient();requireThat(await probe(CLIENT_SECRET)===true);const secret=await read(CLIENT_SECRET);requireThat(visible(secret));return secret;
  };
  const route=createNotebookGateway({enabled:true,dedicatedClientApproved:true,issuer,database:db,storageKey:boundKey,
    readProtected,fetcher,clock});
  let closed=false;
  return Object.freeze({available:true,route:(request,context)=>closed?notFound():route(request,context),close:()=>{if(!closed){closed=true;db.close();}}});
 }catch{
  try{db?.close();}catch{}
  // Existing GitHub/Apple/MCP/widget routes still work if this independent
  // provider or its dedicated configuration/storage is unavailable.
  return disabled();
 }finally{rawKey?.fill(0);boundKey?.fill(0);}
}
