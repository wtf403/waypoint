// Default-off Learning read policy only. No registration, credential, state
// inspection, or host-submit attestation is supplied by this module.
import {createHash,createHmac} from 'node:crypto';
export const LEARNING_READ_SCOPE='learning.read';
export const LEARNING_WRITE_SCOPE='learning.write'; // reserved: not advertised/accepted until verified submit
export const LEARNING_HEADER='x-waypoint-learning-context';
export const LEARNING_LIST_TOOL='learning.list';
const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const nonempty=v=>typeof v==='string'&&v.length>0&&v.length<=512&&/^[!-~]+$/.test(v);
const pseudonym=(domain,value)=>createHash('sha256').update(domain+'\0'+value).digest('hex');

// Trusted startup policy gates capability only. It does NOT grant a scope.
// Existing registered ChatGPT client must separately allow learning.read and
// complete owner OAuth consent. Existing Codex/native clients are unchanged.
export function configuredLearning(config){
 const policy=config?.learningAccess;
 if(!exact(policy,['mode','clientId']) || policy.mode!=='read-only-v1' ||
    !nonempty(config?.mcpClientId) || !nonempty(policy.clientId) || policy.clientId!==config.mcpClientId ||
    [config.nativeClientId,config.codexClientId,config.introspectionClientId].includes(policy.clientId))return null;
 return Object.freeze({mode:'read-only-v1',clientId:policy.clientId});
}
export function permitsLearningRead(policy,clientId){
 return policy?.mode==='read-only-v1'&&nonempty(clientId)&&clientId===policy.clientId;
}
export function createVerifiedLearningContext(active,owner,policy){
 // Only called AFTER existing verified issuer/audience/client/owner/sid/exp
 // introspection; reject mismatches independently, never accept request data.
 if(!permitsLearningRead(policy,active?.client_id)||active.azp!==active.client_id||
    !nonempty(owner)||active.sub!==owner||!nonempty(active.sid)||
    typeof active.scope!=='string'||!active.scope.split(' ').includes(LEARNING_READ_SCOPE)||
    active.scope.split(' ').includes(LEARNING_WRITE_SCOPE))return null;
 return Object.freeze({
  ownerRef:pseudonym('waypoint-learning-owner-v1',owner),
  sessionRef:pseudonym('waypoint-learning-session-v1',owner+'\0'+active.client_id+'\0'+active.sid),
  clientId:active.client_id,
  scope:LEARNING_READ_SCOPE,
 });
}
export function learningGrantAllowed(grant,policy){
 const g=grant?.learning;
 return permitsLearningRead(policy,g?.clientId)&&g?.scope===LEARNING_READ_SCOPE&&
  /^[0-9a-f]{64}$/.test(g?.ownerRef??'')&&/^[0-9a-f]{64}$/.test(g?.sessionRef??'')&&
  Array.isArray(grant.scopes)&&grant.scopes.includes(LEARNING_READ_SCOPE)&&!grant.scopes.includes(LEARNING_WRITE_SCOPE);
}
export function isLearningCall(message){
 return message?.method==='tools/call'&&typeof message.params?.name==='string'&&message.params.name.startsWith('learning.');
}
export function isLearningList(message){
 const args=message?.params?.arguments;
 return isLearningCall(message)&&message.params.name===LEARNING_LIST_TOOL&&
  (args===undefined||exact(args,[]));
}
export function isLearningCatalog(message){
 // Discovery reveals only metadata for the separately consented capability.
 // The exact method and request bytes are checked again by the runtime.
 return message?.method==='tools/list';
}
export function createLearningEnvelope(privateToken,grant,policy,body,now=Date.now()){
 // Sign exact loopback body and bounded expiry using existing dedicated app
 // credential. This is an internal gateway↔runtime integrity binding, NOT a
 // new credential or proof of human form submit. Never forward externally.
 if(!learningGrantAllowed(grant,policy)||typeof privateToken!=='string'||
    !/^[A-Za-z0-9_-]{43,128}$/.test(privateToken)||!Buffer.isBuffer(body)||
    body.length>16384||!Number.isSafeInteger(now))throw Error('unverified Learning context');
 let message;try{message=JSON.parse(body.toString('utf8'));}catch{throw Error('invalid Learning request');}
 if(!isLearningList(message)&&!isLearningCatalog(message))throw Error('Learning write disabled');
 const expiry=Math.min(Date.parse(grant.expires_at),now+30000);
 if(!Number.isSafeInteger(expiry)||expiry<=now)throw Error('expired Learning grant');
 const context={schemaVersion:1,kind:'waypoint-learning-read',ownerRef:grant.learning.ownerRef,
  sessionRef:grant.learning.sessionRef,scope:LEARNING_READ_SCOPE,issuedAtMs:now,expiresAtMs:expiry,
  bodySha256:createHash('sha256').update(body).digest('hex')};
 const encoded=Buffer.from(JSON.stringify(context),'utf8').toString('base64url');
 return encoded+'.'+createHmac('sha256',privateToken).update('waypoint-learning-context-v1.'+encoded).digest('hex');
}
