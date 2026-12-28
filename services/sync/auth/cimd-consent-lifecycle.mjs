// App-owned canonical consent generation in the existing issuer database.
// No provider table mutation, stored bearer or raw browser session capture.
// Enabled only in the separately configured canonical CIMD composition.
import {randomBytes,createHash} from 'node:crypto';
import {APIError} from 'better-auth/api';

export const CANONICAL_CIMD_SCOPE='waypoint.canonical.read';
export const CANONICAL_EPOCH_CLAIM='waypoint_canonical_grant_epoch';
const denied=()=>{throw new APIError('FORBIDDEN',{message:'Canonical consent unavailable'});};
const id=v=>typeof v==='string'&&/^[!-~]{1,512}$/.test(v);
const epochId=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{32}$/.test(v);
const digestSession=v=>id(v)?createHash('sha256').update('waypoint-canonical-session-v1\0'+v).digest('hex'):null;
const exact=(a,v)=>Array.isArray(a)&&a.length===1&&a[0]===v;
const queryExact=(q,client,resource,scope)=>q&&q.client_id===client&&q.scope===scope&&
  (q.resource===resource||exact(q.resource,resource));

export function openCanonicalConsentCoordinator({database,clientId,resource,ownerOnly,readConsent}) {
  if(!database||!id(clientId)||!id(resource)||typeof ownerOnly!=='function'||typeof readConsent!=='function')denied();
  const scope=CANONICAL_CIMD_SCOPE;
  function tx(fn){database.exec('BEGIN IMMEDIATE');try{const r=fn();database.exec('COMMIT');return r;}catch(e){try{database.exec('ROLLBACK');}catch{}throw e;}}
  database.exec(`CREATE TABLE IF NOT EXISTS waypoint_cimd_boundary_v1(
    one INTEGER PRIMARY KEY CHECK(one=1),clientId TEXT NOT NULL,resource TEXT NOT NULL,scope TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS waypoint_cimd_grant_v1(
    epoch TEXT PRIMARY KEY,subject TEXT NOT NULL,sessionDigest TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending','active','retired')),consentId TEXT UNIQUE,
    CHECK(state='retired' OR (state='pending' AND consentId IS NULL) OR (state='active' AND consentId IS NOT NULL)));
    CREATE TABLE IF NOT EXISTS waypoint_cimd_consent_request_v1(
      requestDigest TEXT PRIMARY KEY,epoch TEXT NOT NULL UNIQUE REFERENCES waypoint_cimd_grant_v1(epoch));
    CREATE TRIGGER IF NOT EXISTS waypoint_cimd_request_no_delete_v1 BEFORE DELETE ON waypoint_cimd_consent_request_v1 BEGIN SELECT RAISE(ABORT,'retain consent request tombstone'); END;
    CREATE TRIGGER IF NOT EXISTS waypoint_cimd_request_no_update_v1 BEFORE UPDATE ON waypoint_cimd_consent_request_v1 BEGIN SELECT RAISE(ABORT,'retain consent request tombstone'); END;
    CREATE UNIQUE INDEX IF NOT EXISTS waypoint_cimd_one_active_v1 ON waypoint_cimd_grant_v1(subject) WHERE state='active';
    CREATE UNIQUE INDEX IF NOT EXISTS waypoint_cimd_one_pending_v1 ON waypoint_cimd_grant_v1(subject,sessionDigest) WHERE state='pending';
    CREATE TRIGGER IF NOT EXISTS waypoint_cimd_boundary_no_update_v1 BEFORE UPDATE ON waypoint_cimd_boundary_v1 BEGIN SELECT RAISE(ABORT,'retain canonical boundary'); END;
    CREATE TRIGGER IF NOT EXISTS waypoint_cimd_boundary_no_delete_v1 BEFORE DELETE ON waypoint_cimd_boundary_v1 BEGIN SELECT RAISE(ABORT,'retain canonical boundary'); END;
    CREATE TRIGGER IF NOT EXISTS waypoint_cimd_no_delete_v1 BEFORE DELETE ON waypoint_cimd_grant_v1 BEGIN SELECT RAISE(ABORT,'retain grant tombstone'); END;
    CREATE TRIGGER IF NOT EXISTS waypoint_cimd_immutable_v1 BEFORE UPDATE ON waypoint_cimd_grant_v1
    WHEN NEW.epoch IS NOT OLD.epoch OR NEW.subject IS NOT OLD.subject OR NEW.sessionDigest IS NOT OLD.sessionDigest OR
         (OLD.consentId IS NOT NULL AND NEW.consentId IS NOT OLD.consentId) OR OLD.state='retired' OR (OLD.state='active' AND NEW.state='pending')
    BEGIN SELECT RAISE(ABORT,'immutable canonical grant'); END;`);
  tx(()=>{
    const b=database.prepare('SELECT clientId,resource,scope FROM waypoint_cimd_boundary_v1 WHERE one=1').get();
    if(b&&(b.clientId!==clientId||b.resource!==resource||b.scope!==scope))denied();
    if(!b)database.prepare('INSERT INTO waypoint_cimd_boundary_v1 VALUES(1,?,?,?)').run(clientId,resource,scope);
    // Conservative restart: retain durable tombstones and require fresh
    // explicit consent, never resurrect pending or prior active authority.
    database.exec("UPDATE waypoint_cimd_grant_v1 SET state='retired' WHERE state IN ('pending','active')");
  });
  const row=e=>database.prepare('SELECT * FROM waypoint_cimd_grant_v1 WHERE epoch=?').get(e);
  const find=(subject,h)=>database.prepare("SELECT * FROM waypoint_cimd_grant_v1 WHERE subject=? AND sessionDigest=? AND state IN ('pending','active')").all(subject,h);
  function newPending(subject,h) {
    const epoch=randomBytes(24).toString('base64url');
    database.prepare("INSERT INTO waypoint_cimd_grant_v1(epoch,subject,sessionDigest,state) VALUES(?,?,?,'pending')").run(epoch,subject,h);
    return epoch;
  }
  function retire(epoch) {
    tx(()=>{database.prepare("UPDATE waypoint_cimd_grant_v1 SET state='retired' WHERE epoch=? AND state IN ('pending','active')").run(epoch);});
  }
  async function subjectSession(user,session) {
    if(!id(user?.id)||!id(session?.id)||session.userId!==user.id||!await ownerOnly(user.id))denied();
    return {subject:user.id,h:digestSession(session.id)};
  }
  async function providerConsent(r) {
    const c=await readConsent({subject:r.subject,epoch:r.epoch,clientId,resource,scope});
    return c&&id(c.id)&&c.clientId===clientId&&c.userId===r.subject&&c.referenceId===r.epoch&&
      exact(c.scopes,scope)&&exact(c.resources,resource)?c.id:null;
  }
  async function active(r) {
    if(!r||r.state!=='active')return false;
    let observed;
    try {
      if(!await ownerOnly(r.subject)){retire(r.epoch);return false;}
      observed=await providerConsent(r);
    }catch{retire(r.epoch);return false;}
    const current=row(r.epoch);
    if(!current||current.state!=='active'||current.consentId!==r.consentId)return false;
    if(observed!==r.consentId){retire(r.epoch);return false;}
    return true;
  }
  async function reference({user,session,scopes}) {
    if(!Array.isArray(scopes)||!scopes.includes(scope))return undefined;
    if(!exact(scopes,scope))denied();
    const {subject,h}=await subjectSession(user,session);
    let rows=find(subject,h);
    // Reuse only the exact current consent reference, never a latest grant
    // for a different session. A pending row cannot authorize token issuance.
    if(rows.length===1&&rows[0].state==='active'&&await active(rows[0]))return rows[0].epoch;
    return tx(()=>{
      rows=find(subject,h);
      if(rows.length===1&&rows[0].state==='pending')return rows[0].epoch;
      if(rows.length)denied();
      return newPending(subject,h);
    });
  }
  async function beginConsent(user,session,requestDigest) {
    const {subject,h}=await subjectSession(user,session);
    if(typeof requestDigest!=='string'||!/^[a-f0-9]{64}$/.test(requestDigest))denied();
    // Before the maintained provider receives a new verified accepted
    // consent: retire old generations durably; never reuse their references.
    return tx(()=>{
      // A replay of a previously accepted verified consent continuation
      // cannot retire/reissue a fresh generation. Only its digest is retained.
      if(database.prepare('SELECT 1 FROM waypoint_cimd_consent_request_v1 WHERE requestDigest=?').get(requestDigest))denied();
      database.prepare("UPDATE waypoint_cimd_grant_v1 SET state='retired' WHERE subject=? AND state IN ('pending','active')").run(subject);
      const epoch=newPending(subject,h);
      database.prepare('INSERT INTO waypoint_cimd_consent_request_v1 VALUES(?,?)').run(requestDigest,epoch);
      return epoch;
    });
  }
  async function activate(epoch,user,session) {
    const {subject,h}=await subjectSession(user,session),r=row(epoch);
    if(!r||r.state!=='pending'||r.subject!==subject||r.sessionDigest!==h)denied();
    const consentId=await providerConsent(r);
    if(!consentId){retire(epoch);denied();}
    tx(()=>{
      const current=row(epoch);
      if(!current||current.state!=='pending'||current.subject!==subject||current.sessionDigest!==h)denied();
      if(database.prepare("UPDATE waypoint_cimd_grant_v1 SET state='active',consentId=? WHERE epoch=? AND state='pending'").run(consentId,epoch).changes!==1)denied();
    });
  }
  async function issuance({user,scopes,grantType,verificationValue:v}) {
    // A documented maintained pre-token-creation callback. The verified
    // authorization code, not a client claim or current session, binds epoch.
    if(!Array.isArray(scopes)||!scopes.includes(scope))return {};
    if(!exact(scopes,scope)||grantType!=='authorization_code'||v?.type!=='authorization_code'||
       v.userId!==user?.id||!queryExact(v.query,clientId,resource,scope)||!epochId(v.referenceId))denied();
    const r=row(v.referenceId);
    if(!r||r.subject!==v.userId||r.sessionDigest!==digestSession(v.sessionId)||!await active(r))denied();
    return {}; // never add app/session data to a token response
  }
  async function claim({user,client,scopes,resources,referenceId}) {
    if(!Array.isArray(scopes)||!scopes.includes(scope))return {};
    if(!exact(scopes,scope)||!exact(resources,resource)||client?.clientId!==clientId||
       !epochId(referenceId))return {};
    const r=row(referenceId);
    if(!r||r.subject!==user?.id||!await active(r))return {};
    // Maintained opaque introspection supplies the originally stored provider
    // reference. Do not substitute the latest grant, sid or issue-time guess.
    return {[CANONICAL_EPOCH_CLAIM]:referenceId};
  }
  async function verify({subject,sid,epoch}) {
    if(!id(subject)||!epochId(epoch)||!digestSession(sid))return false;
    const r=row(epoch);
    return !!r&&r.subject===subject&&r.sessionDigest===digestSession(sid)&&await active(r);
  }
  async function disconnect(user,session) {
    const {subject}=await subjectSession(user,session);
    // Sole authenticated owner app-level disconnect. Local authority is
    // retired first, before any best-effort maintained provider cleanup.
    return tx(()=>{
      const open=database.prepare("SELECT * FROM waypoint_cimd_grant_v1 WHERE subject=? AND state IN ('active','pending')").all(subject);
      database.prepare("UPDATE waypoint_cimd_grant_v1 SET state='retired' WHERE subject=? AND state IN ('active','pending')").run(subject);
      return open.filter(r=>r.consentId).map(r=>Object.freeze({subject:r.subject,epoch:r.epoch,consentId:r.consentId}));
    });
  }
  return Object.freeze({reference,beginConsent,activate,retire,issuance,claim,verify,disconnect});
}
