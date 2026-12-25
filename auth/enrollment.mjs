// Available only during explicit provisioning. Enrollment requires the owner’s
// verified GitHub session and writes generated secrets only to private state.
import {openSync,writeFileSync,closeSync,constants} from 'node:fs';
import {ORIGIN,NATIVE_CLIENT,INTROSPECTION_CLIENT,mcpClient} from './issuer.mjs';
export function createEnrollment({auth,ownerOnly,database,stateFile,mcpRedirectURI}) {
 if(typeof ownerOnly!=='function' || !auth || !database || typeof stateFile!=='string')throw Error('missing enrollment dependencies');
 const mcp=mcpClient(mcpRedirectURI);
 let busy=false,completed=false;
 return async function enroll(request) {
  const deny=status=>new Response(null,{status,headers:{'cache-control':'no-store'}});
  if(request.method!=='POST' || request.headers.get('origin')!==ORIGIN ||
     request.headers.get('content-type')!=='application/json')return deny(403);
  let data;try {data=await request.json();}catch{return deny(400);}
  if(!data || Array.isArray(data) || typeof data!=='object' || Object.keys(data).length)return deny(400);
  if(busy || completed)return deny(409);
  busy=true;let fd;
  try {
   const session=await auth.api.getSession({headers:request.headers});
   if(!session?.user?.id || !(await ownerOnly(session.user.id)))return deny(403);
   // Exclusive marker prevents blind retries after a partial/crashed enrollment.
   fd=openSync(stateFile,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);
   writeFileSync(fd,JSON.stringify({phase:'started'}));
   const headers=new Headers(request.headers);headers.set('origin',ORIGIN);
   const native=await auth.api.adminCreateOAuthClient({headers,body:NATIVE_CLIENT});
   const chatgpt=await auth.api.adminCreateOAuthClient({headers,body:mcp});
   const introspection=await auth.api.adminCreateOAuthClient({headers,body:INTROSPECTION_CLIENT});
   const values={nativeClientId:native.client_id,mcpClientId:chatgpt.client_id,mcpRedirectURI,
    introspectionClientId:introspection.client_id,introspectionClientSecret:introspection.client_secret};
   if(Object.values(values).some(v=>typeof v!=='string' || !v.length))throw Error('client enrollment incomplete');
   closeSync(fd);fd=undefined;
   // Replace the marker only once all credentials are available.
   writeFileSync(stateFile,JSON.stringify({phase:'complete',...values}),{mode:0o600,flag:'w'});
   completed=true;
   return Response.json({enrolled:true},{headers:{'cache-control':'no-store'}});
  } catch {
   if(fd!==undefined)try{closeSync(fd);}catch{}
   return deny(500);
  } finally {busy=false;}
 };
}
