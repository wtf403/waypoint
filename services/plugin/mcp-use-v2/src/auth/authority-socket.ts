/** Exact local read-only authority transport. No issuer DB, cookie, GitHub login,
 *  secrets, shell commands, TCP endpoints or arbitrary RPC are exported. */
import {createServer,request,type Server} from "node:http";
import {lstat,chmod,realpath} from "node:fs/promises";
import {dirname,resolve} from "node:path";
const SCOPE="waypoint.canonical.read",ORIGIN="https://waypoint.403.wtf";
const route="/waypoint-canonical-authority/v1";
const max=8192;
type Authority={
 introspect:(token:string,signal:AbortSignal)=>Promise<unknown>;
 currentEnrollment:(subject:string,signal:AbortSignal)=>Promise<unknown>;
};
type LocalConfig={socket:string;directory:string};
const bounded=(v:unknown):v is string=>typeof v==="string"&&/^[!-~]{1,512}$/.test(v);
const token=(v:unknown):v is string=>typeof v==="string"&&/^[A-Za-z0-9_-]{24,2048}$/.test(v);
const record=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==="object"&&!Array.isArray(v);
const deny=()=>{throw Error("Canonical authority unavailable")};
function canonicalPath(c:LocalConfig){if(resolve(c.directory)!==c.directory||dirname(c.socket)!==c.directory||c.socket!==c.directory+"/authority.sock")deny();}
async function safeDirectory(c:LocalConfig){
 canonicalPath(c);if(await realpath(c.directory)!==c.directory)deny();const d=await lstat(c.directory);
 // No symlink, world access or group write is permitted. Operator owns
 // the parent directory, and only the dedicated service group can traverse.
 if(!d.isDirectory()||(d.mode&0o007)!==0||(d.mode&0o020)!==0)deny();
 return d;
}
async function readBounded(msg:AsyncIterable<Buffer>){const chunks=[];let count=0;for await(const b of msg){count+=b.length;if(count>max)deny();chunks.push(b);}return JSON.parse(Buffer.concat(chunks).toString("utf8"));}
function minimalClaims(value:unknown){
 if(!record(value)||value.active!==true||value.scope!==SCOPE||
   !(value.aud===ORIGIN+"/mcp"||(Array.isArray(value.aud)&&value.aud.length===1&&value.aud[0]===ORIGIN+"/mcp")))return {active:false};
 const keys=["active","iss","aud","client_id","azp","sub","sid","scope","token_type","iat","exp","nbf","cnf","waypoint_canonical_grant"];
 return Object.fromEntries(keys.filter(k=>Object.hasOwn(value,k)).map(k=>[k,value[k]]));
}
function minimalEnrollment(value:unknown){
 if(!record(value)||value.active!==true||value.scope!==SCOPE||value.resource!==ORIGIN+"/mcp")return null;
 const keys=["active","githubId","subject","reference","clientId","resource","scope","issuedAfter"];
 return Object.fromEntries(keys.filter(k=>Object.hasOwn(value,k)).map(k=>[k,value[k]]));
}
export async function startAuthoritySocket(o:LocalConfig&{enabled?:boolean;authority:Authority}):Promise<Server>{
 if(o.enabled!==true||(process.umask()&0o007)!==0o007)deny();
 const d=await safeDirectory(o);if(d.uid!==process.getuid?.()||typeof o.authority?.introspect!=="function"||typeof o.authority?.currentEnrollment!=="function")deny();
 // Never unlink an existing socket on startup, or take over an authority
 // endpoint from another live process. Explicit operator cleanup only.
 try{await lstat(o.socket);deny();}catch(e){if((e as NodeJS.ErrnoException).code!=="ENOENT")throw e;}
 const app=createServer(async(req,res)=>{
  const send=(status:number,value:unknown)=>{const out=Buffer.from(JSON.stringify(value));if(out.length>max){res.writeHead(503);res.end();return;}res.writeHead(status,{"content-type":"application/json","cache-control":"no-store","content-length":out.length});res.end(out)};
  const abort=new AbortController();const timer=setTimeout(()=>abort.abort(),2500);
  const fail=()=>{if(!res.headersSent)send(503,null);else res.destroy();};
  abort.signal.addEventListener("abort",fail,{once:true});
  try{
   if(req.method!=="POST"||req.url!==route||req.headers["content-type"]!=="application/json"||req.headers.cookie||req.headers.authorization){send(404,null);return;}
   const body=await readBounded(req);
   if(!record(body)||Object.keys(body).sort().join()!=="op,value"){send(400,null);return;}
   let answer;
   if(body.op==="introspect"&&token(body.value))answer=minimalClaims(await o.authority.introspect(body.value,abort.signal));
   else if(body.op==="status"&&body.value==="ready")answer={status:"ready"};
   else if(body.op==="currentEnrollment"&&bounded(body.value))answer=minimalEnrollment(await o.authority.currentEnrollment(body.value,abort.signal));
   else {send(400,null);return;}
   if(!abort.signal.aborted)send(200,answer);
  }catch{if(!abort.signal.aborted)fail();}finally{clearTimeout(timer);}
 });
 app.requestTimeout=3000;app.headersTimeout=3000;app.keepAliveTimeout=1000;app.maxHeadersCount=16;
 await new Promise<void>((ok,err)=>{app.once("error",err);app.listen(o.socket,()=>{app.off("error",err);ok();});});
 try{
  // Operator MUST start issuer with umask 007; parent owner/group and setgid
  // determine the socket group. Fail closed if ownership is not exact.
  const s=await lstat(o.socket);
  if(!s.isSocket()||s.uid!==d.uid||s.gid!==d.gid||(s.mode&0o007)!==0)deny();
  await chmod(o.socket,0o660);
  return app;
 }catch(error){app.close();throw error;}
}
export function createAuthoritySocketClient(o:LocalConfig):Authority&{ready:()=>Promise<boolean>}{
 canonicalPath(o);
 async function call(op:string,value:string,signal:AbortSignal){
  const d=await safeDirectory(o);const s=await lstat(o.socket);
  if(!s.isSocket()||s.uid!==d.uid||s.gid!==d.gid||(s.mode&0o777)!==0o660||signal.aborted)deny();
  return await new Promise<unknown>((ok,err)=>{
   const body=JSON.stringify({op,value});
   const req=request({socketPath:o.socket,path:route,method:"POST",headers:{"content-type":"application/json","content-length":Buffer.byteLength(body)},signal,timeout:3000},async res=>{
    try{if(res.statusCode!==200||res.headers["content-type"]!=="application/json")deny();ok(await readBounded(res));}catch{err(Error("Canonical authority unavailable"));}
   });
   req.on("error",()=>err(Error("Canonical authority unavailable")));req.on("timeout",()=>req.destroy());req.end(body);
  });
 }
 return {ready:async()=>{try{const v=await call("status","ready",AbortSignal.timeout(3000));return record(v)&&v.status==="ready";}catch{return false;}},introspect:async(t,s)=>{if(!token(t))deny();return call("introspect",t,s);},
  currentEnrollment:async(v,s)=>{if(!bounded(v))deny();return call("currentEnrollment",v,s);}};
}
