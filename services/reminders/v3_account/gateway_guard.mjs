// Parked owner read capability; not registered in existing issuer/gateway.
// Call ONLY after existing OAuth introspection + exact owner/account mapping verified.
import {createHash,createHmac} from 'node:crypto';
export const BASE='waypoint.mcp.read', READ='reminders.account.private.read';
export const AUDIENCE='https://waypoint.403.wtf/life-os/mcp';
export const CATALOG='reminders.account_catalog',CURRENT='reminders.account_current_list';
const ref=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{32,128}$/.test(v);
const nonempty=v=>typeof v==='string'&&v.length>0&&v.length<=512&&/^[!-~]+$/.test(v);
const exact=(x,k)=>!!x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===k.length&&k.every(n=>Object.hasOwn(x,n));
const hash=x=>createHash('sha256').update(x).digest('hex');
const pseudonym=(domain,x)=>hash(domain+'\0'+x);
export const ownerRef=owner=>pseudonym('waypoint-reminders-account-owner-v1',owner);
export const clientRef=client=>pseudonym('waypoint-reminders-account-client-v1',client);
export function verifiedContext(active,verifiedOwner,policy,now=Date.now()){
 // verifiedOwner is returned by the actual trusted existing owner verification,
 // never decoded directly from user input. Policy comes only from protected startup.
 if(!exact(policy,['mode','clientId','ownerRef','providerAccountRef','revision'])||policy.mode!=='owner-private-read-v3'||
    !nonempty(policy.clientId)||!ref(policy.ownerRef)||!ref(policy.providerAccountRef)||!ref(policy.revision)||
    !nonempty(verifiedOwner)||ownerRef(verifiedOwner)!==policy.ownerRef||active?.active!==true||active.sub!==verifiedOwner||
    active.client_id!==policy.clientId||active.azp!==policy.clientId||active.aud!==AUDIENCE||!nonempty(active.sid)||
    typeof active.scope!=='string'||active.scope.split(' ').length!==2||!active.scope.split(' ').includes(BASE)||!active.scope.split(' ').includes(READ)||
    !Number.isSafeInteger(active.exp)||active.exp*1000<=now)return null;
 return Object.freeze({ownerRef:policy.ownerRef,providerAccountRef:policy.providerAccountRef,revision:policy.revision,
   sessionRef:pseudonym('waypoint-reminders-account-session-v1',verifiedOwner+'\0'+policy.clientId+'\0'+active.sid),
   clientRef:clientRef(policy.clientId),expiresAtMs:active.exp*1000,scope:READ,audience:AUDIENCE});
}
export function permittedMessage(m){
 if(m?.method==='tools/list')return true;
 if(m?.method!=='tools/call'||typeof m?.params?.name!=='string')return false;
 const a=m.params.arguments;
 if(m.params.name===CATALOG)return a===undefined||exact(a,[]);
 return m.params.name===CURRENT&&exact(a,['list_alias'])&&typeof a.list_alias==='string'&&/^list-[0-9a-f]{64}$/.test(a.list_alias);
}
export function envelope(dedicatedKey,context,body,now=Date.now()){
 // Dedicated root-protected integrity key, no account token forwarded. Actual
 // gateway must call only on a trusted verifiedContext return; default no key.
 if(!Buffer.isBuffer(dedicatedKey)||dedicatedKey.length<32||!context||context.scope!==READ||context.audience!==AUDIENCE||
    !['ownerRef','providerAccountRef','revision','sessionRef','clientRef'].every(k=>ref(context[k]))||!Buffer.isBuffer(body)||body.length===0||body.length>16384||!Number.isSafeInteger(now))throw Error('unverified account context');
 const m=JSON.parse(body.toString('utf8'));if(!permittedMessage(m))throw Error('account read only');
 const expires=Math.min(context.expiresAtMs,now+30000);if(!Number.isSafeInteger(expires)||expires<=now)throw Error('account read expired');
 const value={schemaVersion:1,kind:'waypoint-reminders-owner-read-v3',ownerRef:context.ownerRef,providerAccountRef:context.providerAccountRef,revision:context.revision,
   sessionRef:context.sessionRef,clientRef:context.clientRef,scope:READ,audience:AUDIENCE,issuedAtMs:now,expiresAtMs:expires,bodySha256:hash(body)};
 const encoded=Buffer.from(JSON.stringify(value),'utf8').toString('base64url');
 return encoded+'.'+createHmac('sha256',dedicatedKey).update('waypoint-reminders-owner-v3.'+encoded).digest('hex');
}
