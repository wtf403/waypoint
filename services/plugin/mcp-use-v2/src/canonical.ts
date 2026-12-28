/** Source-only composition; never mounted by the legacy runtime or anonymous preview. */
import {MCPServer, registerViews, type ViewsManifest} from "mcp-use";
import {type OAuthMetadata} from "mcp-use/oauth";
import {z} from "zod";
import {createOpaqueReviewProvider} from "./auth/opaque-review-provider.ts";
import {assertInlineHtml, onlyZeroDomains} from "./inline-policy.ts";
import {previewResult, previewSchema, tabs} from "../views/dashboard/contract.ts";

export const ORIGIN="https://waypoint.403.wtf";
export const RESOURCE=ORIGIN+"/mcp";
export const ISSUER=ORIGIN+"/api/auth";
export const SCOPE="waypoint.canonical.read";
export const DISCOVERY="/.well-known/oauth-protected-resource/mcp";
export const REFERENCE="waypoint_canonical_grant";
/** Pre-registration contract for a trusted operator, not a registration API.
 * Both exact redirect strings must be acquired out-of-band: the reviewed
 * provider configuration and the user's actual target ChatGPT connection.
 * Do not call this with two copies of a callback from a browser request. */
export function canonicalClientPolicy(approved:string, observedHostCallback:string) {
  const u=new URL(approved);
  if(u.origin!=="https://chatgpt.com" || u.username || u.password || u.hash || u.search ||
    u.href!==approved || u.pathname==="/" || approved!==observedHostCallback || !/^\/[A-Za-z0-9_/-]+$/.test(u.pathname))
    throw Error("Exact verified ChatGPT callback required");
  return {application_type:"web",redirect_uris:[approved],token_endpoint_auth_method:"none",
    scope:SCOPE,resources:[RESOURCE],grant_types:["authorization_code"],response_types:["code"],
    require_pkce:true,skip_consent:false} as const;
}
type Authority=Parameters<typeof createOpaqueReviewProvider>[0];
type Options={
  enabled?:boolean; mcpOnly?:boolean; clientId:string; ownerGithubId:string; issuerMetadata:OAuthMetadata;
  introspect:Authority["introspect"]; currentEnrollment:Authority["currentEnrollment"];
  // This trusted, server-only callback must verify the maintained browser session,
  // its provider link and owner identity. It is not an MCP grant or authorization.
  browserIdentity?:(request:Request, signal:AbortSignal)=>Promise<{githubId:string}|null>;
  beginBrowserLogin?:(request:Request,signal:AbortSignal)=>Promise<Response>;
  build:{views:ViewsManifest;buildId:string}; timeoutMs?:number;
};
type Observed={rawTarget:string; authorization:string[]};
const headers={"cache-control":"no-store","referrer-policy":"no-referrer","x-content-type-options":"nosniff"};
const deny=(status:number)=>new Response(null,{status,headers});
const resourceChallenge=()=>new Response(null,{status:401,headers:{...headers,
  "www-authenticate":'Bearer resource_metadata="'+ORIGIN+DISCOVERY+'", scope="'+SCOPE+'"'}});
