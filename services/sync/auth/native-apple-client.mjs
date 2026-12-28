// Non-enabled, operator-constructed Apple client. No credential reads or network on import.
import {importPKCS8,SignJWT,createRemoteJWKSet} from 'jose';
import {APPLE_ISSUER,APPLE_JWKS} from './native-apple-policy.mjs';
const APP_ID='com.wtf403.waypoint';
const TOKEN_URL=APPLE_ISSUER+'/auth/token';
const REVOKE_URL=APPLE_ISSUER+'/auth/revoke';
const validText=(x,max)=>typeof x==='string'&&x.length>0&&x.length<=max&&!/[\x00-\x1f\x7f]/.test(x);
const kid=x=>typeof x==='string'&&/^[A-Z0-9]{10}$/.test(x);
function unavailable(){throw Error('Apple authorization unavailable');}
const validKey=x=>typeof x==='string'&&x.length<=16384&&x.startsWith('-----BEGIN PRIVATE KEY-----')&&x.trimEnd().endsWith('-----END PRIVATE KEY-----');
async function boundedJSON(response){
 if(!(response instanceof Response)||response.status!==200||!/^application\/json(?:\s*;|$)/i.test(response.headers.get('content-type')??'')||!response.body)unavailable();
 const reader=response.body.getReader(),pieces=[];let size=0;
 try {for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>32768){await reader.cancel();unavailable();}pieces.push(Buffer.from(value));}}finally{reader.releaseLock();}
 return JSON.parse(Buffer.concat(pieces,size).toString('utf8'));
}
export async function createAppleAuthorizationClient({audience,teamId,keyId,p8,transport,clock=()=>Math.floor(Date.now()/1000)}={}) {
 // An injected transport is mandatory; disabled service never creates this instance. A future
 // activated composition supplies reviewed restricted fetch with no forwarding or request logging.
 if(!validText(audience,128)||!/^([A-Za-z0-9-]+\.)+[A-Za-z0-9-]+$/.test(audience)||!kid(teamId)||!kid(keyId)||!validKey(p8)||typeof transport!=='function'||typeof clock!=='function')unavailable();
 let key;try{key=await importPKCS8(p8,'ES256');}catch{unavailable();}
 async function secret(){const t=clock();if(!Number.isSafeInteger(t))unavailable();return new SignJWT({}).setProtectedHeader({alg:'ES256',kid:keyId}).setIssuer(teamId).setSubject(audience).setAudience(APPLE_ISSUER).setIssuedAt(t).setExpirationTime(t+300).sign(key);}
 async function send(url,fields){const form=new URLSearchParams({client_id:audience,client_secret:await secret(),...fields});return transport(url,{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded','accept':'application/json'},body:form.toString(),redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});}
 return Object.freeze({
  // Native auth only: no redirect URI supplied because ASAuthorization native request did not use one.
  async exchangeCode({authorizationCode,audience:requested}){try{
   if(requested!==audience||!validText(authorizationCode,8192))unavailable();
   const v=await boundedJSON(await send(TOKEN_URL,{grant_type:'authorization_code',code:authorizationCode}));
   if(!v||typeof v!=='object'||!validText(v.id_token,16384)||!validText(v.refresh_token,8192)||!validText(v.access_token,8192)||String(v.token_type).toLowerCase()!=='bearer'||!Number.isSafeInteger(v.expires_in)||v.expires_in<=0||v.expires_in>86400)unavailable();
   // Only the refresh token is needed for account revocation/validation lifecycle. Discard transient access token.
   return Object.freeze({identityToken:v.id_token,refreshToken:v.refresh_token});
  }catch{unavailable();}},
  // Called only by separately authorized owner lifecycle operation; never invoked automatically by sign-in.
  async revokeRefreshToken(refreshToken){try{
   if(!validText(refreshToken,8192))unavailable();const response=await send(REVOKE_URL,{token:refreshToken,token_type_hint:'refresh_token'});
   if(!(response instanceof Response)||response.status!==200)unavailable();if(response.body)await response.body.cancel();return true;
  }catch{unavailable();}},
 });
}
// Future operator-only composition. Names identify protected inputs, are not values or fallbacks.
// This helper is not called by current service.mjs; never read environment/GitHub secrets automatically.
export async function createProtectedNativeAppleClient({readProtected,teamId,audience=APP_ID,transport,clock}={}){
 if(typeof readProtected!=='function'||audience!==APP_ID)unavailable();
 return createAppleAuthorizationClient({audience,teamId,keyId:await readProtected('WAYPOINT_APPLE_SIGN_IN_KEY_ID'),p8:await readProtected('WAYPOINT_APPLE_SIGN_IN_P8'),transport,clock});
}
export function createProductionAppleKeyResolver(){
 // Fixed official key endpoint, not any request-provided URL. Future composition only.
 return createRemoteJWKSet(new URL(APPLE_JWKS),{timeoutDuration:5000,cooldownDuration:30000,cacheMaxAge:600000});
}
// APNs device push is a separate capability: neither this config nor APNs signing key is needed
// for Apple identity exchange. A separately enabled sandbox sender must use this profile.
export async function readProtectedApnsSandboxProfile({readProtected,teamId,environment,topic}={}){
 if(typeof readProtected!=='function'||!kid(teamId)||environment!=='sandbox'||topic!==APP_ID)unavailable();
 const keyId=await readProtected('WAYPOINT_APNS_SANDBOX_KEY_ID');const p8=await readProtected('WAYPOINT_APNS_SANDBOX_P8');
 if(!kid(keyId)||!validKey(p8))unavailable();return Object.freeze({teamId,keyId,p8,topic,environment:'sandbox'});
}
