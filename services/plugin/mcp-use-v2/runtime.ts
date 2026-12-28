/** Production entrypoint for the read-only MCP sidecar only. The existing
 *  maintained issuer owns OAuth, owner browser login and the dashboard /.
 *  No synthetic fallback, credentials, DB, shell or public login endpoint. */
import {createServer} from "node:http";
import {readFile, lstat} from "node:fs/promises";
import {createWaypointCanonical,ORIGIN,ISSUER,SCOPE,DISCOVERY} from "./src/canonical.ts";
import {createAuthoritySocketClient} from "./src/auth/authority-socket.ts";
const path="/run/waypoint-config/canonical.json";
if(process.env.WAYPOINT_CANONICAL_ENABLED!=="1")throw Error("Canonical runtime not enabled");
const stat=await lstat(path);
if(!stat.isFile()||(stat.mode&0o022)!==0||stat.size>16384)throw Error("Invalid canonical configuration file");
const config=JSON.parse(await readFile(path,"utf8"));
if(Object.keys(config).sort().join()!=="clientId,issuerMetadata,ownerGithubId"||config.issuerMetadata?.issuer!==ISSUER||
  !config.issuerMetadata.scopes_supported?.includes(SCOPE))throw Error("Invalid canonical binding");
const a=createAuthoritySocketClient({directory:"/run/waypoint-authority",socket:"/run/waypoint-authority/authority.sock"});
const build=JSON.parse(await readFile(new URL("./.mcp-use/build/manifest.json",import.meta.url),"utf8"));
const route=createWaypointCanonical({enabled:true,mcpOnly:true,...config,...a,build});
if(!await a.ready())throw Error("Trusted issuer socket is not ready");
const server=createServer(async(req,res)=>{
 const fail=(status:number)=>{if(!res.headersSent)res.writeHead(status,{"cache-control":"no-store"});res.end();};
 try{
  if(req.url==="/healthz"&&req.method==="GET"){fail(await a.ready()?200:503);return;}
  if(req.url!=="/mcp"&&req.url!==DISCOVERY){fail(404);return;}
  const hosts=[],authorization:string[]=[];const headers=new Headers();
  for(let i=0;i<req.rawHeaders.length;i+=2){
    const k=req.rawHeaders[i].toLowerCase(),v=req.rawHeaders[i+1];
    if(k==="host")hosts.push(v);
    if(k==="authorization")authorization.push(v);
    if(["authorization","accept","content-type","mcp-protocol-version","mcp-session-id","user-agent","last-event-id"].includes(k))headers.append(k,v);
  }
  if(hosts.length!==1||hosts[0]!=="waypoint.403.wtf"){fail(404);return;}
  if(req.method==="POST"&&!/^application\/json(?:;\s*charset=utf-8)?$/i.test(headers.get("content-type")??"")){fail(415);return;}
  const chunks=[];let count=0;
  for await(const chunk of req){count+=chunk.length;if(count>16384){fail(413);return;}chunks.push(chunk);}
  const body=Buffer.concat(chunks,count);
  if(req.method!=="POST"&&body.length){fail(400);return;}
  const signal=AbortSignal.timeout(6500);
  const r=await route(new Request(ORIGIN+req.url,{method:req.method,headers,signal,
    ...(req.method==="POST"?{body}:{})}),{rawTarget:req.url,authorization});
  // Stateless MCP response is bounded. No forwarding of issuer cookies or
  // secrets. The iframe/resource data is served only by the verified handler.
  const rr=r.body?.getReader();
  const pieces:Uint8Array[]=[];let size=0;
  if(rr){
    const timed=new Promise<never>((_,reject)=>signal.addEventListener("abort",()=>{void rr.cancel().catch(()=>{});reject(Error("timeout"));},{once:true}));
    while(true){if(signal.aborted)throw Error("timeout");const v=await Promise.race([rr.read(),timed]);if(v.done)break;size+=v.value.length;if(size>1048576){await rr.cancel();fail(503);return;}pieces.push(v.value);}
    rr.releaseLock();
  }
  const output=Buffer.concat(pieces,size);
  const h:Record<string,string>={"cache-control":"no-store"};
  for(const key of ["content-type","www-authenticate","mcp-protocol-version","mcp-session-id","allow","retry-after"]){const v=r.headers.get(key);if(v!==null)h[key]=v;}
  res.writeHead(r.status,h);res.end(output);
 }catch{fail(503);}
});
server.requestTimeout=8000;server.headersTimeout=4000;server.keepAliveTimeout=1000;server.maxHeadersCount=32;
server.listen(8080,"0.0.0.0");
