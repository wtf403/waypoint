// Detached native Sign in with Apple boundary. No HTTP routes, network, token signing or real credentials.
// Keys and all persistent adapters MUST be trusted server wiring, never client/model-supplied.
import {jwtVerify,decodeProtectedHeader} from 'jose';
import {createHash,timingSafeEqual,randomBytes} from 'node:crypto';
export const APPLE_ISSUER='https://appleid.apple.com';
export const APPLE_JWKS='https://appleid.apple.com/auth/keys';
export const NATIVE_RESOURCE='https://waypoint.403.wtf';
export const NATIVE_SCOPE='widget.stats.read';
const validText=(x,max=1024)=>typeof x==='string'&&x.length>0&&x.length<=max&&!/[\x00-\x1f\x7f]/.test(x);
const opaque=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{32,128}$/.test(x);
const record=x=>x!==null&&typeof x==='object'&&[Object.prototype,null].includes(Object.getPrototypeOf(x));
function fail(){throw new Error('Native identity not authorized');}
function eq(a,b){if(typeof a!=='string'||typeof b!=='string')return false;const x=Buffer.from(a),y=Buffer.from(b);return x.length===y.length&&timingSafeEqual(x,y);}
// Binding, single-use challenge redemption and session creation live in durable trusted adapters.
// `verify()` only trusts an operator-fixed Apple key resolver (actual JOSE remote JWK endpoint in production).
export function createAppleVerifier({audience,keys,clock=()=>Math.floor(Date.now()/1000)}={}) {
 if(!validText(audience,128)||!/^([A-Za-z0-9-]+\.)+[A-Za-z0-9-]+$/.test(audience)||typeof keys!=='function'||typeof clock!=='function')fail();
 return async function verify({idToken,challenge,requireNonce=true,subject}) {
  try {
   const t=clock();if(!Number.isSafeInteger(t)||!record(challenge)||!Number.isSafeInteger(challenge.issuedAt)||!opaque(challenge.nonce)||!validText(idToken,16384))fail();
   const h=decodeProtectedHeader(idToken);
   if(h.alg!=='RS256'||!validText(h.kid,128)||['jku','jwk','x5u'].some(k=>Object.hasOwn(h,k)))fail();
   const {payload}=await jwtVerify(idToken,keys,{issuer:APPLE_ISSUER,audience,algorithms:['RS256'],requiredClaims:['iss','aud','sub','exp','iat',...(requireNonce?['nonce']:[])],currentDate:new Date(t*1000),clockTolerance:0,maxTokenAge:300});
   if(payload.aud!==audience||!validText(payload.sub,255)||!Number.isSafeInteger(payload.iat)||!Number.isSafeInteger(payload.exp)||payload.iat<challenge.issuedAt-30||payload.iat>t||payload.exp<=t)fail();
   if(requireNonce||Object.hasOwn(payload,'nonce'))if(!eq(payload.nonce,challenge.nonce))fail();
   if(subject!==undefined&&!eq(payload.sub,subject))fail();
   return Object.freeze({issuer:APPLE_ISSUER,audience,subject:payload.sub});
  }catch{fail();}
 };
}
// Issue only to the same trusted pre-auth/enrollment context the exchange adapter will bind.
// This context is not itself proof of the owner; owner binding must be independently approved.
export function createNativeAppleChallenge({audience,admitPreAuth,insertChallenge,clock=()=>Math.floor(Date.now()/1000)}={}) {
 if(!validText(audience,128)||!/^([A-Za-z0-9-]+\.)+[A-Za-z0-9-]+$/.test(audience)||![admitPreAuth,insertChallenge,clock].every(f=>typeof f==='function'))fail();
 return async function challenge(context){
  try{
   if(!context||await admitPreAuth(context)!==true)fail();
   const t=clock();if(!Number.isSafeInteger(t))fail();const random=()=>randomBytes(32).toString('base64url');
   const c=Object.freeze({id:random(),nonce:random(),state:random(),audience,issuedAt:t,expiresAt:t+300,consumed:false});
   if(await insertChallenge(c,context)!==true)fail();
   return Object.freeze({challengeId:c.id,nonce:c.nonce,state:c.state,expiresAt:new Date(c.expiresAt*1000).toISOString()});
  }catch{fail();}
 };
}
export function createNativeAppleExchange({audience,verify,loadChallenge,consumeChallenge,exchangeAndStage,commitOwnerBindingAndSession,abortStage,renewable=false,clock=()=>Math.floor(Date.now()/1000)}={}) {
 if(![verify,loadChallenge,consumeChallenge,exchangeAndStage,commitOwnerBindingAndSession,abortStage,clock].every(f=>typeof f==='function')||!validText(audience,128))fail();
 return async function exchange(body,context){
  let staged;
  try {
   // Context is trusted transport/enrollment proof, established outside client JSON.
   if(!record(body)||Object.keys(body).sort().join(',')!=='authorizationCode,challengeId,identityToken,state,user'||
      !opaque(body.challengeId)||!opaque(body.state)||!validText(body.authorizationCode,8192)||!validText(body.identityToken,16384)||!validText(body.user,255)||!context)fail();
   const c=await loadChallenge(body.challengeId,context);const now=clock();
   if(!record(c)||c.id!==body.challengeId||c.audience!==audience||!opaque(c.nonce)||!eq(c.state,body.state)||
       !Number.isSafeInteger(c.issuedAt)||!Number.isSafeInteger(c.expiresAt)||c.issuedAt>now||c.expiresAt<=now||c.expiresAt-c.issuedAt>300||c.consumed!==false)fail();
   const identity=await verify({idToken:body.identityToken,challenge:c,subject:body.user});
   if(identity.issuer!==APPLE_ISSUER||identity.audience!==audience||!eq(identity.subject,body.user))fail();
   // Production: single atomic conditional update matching trusted context, challenge ID/state, expiry and not-consumed.
   // A failed exchange requires a new challenge; no automatic reuse. The hash is a dedupe identifier, not the code.
   if(await consumeChallenge({challenge:c,identity,codeDigest:createHash('sha256').update(body.authorizationCode).digest('hex')},context)!==true)fail();
   // Production adapter: normal Apple /auth/token code exchange with server-only SIWA client secret;
   // stashes refresh material encrypted and returns only temporary internal handle + ID token.
   staged=await exchangeAndStage({authorizationCode:body.authorizationCode,audience,challenge:c},context);
   if(!record(staged)||!opaque(staged.handle)||!validText(staged.identityToken,16384))fail();
   // Apple code-validation ID token must independently verify and match the original subject/audience.
   // If returned with nonce, it must also match; original device token ALWAYS required a nonce.
   const confirmed=await verify({idToken:staged.identityToken,challenge:c,requireNonce:false,subject:identity.subject});
   if(confirmed.audience!==identity.audience||confirmed.issuer!==identity.issuer||!eq(confirmed.subject,identity.subject))fail();
   // Atomic explicit owner-link transaction, not first-signer wins or email match. Only a native
   // application-owned opaque short resource token, distinct from Apple/GitHub credentials.
   const session=await commitOwnerBindingAndSession({identity:confirmed,challenge:c,stageHandle:staged.handle,resource:NATIVE_RESOURCE,scope:NATIVE_SCOPE,renewable},context);
   const finalNow=clock();
   // This typed outcome is available only after both independently signed
   // Apple identity tokens, subject equality, challenge/code redemption, and
   // the trusted atomic store transaction above. It is NOT a session or approval.
   if(renewable===true&&record(session)&&session.kind==='owner_link_required'){
    if(Object.keys(session).sort().join(',')!=='expiresAt,kind,requestId'||!Number.isSafeInteger(finalNow)||
       typeof session.requestId!=='string'||!/^[A-Za-z0-9_-]{43}$/.test(session.requestId)||!Number.isSafeInteger(session.expiresAt)||
       session.expiresAt<=finalNow||session.expiresAt>finalNow+600)fail();
    await abortStage(staged.handle,context);staged=undefined;
    return Object.freeze({error:'owner_link_required',requestId:session.requestId,expiresAt:new Date(session.expiresAt*1000).toISOString()});
   }
   if(!Number.isSafeInteger(finalNow)||!record(session)||typeof session.accessToken!=='string'||!/^wpn_[A-Za-z0-9_-]{43,128}$/.test(session.accessToken)||session.resource!==NATIVE_RESOURCE||session.scope!==NATIVE_SCOPE||
       !Number.isSafeInteger(session.expiresAt)||session.expiresAt<=finalNow||session.expiresAt>finalNow+300)fail();
   if(renewable===true&&(!/^wpr_[A-Za-z0-9_-]{43}$/.test(session.refreshToken??'')||!Number.isSafeInteger(session.refreshExpiresAt)||session.refreshExpiresAt<=finalNow||session.refreshExpiresAt>finalNow+7*86400))fail();
   staged=undefined;
   return Object.freeze({accessToken:session.accessToken,tokenType:'Bearer',scope:NATIVE_SCOPE,expiresAt:new Date(session.expiresAt*1000).toISOString(),...(renewable===true?{refreshToken:session.refreshToken,refreshExpiresAt:new Date(session.refreshExpiresAt*1000).toISOString()}: {})});
  }catch{
   if(staged?.handle)try{await abortStage(staged.handle,context);}catch{/* production cleanup queue must retry independently */}
   fail();
  }
 };
}
// Optional distinct notification registration policy; never reads APNs token unless the user opted in.
// This is only shape/admission. No token send, persistence or APNs network implementation.
export function admitNotificationDevice({session,body,expectedOwner,bundleId,environment,now}){
 if(!Number.isSafeInteger(now)||!record(session)||session.owner!==expectedOwner||!validText(expectedOwner)||session.scope!=='notifications.device.write'||session.active!==true||!Number.isSafeInteger(session.expiresAt)||session.expiresAt<=now||session.resource!==NATIVE_RESOURCE||!validText(bundleId,128)||!['sandbox','production'].includes(environment))fail();
 if(!record(body)||Object.keys(body).sort().join(',')!=='deviceToken,environment,installationId,optedIn,permission'||body.optedIn!==true||body.permission!=='authorized'||body.environment!==environment||!opaque(body.installationId)||session.installationId!==body.installationId||typeof body.deviceToken!=='string'||!/^([0-9a-f]{2}){1,512}$/i.test(body.deviceToken))fail();
 // Caller stores only within that owner's authenticated, independently bound installation record;
 // no device-token format length assumption beyond a bounded, valid opaque hexadecimal encoding.
 return Object.freeze({topic:bundleId,environment,installationId:body.installationId,deviceToken:body.deviceToken.toLowerCase()});
}
