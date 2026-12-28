// Persistent native-only adapter. Database and key supplied by reviewed private server composition.
// This module opens no file, reads no credential, performs no outbound network on import.
import {randomBytes,createHash,createHmac,createCipheriv,createDecipheriv} from 'node:crypto';
import {APPLE_ISSUER,NATIVE_RESOURCE,NATIVE_SCOPE} from './native-apple-policy.mjs';
const str=(x,max=512)=>typeof x==='string'&&x.length>0&&x.length<=max&&!/[\x00-\x1f\x7f]/.test(x);
const opaque=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{43,128}$/.test(x);
const rnd=()=>randomBytes(32).toString('base64url');
const digest=x=>createHash('sha256').update(x).digest('hex');
function denied(){throw Error('Native identity not authorized');}
const schema=`
CREATE TABLE IF NOT EXISTS wp_native_context(cookie_hash TEXT PRIMARY KEY,ctx_id TEXT UNIQUE NOT NULL,created INTEGER NOT NULL,expires INTEGER NOT NULL,active INTEGER NOT NULL CHECK(active IN(0,1)));
CREATE TABLE IF NOT EXISTS wp_native_rate(bucket INTEGER PRIMARY KEY,count INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wp_native_challenge(id TEXT PRIMARY KEY,ctx_id TEXT UNIQUE NOT NULL,nonce TEXT NOT NULL,state TEXT NOT NULL,audience TEXT NOT NULL,issued INTEGER NOT NULL,expires INTEGER NOT NULL,consumed INTEGER NOT NULL CHECK(consumed IN(0,1)));
CREATE TABLE IF NOT EXISTS wp_native_code_once(digest TEXT PRIMARY KEY,consumed INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wp_native_stage(handle TEXT PRIMARY KEY,ctx_id TEXT NOT NULL,audience TEXT NOT NULL,iv BLOB NOT NULL,tag BLOB NOT NULL,cipher BLOB NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wp_native_pending(id TEXT PRIMARY KEY,subject_key TEXT NOT NULL UNIQUE,created INTEGER NOT NULL,expires INTEGER NOT NULL,approved INTEGER NOT NULL CHECK(approved IN(0,1)),approval_owner TEXT);
CREATE TABLE IF NOT EXISTS wp_native_binding(owner TEXT PRIMARY KEY,subject_key TEXT NOT NULL UNIQUE,audience TEXT NOT NULL,active INTEGER NOT NULL CHECK(active IN(0,1)),iv BLOB NOT NULL,tag BLOB NOT NULL,cipher BLOB NOT NULL,updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wp_native_refresh_family(owner TEXT PRIMARY KEY,subject_key TEXT NOT NULL,family TEXT UNIQUE NOT NULL,current_hash TEXT NOT NULL UNIQUE,absolute INTEGER NOT NULL,idle INTEGER NOT NULL,observed INTEGER NOT NULL,active INTEGER NOT NULL CHECK(active IN(0,1)));
CREATE TABLE IF NOT EXISTS wp_native_refresh_spent(digest TEXT PRIMARY KEY,family TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wp_native_renewal_context(ctx_id TEXT PRIMARY KEY,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wp_native_session(token_hash TEXT PRIMARY KEY,owner TEXT NOT NULL,subject_key TEXT NOT NULL,scope TEXT NOT NULL,audience TEXT NOT NULL,expires INTEGER NOT NULL,revoked INTEGER NOT NULL CHECK(revoked IN(0,1)));
`;
export function createPersistentNativeAppleAdapters({database:db,ownerSubject,audience,storageKey,appleClient,authorizeOwnerApproval,verifyOwnerActive,renewalEnabled=false,clock=()=>Math.floor(Date.now()/1000)}={}) {
 if(!db?.prepare||!db?.exec||!str(ownerSubject,256)||!str(audience,128)||!Buffer.isBuffer(storageKey)||storageKey.length!==32||typeof appleClient?.exchangeCode!=='function'||typeof authorizeOwnerApproval!=='function'||typeof verifyOwnerActive!=='function'||typeof clock!=='function')denied();
 // Separate root secret-derived keys for subject pseudonymization and encrypted refresh storage.
 const subjectKey=createHmac('sha256',storageKey).update('waypoint/apple/subject/v1').digest();
 const encryptionKey=createHmac('sha256',storageKey).update('waypoint/apple/refresh/v1').digest();
 db.exec(schema);
 const time=()=>{const t=clock();if(!Number.isSafeInteger(t)||t<0)denied();return t;};
 const run=(s,...a)=>db.prepare(s).run(...a),get=(s,...a)=>db.prepare(s).get(...a),all=(s,...a)=>db.prepare(s).all(...a);
 function tx(fn){db.exec('BEGIN IMMEDIATE');try{const r=fn();db.exec('COMMIT');return r;}catch(e){try{db.exec('ROLLBACK');}catch{}throw e;}}
 const identityKey=sub=>createHmac('sha256',subjectKey).update(JSON.stringify([APPLE_ISSUER,audience,sub])).digest('hex');
 function seal(text,aad){if(!str(text,8192))denied();const iv=randomBytes(12),c=createCipheriv('aes-256-gcm',encryptionKey,iv);c.setAAD(Buffer.from(aad));const cipher=Buffer.concat([c.update(text,'utf8'),c.final()]);return {iv,tag:c.getAuthTag(),cipher};}
 function unseal(row,aad){try{const d=createDecipheriv('aes-256-gcm',encryptionKey,row.iv);d.setAAD(Buffer.from(aad));d.setAuthTag(row.tag);return Buffer.concat([d.update(row.cipher),d.final()]).toString('utf8');}catch{denied();}}
 // Context values are minted only by this trusted DB adapter. Raw cookie is never persisted.
 function activeContext(ctx,t){if(!ctx||!opaque(ctx.id))return false;return !!get('SELECT 1 FROM wp_native_context WHERE ctx_id=? AND active=1 AND expires>?',ctx.id,t);}
 function revokeFamily(){run('UPDATE wp_native_refresh_family SET active=0 WHERE owner=?',ownerSubject);run('UPDATE wp_native_session SET revoked=1 WHERE owner=?',ownerSubject);}
 const refreshForm=x=>typeof x==='string'&&/^wpr_[A-Za-z0-9_-]{43}$/.test(x);
 function makeRefresh(who,t){const refreshToken='wpr_'+rnd(),family=rnd(),absolute=t+30*86400,idle=Math.min(absolute,t+7*86400);
  run('INSERT INTO wp_native_refresh_family VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(owner) DO UPDATE SET subject_key=excluded.subject_key,family=excluded.family,current_hash=excluded.current_hash,absolute=excluded.absolute,idle=excluded.idle,observed=excluded.observed,active=1',ownerSubject,who,family,digest(refreshToken),absolute,idle,t);
  return {refreshToken,refreshExpiresAt:idle};}
 function prune(t){if(get('SELECT 1 FROM wp_native_refresh_family WHERE owner=? AND active=1 AND (absolute<=? OR idle<=? OR observed>?)',ownerSubject,t,t,t))revokeFamily();run('DELETE FROM wp_native_refresh_spent WHERE expires<=?',t);run('DELETE FROM wp_native_renewal_context WHERE expires<=?',t);run('DELETE FROM wp_native_context WHERE expires<=?',t);run('DELETE FROM wp_native_challenge WHERE expires<=?',t);run('DELETE FROM wp_native_rate WHERE bucket<?',Math.floor(t/60)-1);run('DELETE FROM wp_native_code_once WHERE consumed<?',t-86400);run('DELETE FROM wp_native_pending WHERE expires<=?',t);run('DELETE FROM wp_native_session WHERE expires<=? OR revoked=1',t);run('DELETE FROM wp_native_stage WHERE created<?',t-600);}
 return Object.freeze({
  async beginContext({priorCookie,renewable=false}){
   const t=time();return tx(()=>{prune(t);const bucket=Math.floor(t/60);const row=get('SELECT count FROM wp_native_rate WHERE bucket=?',bucket);if((row?.count??0)>=30)denied();run('INSERT INTO wp_native_rate(bucket,count) VALUES(?,1) ON CONFLICT(bucket) DO UPDATE SET count=count+1',bucket);
    if(renewable===true&&renewalEnabled!==true)denied();if(opaque(priorCookie))run('UPDATE wp_native_context SET active=0 WHERE cookie_hash=?',digest(priorCookie));
    const cookieValue=rnd(),id=rnd();run('INSERT INTO wp_native_context VALUES(?,?,?,?,1)',digest(cookieValue),id,t,t+300);if(renewable===true)run('INSERT INTO wp_native_renewal_context VALUES(?,?)',id,t+300);return {cookieValue,context:Object.freeze({id})};});
  },
  async resolveContext({cookieValue,renewable=false}){if(!opaque(cookieValue))return null;const r=get('SELECT ctx_id FROM wp_native_context WHERE cookie_hash=? AND active=1 AND expires>?',digest(cookieValue),time());return r&&Boolean(get('SELECT 1 FROM wp_native_renewal_context WHERE ctx_id=? AND expires>?',r.ctx_id,time()))===(renewable===true)?Object.freeze({id:r.ctx_id}):null;},
  async admitPreAuth(ctx){return activeContext(ctx,time());},
  async insertChallenge(c,ctx){return tx(()=>{const t=time();if(!activeContext(ctx,t)||!opaque(c?.id)||!opaque(c.nonce)||!opaque(c.state)||c.audience!==audience||!Number.isSafeInteger(c.issuedAt)||!Number.isSafeInteger(c.expiresAt)||Math.abs(c.issuedAt-t)>1||c.expiresAt<=t||c.expiresAt-c.issuedAt>300||c.consumed!==false)return false;
   try{return run('INSERT INTO wp_native_challenge VALUES(?,?,?,?,?,?,?,0)',c.id,ctx.id,c.nonce,c.state,c.audience,c.issuedAt,c.expiresAt).changes===1;}catch{return false;}});},
  async loadChallenge(id,ctx){const t=time();if(!activeContext(ctx,t)||!opaque(id))return null;const r=get('SELECT * FROM wp_native_challenge WHERE id=? AND ctx_id=? AND expires>?',id,ctx.id,t);return r?{id:r.id,nonce:r.nonce,state:r.state,audience:r.audience,issuedAt:r.issued,expiresAt:r.expires,consumed:r.consumed===1}:null;},
  async consumeChallenge({challenge:c,identity,codeDigest},ctx){return tx(()=>{const t=time();if(!activeContext(ctx,t)||identity?.issuer!==APPLE_ISSUER||identity.audience!==audience||!str(identity.subject,255)||!opaque(c?.id)||!/^[a-f0-9]{64}$/.test(codeDigest)||get('SELECT 1 FROM wp_native_code_once WHERE digest=?',codeDigest))return false;
   const changed=run('UPDATE wp_native_challenge SET consumed=1 WHERE id=? AND ctx_id=? AND nonce=? AND state=? AND audience=? AND issued=? AND expires=? AND expires>? AND consumed=0',c.id,ctx.id,c.nonce,c.state,c.audience,c.issuedAt,c.expiresAt,t).changes;
   if(changed!==1)return false;run('INSERT INTO wp_native_code_once VALUES(?,?)',codeDigest,t);return true;});},
  async exchangeAndStage({authorizationCode,audience:requested,challenge:c},ctx){const t=time();if(requested!==audience||!activeContext(ctx,t)||!get('SELECT 1 FROM wp_native_challenge WHERE id=? AND ctx_id=? AND consumed=1 AND expires>?',c.id,ctx.id,t))denied();
   const result=await appleClient.exchangeCode({authorizationCode,audience});if(!str(result?.identityToken,16384)||!str(result.refreshToken,8192))denied();
   // Only a bounded encrypted stage. No access token, raw authorization code or identity JWT on disk.
   const handle=rnd(),sealed=seal(result.refreshToken,JSON.stringify(['stage',handle,ctx.id,audience]));tx(()=>{if(!activeContext(ctx,time())||get('SELECT count(*) AS n FROM wp_native_stage').n>=30)denied();run('INSERT INTO wp_native_stage VALUES(?,?,?,?,?,?,?)',handle,ctx.id,audience,sealed.iv,sealed.tag,sealed.cipher,time());});
   return {handle,identityToken:result.identityToken};},
  async abortStage(handle,ctx){if(opaque(handle)&&opaque(ctx?.id))run('DELETE FROM wp_native_stage WHERE handle=? AND ctx_id=?',handle,ctx.id);},
  // Owner-only administrative methods are deliberately not HTTP routes. Caller must supply
  // trusted approval authority, validated through independently authenticated existing owner path.
  async listPendingOwnerLinks(authority){if(await authorizeOwnerApproval(authority,{ownerSubject,action:'inspect-pending'})!==true)denied();return all('SELECT id,created,expires,approved FROM wp_native_pending WHERE expires>? ORDER BY created DESC LIMIT 10',time()).map(r=>({requestId:r.id,createdAt:r.created,expiresAt:r.expires,approved:r.approved===1}));},
  async approvePendingOwnerLink(requestId,authority){if(!opaque(requestId)||await authorizeOwnerApproval(authority,{ownerSubject,action:'approve-link',requestId})!==true)denied();return tx(()=>{const t=time();if(get('SELECT 1 FROM wp_native_binding WHERE owner=?',ownerSubject)||get('SELECT 1 FROM wp_native_pending WHERE approved=1 AND approval_owner=? AND expires>?',ownerSubject,t))return false;return run('UPDATE wp_native_pending SET approved=1,approval_owner=? WHERE id=? AND expires>? AND approved=0',ownerSubject,requestId,t).changes===1;});},
  async commitOwnerBindingAndSession({identity,challenge:c,stageHandle,resource,scope,renewable=false},ctx){if(await verifyOwnerActive(ownerSubject)!==true)return null;return tx(()=>{const t=time();if((renewable===true&&(renewalEnabled!==true||!get('SELECT 1 FROM wp_native_renewal_context WHERE ctx_id=? AND expires>?',ctx?.id,t)))||!activeContext(ctx,t)||!opaque(stageHandle)||identity?.issuer!==APPLE_ISSUER||identity.audience!==audience||!str(identity.subject,255)||resource!==NATIVE_RESOURCE||scope!==NATIVE_SCOPE||!get('SELECT 1 FROM wp_native_challenge WHERE id=? AND ctx_id=? AND consumed=1',c.id,ctx.id))return null;
   const stage=get('SELECT * FROM wp_native_stage WHERE handle=? AND ctx_id=? AND audience=? AND created>?',stageHandle,ctx.id,audience,t-600);if(!stage)return null;const who=identityKey(identity.subject),existing=get('SELECT subject_key,active,audience FROM wp_native_binding WHERE owner=?',ownerSubject);
   if(existing&&(existing.active!==1||existing.subject_key!==who||existing.audience!==audience))return null;
   if(!existing){const approval=get('SELECT id FROM wp_native_pending WHERE subject_key=? AND expires>? AND approved=1 AND approval_owner=?',who,t,ownerSubject);
    if(!approval){
     run('DELETE FROM wp_native_pending WHERE expires<=?',t);
     // Only the already verified Apple subject may receive its actual pending
     // request. Preserve the original ID/expiry across retries, never another
     // subject's request or an already-approved owner link.
     if(get('SELECT 1 FROM wp_native_pending WHERE approved=1 AND approval_owner=? AND expires>?',ownerSubject,t))return null;
     let pending=get('SELECT id,expires,approved,approval_owner FROM wp_native_pending WHERE subject_key=? AND expires>?',who,t);
     if(!pending&&get('SELECT count(*) AS n FROM wp_native_pending').n<10){
      run('INSERT INTO wp_native_pending VALUES(?,?,?,?,0,NULL)',c.id,who,t,t+600);
      pending=get('SELECT id,expires,approved,approval_owner FROM wp_native_pending WHERE subject_key=? AND expires>?',who,t);
     }
     if(renewable===true&&pending?.approved===0&&pending.approval_owner===null&&opaque(pending.id))return {kind:'owner_link_required',requestId:pending.id,expiresAt:pending.expires};
     return null;
    }
    run('DELETE FROM wp_native_pending WHERE id=?',approval.id);
   }
   const refreshed=unseal(stage,JSON.stringify(['stage',stageHandle,ctx.id,audience]));const sealed=seal(refreshed,JSON.stringify(['binding',ownerSubject,who,audience]));
   // Replace the previous encrypted refresh record without revoking a potentially shared upstream grant.
   run('INSERT INTO wp_native_binding VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(owner) DO UPDATE SET iv=excluded.iv,tag=excluded.tag,cipher=excluded.cipher,updated=excluded.updated',ownerSubject,who,audience,1,sealed.iv,sealed.tag,sealed.cipher,t);
   run('DELETE FROM wp_native_stage WHERE handle=?',stageHandle);run('UPDATE wp_native_context SET active=0 WHERE ctx_id=?',ctx.id);revokeFamily();
   const accessToken='wpn_'+rnd();run('INSERT INTO wp_native_session VALUES(?,?,?,?,?,?,0)',digest(accessToken),ownerSubject,who,NATIVE_SCOPE,NATIVE_RESOURCE,t+300);return {accessToken,resource:NATIVE_RESOURCE,scope:NATIVE_SCOPE,expiresAt:t+300,...(renewable===true?makeRefresh(who,t):{})};});},
  // Narrow app-only rotating bearer refresh; no device/sender constraint claimed.
  async rotateNativeRefresh(refreshToken){if(renewalEnabled!==true||!refreshForm(refreshToken)||await verifyOwnerActive(ownerSubject)!==true)return null;
   return tx(()=>{const t=time(),h=digest(refreshToken),f=get('SELECT * FROM wp_native_refresh_family WHERE owner=? AND active=1',ownerSubject);if(!f)return null;
    if(t<f.observed||t>=Math.min(f.absolute,f.idle)){revokeFamily();return null;}
    if(get('SELECT 1 FROM wp_native_refresh_spent WHERE digest=? AND family=? AND expires>?',h,f.family,t)){revokeFamily();return null;}
    if(f.current_hash!==h)return null;
    if(!get('SELECT 1 FROM wp_native_binding WHERE owner=? AND subject_key=? AND active=1 AND audience=?',ownerSubject,f.subject_key,audience)){revokeFamily();return null;}
    // Bound retained rotation ledger; reaching cap requires interactive reauthentication.
    if(get('SELECT count(*) n FROM wp_native_refresh_spent WHERE family=?',f.family).n>=10000){revokeFamily();return null;}
    const next='wpr_'+rnd(),accessToken='wpn_'+rnd(),idle=Math.min(f.absolute,t+7*86400),expires=Math.min(t+300,idle);
    run('INSERT INTO wp_native_refresh_spent VALUES(?,?,?)',h,f.family,f.absolute);
    run('UPDATE wp_native_refresh_family SET current_hash=?,idle=?,observed=? WHERE owner=? AND family=? AND active=1 AND current_hash=?',digest(next),idle,t,ownerSubject,f.family,h);
    run('UPDATE wp_native_session SET revoked=1 WHERE owner=?',ownerSubject);
    run('INSERT INTO wp_native_session VALUES(?,?,?,?,?,?,0)',digest(accessToken),ownerSubject,f.subject_key,NATIVE_SCOPE,NATIVE_RESOURCE,expires);
    return {accessToken,tokenType:'Bearer',scope:NATIVE_SCOPE,expiresAt:new Date(expires*1000).toISOString(),refreshToken:next,refreshExpiresAt:new Date(idle*1000).toISOString()};});},
  async revokeNativeRefresh(refreshToken){if(renewalEnabled!==true||!refreshForm(refreshToken)||await verifyOwnerActive(ownerSubject)!==true)return false;
   return tx(()=>{const f=get('SELECT * FROM wp_native_refresh_family WHERE owner=? AND active=1 AND current_hash=?',ownerSubject,digest(refreshToken));if(!f)return false;revokeFamily();return true;});},
  // Direct compatibility with createWidgetGateway() verifier. Not mounted in current service.
  async verifyNativeSession(authorizationValues){try{if(await verifyOwnerActive(ownerSubject)!==true)return null;if(!Array.isArray(authorizationValues)||authorizationValues.length!==1||typeof authorizationValues[0]!=='string'||!/^Bearer wpn_[A-Za-z0-9_-]{43}$/.test(authorizationValues[0]))return null;
   const t=time(),r=get('SELECT s.expires FROM wp_native_session s JOIN wp_native_binding b ON b.owner=s.owner AND b.subject_key=s.subject_key WHERE s.token_hash=? AND s.owner=? AND s.scope=? AND s.audience=? AND s.expires>? AND s.revoked=0 AND b.active=1 AND b.audience=?',digest(authorizationValues[0].slice(7)),ownerSubject,NATIVE_SCOPE,NATIVE_RESOURCE,t,audience);
   return r?Object.freeze({subject:ownerSubject,audience:NATIVE_RESOURCE,scopes:[NATIVE_SCOPE],expires_at:new Date(r.expires*1000).toISOString()}):null;}catch{return null;}},
  // Local logout does not silently revoke the user's Apple app authorization; owner account deletion
  // and upstream Apple revocation remain distinct approved lifecycle operations.
  async revokeNativeSession(authorizationValues){if(!await this.verifyNativeSession(authorizationValues))return false;return tx(()=>{const r=get('SELECT 1 FROM wp_native_session WHERE token_hash=? AND owner=? AND revoked=0 AND expires>?',digest(authorizationValues[0].slice(7)),ownerSubject,time());if(!r)return false;revokeFamily();return true;});},
  // Owner-approved local binding disable: deny native access first; retain encrypted refresh until
  // separately approved upstream lifecycle revocation/deletion has completed.
  async disableOwnerBinding(authority){if(await authorizeOwnerApproval(authority,{ownerSubject,action:'disable-binding'})!==true)denied();return tx(()=>{revokeFamily();return run('UPDATE wp_native_binding SET active=0 WHERE owner=?',ownerSubject).changes===1;});},
  // Only after separately verified owner approval and local disable. If Apple revoke is ambiguous,
  // retain encrypted disabled record for safe recovery; never restore sessions automatically.
  async revokeDisabledOwnerGrant(authority){if(await authorizeOwnerApproval(authority,{ownerSubject,action:'revoke-disabled-grant'})!==true||typeof appleClient.revokeRefreshToken!=='function')denied();
   const r=get('SELECT * FROM wp_native_binding WHERE owner=? AND active=0',ownerSubject);if(!r)return false;
   const credential=unseal(r,JSON.stringify(['binding',ownerSubject,r.subject_key,audience]));if(await appleClient.revokeRefreshToken(credential)!==true)denied();
   return tx(()=>run('DELETE FROM wp_native_binding WHERE owner=? AND subject_key=? AND active=0 AND updated=?',ownerSubject,r.subject_key,r.updated).changes===1);
  },
 });
}
