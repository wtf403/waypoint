// Transport-independent MCP boundary. The host must preserve raw paths and
// authorization-header cardinality and forward only to its fixed local runtime.
import {ISSUER,MCP_RESOURCE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE} from './issuer.mjs';
const PATH='/life-os/mcp';
const METADATA='/.well-known/oauth-protected-resource/life-os/mcp';
const challenge=`Bearer resource_metadata="https://waypoint.403.wtf${METADATA}"`;
const headers={'cache-control':'no-store','x-content-type-options':'nosniff'};
const empty=(status,extra={})=>new Response(null,{status,headers:{...headers,...extra}});

export function createMcpGateway({verify,forward}) {
  if(typeof verify!=='function' || typeof forward!=='function')throw Error('gateway dependencies required');
  return async function handle(request,{rawPath,authorizationValues}={}) {
    const u=new URL(request.url);
    if(u.origin!=='https://waypoint.403.wtf' || rawPath!==u.pathname || u.search)
      return empty(404);
    if(rawPath===METADATA && request.method==='GET')
      return Response.json({resource:MCP_RESOURCE,authorization_servers:[ISSUER],
        scopes_supported:[MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE],bearer_methods_supported:['header']},{headers});
    if(rawPath!==PATH)return empty(404);
    if(!['GET','POST','DELETE'].includes(request.method))return empty(405,{allow:'GET, POST, DELETE'});
    if(!Array.isArray(authorizationValues) || authorizationValues.length!==1)
      return empty(401,{'www-authenticate':challenge});
    let grant;
    try { grant=await verify(authorizationValues); } catch { return empty(503); }
    if(!grant || grant.audience!==MCP_RESOURCE || !Array.isArray(grant.scopes) ||
       !grant.scopes.includes(MCP_SCOPE) || !grant.scopes.every(s=>[MCP_SCOPE,PROGRESS_WRITE_SCOPE].includes(s)) || Date.parse(grant.expires_at)<=Date.now() ||
       !Number.isFinite(Date.parse(grant.expires_at)))
      return empty(401,{'www-authenticate':challenge});
    if(request.method==='POST'){
      let message;try{message=await request.clone().json();}catch{return empty(400);}
      if(!message || Array.isArray(message) || typeof message!=='object')return empty(400);
      if(message.method==='tools/call' && ['waypoint.habit_schedule','waypoint.habit_complete'].includes(message.params?.name) &&
         !grant.scopes.includes(PROGRESS_WRITE_SCOPE))return empty(403);
    }
    // The host's fixed forwarder is responsible for request/response size caps,
    // timeouts, and replacing (never forwarding) the user's bearer credential.
    try { return await forward(request,grant); } catch { return empty(502); }
  };
}
