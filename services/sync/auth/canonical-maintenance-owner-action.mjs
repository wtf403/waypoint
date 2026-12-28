// Reuse ONLY the existing /auth/enroll owner interaction in a separately
// root-reviewed, canonical-OFF maintenance window. No client/redirect/body
// choices, new endpoint, cookie export or generic provider administration.
import {lstatSync,mkdirSync,realpathSync} from 'node:fs';
import {join} from 'node:path';
import {ORIGIN} from './issuer.mjs';
import {provisionCanonicalIntrospector,prepareCanonicalActivationProposal} from './canonical-introspector-provisioning.mjs';
const DENIED='Canonical maintenance owner action unavailable';
const NO_STORE={'cache-control':'no-store'};
function require(ok){if(!ok)throw Error(DENIED);}
function fixedPrivateDirectory(){
  // Existing StateDirectory and its systemd-managed private counterpart;
  // no permission loosening or unrelated host paths.
  const state=realpathSync('/var/lib/waypoint-auth');
  require(['/var/lib/waypoint-auth','/var/lib/private/waypoint-auth'].includes(state));
  const s=lstatSync(state);require(s.isDirectory()&&s.uid===process.geteuid()&&!(s.mode&0o022));
  const child=join(state,'canonical-introspector-maintenance');
  try{mkdirSync(child,{mode:0o700});}catch(e){if(e?.code!=='EEXIST')throw e;}
  const d=lstatSync(child);require(realpathSync(child)===child&&d.isDirectory()&&d.uid===process.geteuid()&&(d.mode&0o777)===0o700);
  return child;
}
// Testable data capability; production service passes no alternate directory.
export function createCanonicalMaintenanceOwnerAction({window,database,config,issuer,privateDirectory=fixedPrivateDirectory}){
  require(window&&['provision','proposal'].includes(window.operation)&&typeof window.guard==='function'&&typeof window.consume==='function'&&typeof issuer?.auth?.api?.getSession==='function'&&typeof issuer.ownerOnly==='function');
  const operation=window.operation,reviewed=window.reviewedReceiptSha256;let busy=false;
  // Current actual owner lookup can await. Recheck the root-held window
  // synchronously after it too, including the provisioner's last owner
  // check immediately before writing its exact receipt/proposal.
  const checkedOwner=async id=>{
    if(!await issuer.ownerOnly(id))return false;
    try{window.guard();return true;}catch{return false;}
  };
  return async function ownerAction(request){
    let ownerAttempt=false;
    try{
      window.guard();
      const url=new URL(request.url);require(request.method==='POST'&&url.origin===ORIGIN&&url.pathname==='/auth/enroll'&&!url.search&&
        request.headers.get('origin')===ORIGIN&&!request.headers.has('authorization')&&request.headers.get('content-type')==='application/json');
      // The existing trusted browser sends exactly the fixed empty object.
      const reader=request.body?.getReader();require(reader);
      const body=Buffer.alloc(2);let size=0;
      try{for(;;){const {done,value}=await reader.read();if(done)break;
        if(size+value.byteLength>body.length){await reader.cancel();throw Error(DENIED);}
        body.set(value,size);size+=value.byteLength;}}
      finally{reader.releaseLock();}
      require(size===2&&body[0]===0x7b&&body[1]===0x7d);
      const cookie=request.headers.get('cookie');require(typeof cookie==='string'&&cookie.length>0&&cookie.length<=8192);
      const headers=new Headers({origin:ORIGIN,cookie});
      const principal=await issuer.auth.api.getSession({headers});
      require(typeof principal?.user?.id==='string'&&principal.session?.userId===principal.user.id&&await checkedOwner(principal.user.id));
      window.guard(); // before the fixed owner-private state directory can be created
      require(!busy);busy=true;ownerAttempt=true; // one in-process owner action, no competing requests
      const directory=privateDirectory();
      const input={database,config,ownerAuth:issuer.auth,ownerOnly:checkedOwner,guard:window.guard,headers,directory};
      const result=operation==='provision'?await provisionCanonicalIntrospector(input):
        await prepareCanonicalActivationProposal({...input,reviewedReceiptSha256:reviewed,ownerApprovedActivationProposal:true});
      require(result.canonicalActive===false&&(operation==='provision'?result.prepared===true:result.proposalPrepared===true&&result.authorizedForLiveActivation===false));
      // Existing UI understands enrolled=true. Page text distinguishes
      // one-use preparation from active OAuth. No receipt/digest/id/secret.
      return Response.json({enrolled:true},{headers:NO_STORE});
    }catch{return new Response(null,{status:404,headers:NO_STORE});}
    finally{if(ownerAttempt)window.consume();} // no retry within this authenticated owner action window
  };
}
