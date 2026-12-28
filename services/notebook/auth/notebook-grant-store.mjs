// Dedicated, injected SQLite storage. No file, network, credential or process
// environment is accessed by this module; calling with a reviewed private DB/key
// is a separate deployment decision. Store only encrypted grant material.
import {createCipheriv,createDecipheriv,createHmac,hkdfSync,randomBytes,timingSafeEqual} from 'node:crypto';
import {READ_SCOPE} from '../integrations/notebook/adapter.mjs';
const LEASE_MS=14000, PENDING_MS=300000, DEFAULT_GRANT_MS=30*24*60*60*1000;
const MAX_GRANT_MS=90*24*60*60*1000, MAX_CIPHER=32768;
const plain=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const text=(v,n)=>typeof v==='string'&&v.length>0&&v.length<=n&&!/[\u0000-\u001f\u007f]/.test(v);
const opaque=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{43}$/.test(v);
const uuid=v=>typeof v==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(v);
const rev=v=>Number.isSafeInteger(v)&&v>=0;
const equal=(a,b)=>typeof a==='string'&&typeof b==='string'&&Buffer.byteLength(a)===Buffer.byteLength(b)&&timingSafeEqual(Buffer.from(a),Buffer.from(b));
const denied=()=>{throw Error('Notebook storage unavailable')};
const check=v=>{if(!v)denied()};
const keyNames=['id','openUrl'];
const exact=(v,keys)=>plain(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
function safeSelected(selected){
 check(Array.isArray(selected)&&selected.length<=12);const seen=new Set();
 return selected.map(x=>{check(exact(x,keyNames)&&uuid(x.id)&&!seen.has(x.id));seen.add(x.id);
  if(x.openUrl!==null){check(text(x.openUrl,2048));let u;try{u=new URL(x.openUrl)}catch{denied()}
    check(u.protocol==='https:'&&['notebook.google.com','notebooklm.google.com'].includes(u.hostname)&&!u.port&&!u.username&&!u.password&&!u.search&&!u.hash&&u.pathname.toLowerCase()==='/notebook/'+x.id&&u.href===x.openUrl);}
  return {id:x.id,openUrl:x.openUrl};});
}
const schema=`
CREATE TABLE IF NOT EXISTS notebook_lease(owner_key TEXT PRIMARY KEY,lease_id TEXT NOT NULL,expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS notebook_rate(owner_key TEXT NOT NULL,kind TEXT NOT NULL,bucket INTEGER NOT NULL,used INTEGER NOT NULL,PRIMARY KEY(owner_key,kind,bucket));
CREATE TABLE IF NOT EXISTS notebook_pending(owner_key TEXT PRIMARY KEY,state_hash TEXT NOT NULL UNIQUE,session_key TEXT NOT NULL,expires_at INTEGER NOT NULL,iv BLOB NOT NULL,tag BLOB NOT NULL,cipher BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS notebook_grant(owner_key TEXT PRIMARY KEY,grant_id TEXT NOT NULL UNIQUE,revision INTEGER NOT NULL CHECK(revision>=0),expires_at INTEGER NOT NULL,iv BLOB NOT NULL,tag BLOB NOT NULL,cipher BLOB NOT NULL);
`;
const ratePolicy={connect:[300000,3],complete:[300000,8],result:[60000,20],listCandidates:[60000,8],select:[60000,8],readSelected:[60000,12],disconnect:[60000,6]};

export function createNotebookGrantStore({database:db,storageKey,clock=Date.now,grantTtlMs=DEFAULT_GRANT_MS}={}){
 check(db?.exec&&db?.prepare&&Buffer.isBuffer(storageKey)&&storageKey.length===32&&typeof clock==='function'&&Number.isSafeInteger(grantTtlMs)&&grantTtlMs>=60000&&grantTtlMs<=MAX_GRANT_MS);
 const enc=Buffer.from(hkdfSync('sha256',storageKey,Buffer.from('waypoint-notebook-v1'),Buffer.from('grant-aes-gcm'),32));
 const hmac=Buffer.from(hkdfSync('sha256',storageKey,Buffer.from('waypoint-notebook-v1'),Buffer.from('owner-session-hmac'),32));
 // Refuse accidental use of an existing Better Auth, native Apple or Learning database
 // before applying any writable PRAGMA or schema change. The eventual service must
 // also enforce the dedicated private directory and DB ownership/mode at open.
 const tables=new Set(['notebook_lease','notebook_rate','notebook_pending','notebook_grant']);
 check(db.prepare("SELECT name,type FROM sqlite_master WHERE substr(name,1,7)<>'sqlite_'").all().every(x=>x.type==='table'&&tables.has(x.name)));
 db.exec('PRAGMA trusted_schema=OFF; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=1000; PRAGMA secure_delete=ON; PRAGMA journal_mode=DELETE; PRAGMA synchronous=FULL;');
 db.exec(schema);
 const now=()=>{const t=clock();check(Number.isSafeInteger(t)&&t>0);return t};
 const mac=(kind,v)=>createHmac('sha256',hmac).update(kind+'\0'+v).digest('base64url');
 const run=(sql,...v)=>db.prepare(sql).run(...v); const get=(sql,...v)=>db.prepare(sql).get(...v);
 function tx(action){db.exec('BEGIN IMMEDIATE');try{const value=action();db.exec('COMMIT');return value;}catch{try{db.exec('ROLLBACK')}catch{}denied();}}
 function seal(value,aad){const raw=Buffer.from(JSON.stringify(value));check(raw.length<=MAX_CIPHER);const iv=randomBytes(12),c=createCipheriv('aes-256-gcm',enc,iv);c.setAAD(Buffer.from(JSON.stringify(aad)));const cipher=Buffer.concat([c.update(raw),c.final()]);return [iv,c.getAuthTag(),cipher]}
 function unseal(row,aad){try{check(row.iv?.byteLength===12&&row.tag?.byteLength===16&&row.cipher?.byteLength<=MAX_CIPHER);const c=createDecipheriv('aes-256-gcm',enc,row.iv);c.setAAD(Buffer.from(JSON.stringify(aad)));c.setAuthTag(row.tag);return JSON.parse(Buffer.concat([c.update(row.cipher),c.final()]).toString('utf8'));}catch{denied()}}
 function validGrant(v){check(exact(v,['grantId','revision','scope','refreshToken','selected'])&&opaque(v.grantId)&&rev(v.revision)&&v.scope===READ_SCOPE&&text(v.refreshToken,8192));return {...v,selected:safeSelected(v.selected)}}
 const pendingAAD=(k,r)=>['notebook-v1','pending',k,r.state_hash,r.session_key,r.expires_at];
 const grantAAD=(k,r)=>['notebook-v1','grant',k,r.grant_id,r.revision,r.expires_at];
 function grantRow(key,t){let r=get('SELECT * FROM notebook_grant WHERE owner_key=?',key);if(r&&r.expires_at<=t){run('DELETE FROM notebook_grant WHERE owner_key=? AND expires_at<=?',key,t);r=null}return r??null}
 function readGrant(k,r){if(!r)return null;const payload=validGrant(unseal(r,grantAAD(k,r)));check(payload.grantId===r.grant_id&&payload.revision===r.revision);return payload}
 function writeGrant(k,v,expiresAt){const r={grant_id:v.grantId,revision:v.revision,expires_at:expiresAt};const [iv,tag,cipher]=seal(v,grantAAD(k,r));run('INSERT INTO notebook_grant(owner_key,grant_id,revision,expires_at,iv,tag,cipher) VALUES(?,?,?,?,?,?,?) ON CONFLICT(owner_key) DO UPDATE SET grant_id=excluded.grant_id,revision=excluded.revision,expires_at=excluded.expires_at,iv=excluded.iv,tag=excluded.tag,cipher=excluded.cipher',k,v.grantId,v.revision,expiresAt,iv,tag,cipher);}
 function acquire(owner,action){check(text(owner,256)&&Object.hasOwn(ratePolicy,action));const k=mac('owner',owner),id=randomBytes(32).toString('base64url');const t=now(),until=t+LEASE_MS;
  return tx(()=>{const old=get('SELECT expires_at FROM notebook_lease WHERE owner_key=?',k);if(old&&old.expires_at>t)return null;
   const [duration,max]=ratePolicy[action],bucket=Math.floor(t/duration);
   run('DELETE FROM notebook_rate WHERE owner_key=? AND kind=? AND bucket<?',k,action,bucket);
   const used=get('SELECT used FROM notebook_rate WHERE owner_key=? AND kind=? AND bucket=?',k,action,bucket)?.used??0;if(used>=max)return null;
   run('INSERT INTO notebook_rate(owner_key,kind,bucket,used) VALUES(?,?,?,1) ON CONFLICT(owner_key,kind,bucket) DO UPDATE SET used=used+1',k,action,bucket);
   run('INSERT INTO notebook_lease(owner_key,lease_id,expires_at) VALUES(?,?,?) ON CONFLICT(owner_key) DO UPDATE SET lease_id=excluded.lease_id,expires_at=excluded.expires_at',k,id,until);return makeLease(owner,k,id,until);});
 }
 function makeLease(owner,k,id,until){let released=false;
  function assertLease(ownerArg=owner){check(!released&&ownerArg===owner&&now()<until);const r=get('SELECT lease_id,expires_at FROM notebook_lease WHERE owner_key=?',k);check(r?.lease_id===id&&r.expires_at===until)}
  const owned=(ownerArg,fn)=>tx(()=>{assertLease(ownerArg);return fn(now());});
  const pendingStore={
   async cancelOwner(o){owned(o,()=>run('DELETE FROM notebook_pending WHERE owner_key=?',k));},
   async put(stateHash,p){check(opaque(stateHash)&&plain(p)&&p.ownerId===owner&&text(p.sessionId,256)&&opaque(p.verifier)&&(p.previousGrantId===null||opaque(p.previousGrantId)));owned(owner,t=>{
    check(Number.isSafeInteger(p.expiresAt)&&p.expiresAt>t&&p.expiresAt<=t+PENDING_MS);const r={state_hash:stateHash,session_key:mac('session',p.sessionId),expires_at:p.expiresAt};const [iv,tag,cipher]=seal({ownerId:owner,sessionId:p.sessionId,verifier:p.verifier,expiresAt:p.expiresAt,previousGrantId:p.previousGrantId},pendingAAD(k,r));
    run('DELETE FROM notebook_pending WHERE owner_key=? AND expires_at<=?',k,t);
    // No implicit replacement: explicit cancelOwner must precede each attempt.
    run('INSERT INTO notebook_pending(owner_key,state_hash,session_key,expires_at,iv,tag,cipher) VALUES(?,?,?,?,?,?,?)',k,stateHash,r.session_key,p.expiresAt,iv,tag,cipher);});},
   async consume(stateHash,o,session,received){check(opaque(stateHash)&&text(session,256)&&Number.isSafeInteger(received));return owned(o,t=>{
    // Expired rows removed only for the admitted owner. A wrong session/state cannot consume a valid pending attempt.
    run('DELETE FROM notebook_pending WHERE owner_key=? AND expires_at<=?',k,t);
    const r=get('SELECT * FROM notebook_pending WHERE owner_key=? AND state_hash=? AND session_key=? AND expires_at>?',k,stateHash,mac('session',session),Math.max(t,received));if(!r)return null;
    const p=unseal(r,pendingAAD(k,r));check(p.ownerId===owner&&p.sessionId===session&&p.expiresAt===r.expires_at&&opaque(p.verifier)&&(p.previousGrantId===null||opaque(p.previousGrantId)));
    check(run('DELETE FROM notebook_pending WHERE owner_key=? AND state_hash=? AND session_key=?',k,stateHash,r.session_key).changes===1);return p;});}
  };
  const vault={
   async get(o){return owned(o,t=>readGrant(k,grantRow(k,t)));},
   async replaceGrant(o,previousGrantId,next){const v=validGrant(next);check(v.revision===0&&v.selected.length===0&&(previousGrantId===null||opaque(previousGrantId)));return owned(o,t=>{const current=grantRow(k,t);if((current?.grant_id??null)!==previousGrantId)return false;if(current)readGrant(k,current);writeGrant(k,v,t+grantTtlMs);return true;});},
   async rotateRefresh(o,grantId,previous,next){check(opaque(grantId)&&text(previous,8192)&&text(next,8192));return owned(o,t=>{const r=grantRow(k,t),v=readGrant(k,r);if(!v||v.grantId!==grantId||!equal(v.refreshToken,previous))return false;writeGrant(k,{...v,refreshToken:next},r.expires_at);return true;});},
   async replaceSelection(o,grantId,revision,selected){check(opaque(grantId)&&rev(revision)&&revision<Number.MAX_SAFE_INTEGER);const rows=safeSelected(selected);return owned(o,t=>{const r=grantRow(k,t),v=readGrant(k,r);if(!v||v.grantId!==grantId||v.revision!==revision)return false;writeGrant(k,{...v,revision:revision+1,selected:rows},r.expires_at);return true;});},
   async remove(o,grantId){check(opaque(grantId));return owned(o,t=>{const r=grantRow(k,t);if(!r||r.grant_id!==grantId)return false;return run('DELETE FROM notebook_grant WHERE owner_key=? AND grant_id=?',k,grantId).changes===1;});}
  };
  return Object.freeze({pendingStore:Object.freeze(pendingStore),vault:Object.freeze(vault),
   assertActive(){assertLease();return true;},deadline:until,
   release(){if(released)return;released=true;tx(()=>run('DELETE FROM notebook_lease WHERE owner_key=? AND lease_id=?',k,id));}});
 }
 return Object.freeze({acquire});
}