const uri=/^ui:\/\/views\/dashboard\.html\?v=[a-f0-9]{16}$/;
const html="text/html;profile=mcp-app";
function escape(s:string){return s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");}
const browserPage='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Waypoint</title><main><h1>Waypoint</h1><p>Disconnected. No provider data has been loaded.</p>'+tabs.map(([,label,detail])=>'<section><h2>'+escape(label)+'</h2><p>'+escape(detail)+'</p></section>').join('')+'</main></html>';

export function createWaypointCanonical(o:Options){
  if(o.enabled!==true) throw Error("Canonical Waypoint surface disabled");
  const timeoutMs=o.timeoutMs??3000, owner=o.ownerGithubId;
  if((o.mcpOnly!==true&&(typeof o.browserIdentity!=="function"||typeof o.beginBrowserLogin!=="function"))||o.issuerMetadata?.issuer!==ISSUER||
    !o.issuerMetadata.scopes_supported?.includes(SCOPE)||!o.issuerMetadata.code_challenge_methods_supported?.includes("S256")||
    !o.issuerMetadata.grant_types_supported?.includes("authorization_code")||
    o.issuerMetadata.authorization_endpoint!==ISSUER+"/oauth2/authorize" || o.issuerMetadata.token_endpoint!==ISSUER+"/oauth2/token")
    throw Error("Verified issuer metadata and browser authority required");
  // The issuer's advertised modes are not per-client permissions. No DCR, swaps,
  // changes to the native/Codex clients, or issuance/refresh code is performed here.
  const oauth=createOpaqueReviewProvider({enabled:true,introspect:o.introspect,currentEnrollment:o.currentEnrollment,policy:{
    resource:RESOURCE,issuer:ISSUER,scope:SCOPE,clientId:o.clientId,ownerGithubId:owner,
    referenceClaim:REFERENCE,metadata:o.issuerMetadata,timeoutMs}});
  if(!o.build || !/^[0-9a-f]{16}$/.test(o.build.buildId)||Object.keys(o.build.views).join()!=="dashboard"||
    o.build.views.dashboard.kind!=="inline") throw Error("Expected bounded inline server-side dashboard build");
  const server=new MCPServer({name:"waypoint",title:"Waypoint",version:"0.1.0",legacy:"stateless",oauth,mixedAuth:false});
  server.tool({name:"life_os.open",title:"Waypoint",description:"Open the disconnected read-only Waypoint dashboard",
    inputSchema:z.strictObject({}),outputSchema:previewSchema,view:{name:"dashboard",entrypoints:[{type:"global"}],
      csp:{connectDomains:[],resourceDomains:[],frameDomains:[]}},visibility:"app",
    annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
    ()=>({content:[{type:"text",text:"Waypoint is disconnected."}],structuredContent:previewResult}));
  server[registerViews](o.build.views,{buildId:o.build.buildId});
  server.use("mcp:resources/list",async(_ctx,next)=>{
    const result=await next(); const item=result[0];
    if(result.length!==1||item.name!=="dashboard"||item.mimeType!==html||!uri.test(item.uri))throw Error("Unexpected resource");
    return [{...item,_meta:onlyZeroDomains(item._meta)}];
  });
  server.use("mcp:resources/read",async(ctx,next)=>{
    if(ctx.view?.name!=="dashboard"||!uri.test(ctx.params.uri))throw Error("Unexpected resource");
    const r=await next(); if(!Array.isArray(r.contents))throw Error("Unexpected response"); const c=r.contents[0];
    if(r.contents.length!==1||!c||c.uri!==ctx.params.uri||c.mimeType!==html||!("text" in c)||typeof c.text!=="string")throw Error("Unexpected resource");
    assertInlineHtml(c.text);
    return {...r,contents:[{...c,_meta:onlyZeroDomains(c._meta)}]};
  });
  // Only return this guarded handler. Raw target/header observations must come
  // from the trusted HTTP adapter, never client-controlled forwarding headers.
  return async function handle(req:Request,observed:Observed):Promise<Response>{
    const u=new URL(req.url);
    if(u.origin!==ORIGIN||u.search||u.hash||!observed||observed.rawTarget!==u.pathname||!Array.isArray(observed.authorization))return deny(404);
    if(u.pathname==="/"){
      if(o.mcpOnly===true)return deny(404);
      if(req.method!=="GET")return deny(405);
      if(req.headers.has("authorization")||observed.authorization.length)return deny(401);
      const abort=new AbortController(); let t:ReturnType<typeof setTimeout>|undefined;
      try{
        const session=await Promise.race([o.browserIdentity!(req,abort.signal),new Promise<never>((_,rej)=>{
          t=setTimeout(()=>{abort.abort();rej(Error("unavailable"));},timeoutMs);})]);
        if(!session||session.githubId!==owner){
          // Existing social provider must own state/PKCE/callback. No injected
          // response may carry an arbitrary external redirect or MCP grant.
          const login=await Promise.race([o.beginBrowserLogin!(req,abort.signal),new Promise<never>((_,reject)=>{
            abort.signal.addEventListener("abort",()=>reject(Error("login unavailable")),{once:true});
          })]);
          if(abort.signal.aborted||login.status!==303) return deny(503);
          const target=new URL(login.headers.get("location")??"");
          if(target.origin!=="https://github.com"||target.pathname!=="/login/oauth/authorize"||
            target.username||target.password||target.hash||!target.searchParams.get("state")||
            !/^[A-Za-z0-9_-]{43}$/.test(target.searchParams.get("code_challenge")??"")||
            target.searchParams.get("code_challenge_method")!=="S256"||
            target.searchParams.get("redirect_uri")!==ORIGIN+"/auth/callback") return deny(503);
          const h=new Headers({...headers,location:target.href});
          for(const cookie of login.headers.getSetCookie())h.append("set-cookie",cookie);
          return new Response(null,{status:303,headers:h});
        }
        return new Response(browserPage,{headers:{...headers,"content-type":"text/html; charset=utf-8",
          "content-security-policy":"default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}});
      }catch{return deny(503);}finally{clearTimeout(t);}
    }
    if(u.pathname===DISCOVERY && req.method==="GET")return await server.fetch(req);
    if(u.pathname!=="/mcp")return deny(404);
    if(!["POST","GET","DELETE"].includes(req.method))return deny(405);
    const a=observed.authorization;
    if(a.length!==1||req.headers.get("authorization")!==a[0]||!/^Bearer [A-Za-z0-9_-]{24,2048}$/.test(a[0]))return resourceChallenge();
    return await server.fetch(req);
  };
}
