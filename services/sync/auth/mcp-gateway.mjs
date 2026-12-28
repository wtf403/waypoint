// Transport-independent MCP boundary. The host must preserve raw paths and
// authorization-header cardinality and forward only to its fixed local runtime.
import {ORIGIN,ISSUER,MCP_RESOURCE,MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE,CANONICAL_CIMD_SCOPE} from './issuer.mjs';
import {LEARNING_READ_SCOPE,learningGrantAllowed,isLearningCall,isLearningList} from './learning-access.mjs';
const PATH='/life-os/mcp';
const METADATA='/.well-known/oauth-protected-resource/life-os/mcp';
const CANONICAL_PATH='/mcp';
const CANONICAL_MCP_RESOURCE=ORIGIN+CANONICAL_PATH;
const CANONICAL_METADATA='/.well-known/oauth-protected-resource/mcp';
const headers={'cache-control':'no-store','x-content-type-options':'nosniff'};
const empty=(status,extra={})=>new Response(null,{status,headers:{...headers,...extra}});
// Source-reviewed narrow initial read surface, not a live catalogue receipt.
// Canonical new mode does not forward arbitrary commands or future tools.
const CANONICAL_METHODS=new Set(['initialize','notifications/initialized','ping','tools/list',
  'resources/list','resources/templates/list','resources/read','tools/call']);
const CANONICAL_READ_TOOLS=new Set(['life_os.open','life_os.read','waypoint.progress','waypoint.widget_stats','waypoint.calendar_board']);
const UI_RESOURCE=/^ui:\/\/life-os-preview\/today-v(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})$/;
const validRpcId=id=>(typeof id==='string'&&id.length>0&&id.length<=256)||Number.isSafeInteger(id);
function unpaginatedToolListRequest(message) {
  return message.jsonrpc==='2.0'&&validRpcId(message.id)&&
    (message.params===undefined||(message.params&&typeof message.params==='object'&&
      !Array.isArray(message.params)&&Object.keys(message.params).length===0));
}
async function filterCanonicalToolList(response,requestId) {
  // The reviewed upstream uses json_response=True and one small, complete
  // catalog. Do not attempt to invent cursor semantics or buffer/rewrite SSE.
  // Any unreviewed catalog shape is denied, not passed through.
  if(!(response instanceof Response)||response.status!==200||
     !/^application\/json(?:;\s*charset=utf-8)?$/i.test(response.headers.get('content-type')??''))throw new Error('Canonical catalog unsupported');
  const body=await response.json();
  if(!body||typeof body!=='object'||Array.isArray(body)||body.jsonrpc!=='2.0'||body.id!==requestId||
     Object.keys(body).sort().join(',')!=='id,jsonrpc,result'||!body.result||
     typeof body.result!=='object'||Array.isArray(body.result)||
     Object.keys(body.result).length!==1||!Object.hasOwn(body.result,'tools')||
     !Array.isArray(body.result.tools)||body.result.tools.length>128)throw new Error('Canonical catalog malformed');
  const seen=new Set(),allowed=[];
  for(const tool of body.result.tools) {
    if(!tool||typeof tool!=='object'||Array.isArray(tool)||typeof tool.name!=='string'||
       !tool.name.length||tool.name.length>256||seen.has(tool.name))throw new Error('Canonical catalog ambiguous');
    seen.add(tool.name);
    if(!CANONICAL_READ_TOOLS.has(tool.name))continue;
    // Reviewed implementation allowlist is the real boundary. Require the
    // supported read-only catalog annotation too; it is not authority alone.
    if(tool.annotations?.readOnlyHint!==true||tool.annotations.destructiveHint!==false)
      throw new Error('Canonical tool is not declared read-only');
    allowed.push(tool);
  }
  const h=new Headers(response.headers);h.delete('content-length');h.delete('content-encoding');
  h.set('cache-control','no-store');h.set('content-type','application/json');
  return Response.json({jsonrpc:'2.0',id:requestId,result:{tools:allowed}},{headers:h});
}
function sameCanonicalGrant(a,b,resource) {
  return !!b && a.subject===b.subject&&a.audience===resource&&b.audience===resource&&
    typeof a.canonicalEpoch==='string'&&a.canonicalEpoch===b.canonicalEpoch&&
    a.expires_at===b.expires_at&&Date.parse(b.expires_at)>Date.now()&&
    Array.isArray(b.scopes)&&b.scopes.length===1&&b.scopes[0]===MCP_SCOPE;
}

