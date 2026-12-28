// Future, explicitly activated composition. Current service.mjs never calls this enabled.
import {createNativeAppleRoute} from './native-apple-route.mjs';
import {createPersistentNativeAppleAdapters} from './native-apple-store.mjs';
import {createProtectedNativeAppleClient,createProductionAppleKeyResolver} from './native-apple-client.mjs';
const APP_ID='com.wtf403.waypoint';
function unavailable(){throw Error('Native Apple service not provisioned');}
export async function createNativeAppleComposition({enabled=false,renewalEnabled=false,database,ownerSubject,teamId,readProtected,authorizeOwnerApproval,verifyOwnerActive,transport,keys,clock=()=>Math.floor(Date.now()/1000)}={}) {
 if(enabled!==true)return Object.freeze({route:createNativeAppleRoute({enabled:false}),verifyNativeSession:async()=>null});
 if(!database?.prepare||typeof ownerSubject!=='string'||!ownerSubject||typeof readProtected!=='function'||typeof authorizeOwnerApproval!=='function'||typeof verifyOwnerActive!=='function'||typeof transport!=='function')unavailable();
 // Purpose-specific deployment mount; no process.env or secret-store lookup in disabled path.
 const storage=await readProtected('WAYPOINT_NATIVE_STORAGE_KEY');
 if(typeof storage!=='string'||!/^[A-Za-z0-9_-]{43}$/.test(storage))unavailable();const storageKey=Buffer.from(storage,'base64url');if(storageKey.length!==32||storageKey.toString('base64url')!==storage)unavailable();
 const appleClient=await createProtectedNativeAppleClient({readProtected,teamId,audience:APP_ID,transport,clock});
 const adapters=createPersistentNativeAppleAdapters({database,ownerSubject,audience:APP_ID,storageKey,appleClient,authorizeOwnerApproval,verifyOwnerActive,renewalEnabled,clock});
 const route=createNativeAppleRoute({enabled:true,renewalEnabled,audience:APP_ID,keys:keys??createProductionAppleKeyResolver(),adapters,clock});
 // Not exposed as HTTP admin routes; future service composes only after owner/secret/DB review.
 return Object.freeze({route,verifyNativeSession:adapters.verifyNativeSession,adapters});
}