export function createMcpGateway({verify,forward,canonicalMcpEnabled=false,canonicalChatgptCimdEnabled=false,learning=null}) {
  if(typeof verify!=='function' || typeof forward!=='function' ||
     (canonicalChatgptCimdEnabled===true && canonicalMcpEnabled!==true))throw Error('gateway dependencies required');
  return async function handle(request,{rawPath,authorizationValues}={}) {
    const u=new URL(request.url);
    if(u.origin!=='https://waypoint.403.wtf' || rawPath!==u.pathname || u.search)
      return empty(404);
    const canonical=canonicalMcpEnabled===true && (rawPath===CANONICAL_PATH || rawPath===CANONICAL_METADATA);
    const path=canonical?CANONICAL_PATH:PATH;
    const metadataPath=canonical?CANONICAL_METADATA:METADATA;
    const resource=canonical?CANONICAL_MCP_RESOURCE:MCP_RESOURCE;
    const challenge=`Bearer resource_metadata="https://waypoint.403.wtf${metadataPath}"`;
    if(rawPath===metadataPath && request.method==='GET')
      return Response.json({resource,authorization_servers:[ISSUER],
        scopes_supported:canonical?(canonicalChatgptCimdEnabled===true?[CANONICAL_CIMD_SCOPE]:[MCP_SCOPE,OFFLINE_SCOPE]):[MCP_SCOPE,OFFLINE_SCOPE,PROGRESS_WRITE_SCOPE,...(learning?[LEARNING_READ_SCOPE]:[])],bearer_methods_supported:['header']},{headers});
    if(rawPath!==path)return empty(404);
    const isolated=canonical&&canonicalChatgptCimdEnabled===true;
    if(isolated&&request.method!=='POST')return empty(405,{allow:'POST'});
    if(!['GET','POST','DELETE'].includes(request.method))return empty(405,{allow:'GET, POST, DELETE'});
    if(!Array.isArray(authorizationValues) || authorizationValues.length!==1)
      return empty(401,{'www-authenticate':challenge});
    let grant;
    try { grant=await verify(authorizationValues,resource); } catch { return empty(503); }
    if(!grant || grant.audience!==resource || !Array.isArray(grant.scopes) ||
       !grant.scopes.includes(MCP_SCOPE) || (canonical&&grant.learning!==undefined) ||
       !grant.scopes.every(s=>canonical?s===MCP_SCOPE:
         [MCP_SCOPE,PROGRESS_WRITE_SCOPE].includes(s)||(s===LEARNING_READ_SCOPE&&learningGrantAllowed(grant,learning))) || Date.parse(grant.expires_at)<=Date.now() ||
       !Number.isFinite(Date.parse(grant.expires_at)))
      return empty(401,{'www-authenticate':challenge});
    let forwardedRequest=request,catalogRequestId=null;
    if(request.method==='POST'){
      let message;try{message=await request.clone().json();}catch{return empty(400);}
      if(!message || Array.isArray(message) || typeof message!=='object')return empty(400);
      // Separate legacy Learning read: exact approved list operation only.
      // No Learning invocation in either canonical mode, no ambient cookies,
      // no mutation even if an unreviewed caller invents a write claim.
      if(isLearningCall(message) && (canonical||!isLearningList(message)||!learningGrantAllowed(grant,learning)||request.headers.has('cookie')))
        return empty(403);
      if(message.method==='tools/call' && ['waypoint.habit_schedule','waypoint.habit_complete'].includes(message.params?.name) &&
         !grant.scopes.includes(PROGRESS_WRITE_SCOPE))return empty(403);
      if(isolated&&(!CANONICAL_METHODS.has(message.method)||
        (message.method==='tools/call'&&!CANONICAL_READ_TOOLS.has(message.params?.name))||
        (message.method==='resources/read'&&(typeof message.params?.uri!=='string'||!UI_RESOURCE.test(message.params.uri)))))return empty(403);
      if(isolated) {
        if(message.method==='tools/list') {
          if(!unpaginatedToolListRequest(message))return empty(403);
          catalogRequestId=message.id;
        }
        // Forward the exact parsed and validated JSON shape, not ambiguous
        // original bytes whose duplicate-key handling could differ upstream.
        const h=new Headers(request.headers);h.delete('content-length');
        forwardedRequest=new Request(request.url,{method:'POST',headers:h,body:JSON.stringify(message)});
      }
    }
    // The host's fixed forwarder is responsible for request/response size caps,
    // timeouts, and replacing (never forwarding) the user's bearer credential.
    try {
      if(!isolated)return await forward(request,grant);
      // Verify again after parsing and before the fixed read-only upstream;
      // then independently recheck before publishing the buffered result.
      // A retired generation cannot return data from an in-flight read.
      if(!sameCanonicalGrant(grant,await verify(authorizationValues,resource),resource))
        return empty(401,{'www-authenticate':challenge});
      let response=await forward(forwardedRequest,Object.freeze({subject:grant.subject,audience:grant.audience,
        scopes:Object.freeze([MCP_SCOPE]),expires_at:grant.expires_at}));
      if(catalogRequestId!==null)response=await filterCanonicalToolList(response,catalogRequestId);
      if(!sameCanonicalGrant(grant,await verify(authorizationValues,resource),resource))
        return empty(401,{'www-authenticate':challenge});
      return response;
    } catch { return empty(502); }
  };
}
