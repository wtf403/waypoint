// Node HTTP adapter for a loopback-only gateway behind the exact HTTPS vhost.
// No credentials are accepted from forwarding headers or request arguments.
import http from 'node:http';
import {ORIGIN} from './issuer.mjs';
import {createMcpGateway} from './mcp-gateway.mjs';
import {createWidgetGateway} from './widget-gateway.mjs';

const MCP='/life-os/mcp';
const META='/.well-known/oauth-protected-resource/life-os/mcp';
const MAX_REQUEST=16384, MAX_RESPONSE=1048576;
const allowedRequestHeaders=['accept','content-type','mcp-protocol-version','mcp-session-id','last-event-id'];
const allowedResponseHeaders=['content-type','cache-control','mcp-session-id','mcp-protocol-version','www-authenticate','allow','retry-after'];
const authPaths=new Set(['/api/auth/oauth2/authorize','/api/auth/oauth2/token','/api/auth/oauth2/consent',
 '/api/auth/oauth2/revoke','/api/auth/sign-in/social','/api/auth/get-session','/api/auth/sign-out',
 '/auth/callback','/api/auth/.well-known/oauth-authorization-server','/.well-known/oauth-authorization-server/api/auth']);

async function bounded(stream,limit) {
  let size=0;const chunks=[];
  for await(const chunk of stream) {
    size+=chunk.length;
    if(size>limit)throw new Error('body too large');
    chunks.push(chunk);
  }
  return Buffer.concat(chunks,size);
}
function rawValues(rawHeaders,name) {
  const values=[];
  for(let i=0;i<rawHeaders.length;i+=2)if(rawHeaders[i].toLowerCase()===name)values.push(rawHeaders[i+1]);
  return values;
}
function status(res,code) {if(!res.headersSent)res.writeHead(code,{'cache-control':'no-store'});res.end();}

// `privateToken` is provisioned by the service manager and never returned.
// `upstream` is fixed in production; allowing injection makes isolation testable.
export function createPrivateForwarder(privateToken,upstream='http://127.0.0.1:31121/life-os/mcp') {
  if(typeof privateToken!=='string' || !/^[A-Za-z0-9_-]{43,128}$/.test(privateToken))throw Error('invalid private credential');
  const target=new URL(upstream);
  if(target.protocol!=='http:' || target.hostname!=='127.0.0.1' || target.pathname!==MCP || target.search || target.hash || target.username || target.password)
    throw Error('invalid local upstream');
  return async (request,grant)=>{
    const headers=new Headers();
    for(const name of allowedRequestHeaders) {const value=request.headers.get(name);if(value!==null)headers.set(name,value);}
    headers.set('authorization','Bearer '+privateToken);
    if(grant?.scopes?.includes('waypoint.progress.write'))headers.set('x-waypoint-progress-write','1');
    const init={method:request.method,headers,redirect:'error',signal:AbortSignal.timeout(12000)};
    if(request.method==='POST')init.body=await request.arrayBuffer();
    const result=await fetch(target,init);
    const outHeaders=new Headers();
    for(const name of allowedResponseHeaders){const value=result.headers.get(name);if(value!==null)outHeaders.set(name,value);}
    outHeaders.set('cache-control','no-store');
    const body=result.body?await bounded(result.body,MAX_RESPONSE):null;
    return new Response([204,205,304].includes(result.status)?null:body,{status:result.status,headers:outHeaders});
  };
}

export function createHttpAdapter({issuerRequest,verify,verifyWidget,readWidgetStats,forward,pageRequest,enrollmentRequest}) {
  if(typeof issuerRequest!=='function')throw Error('issuer required');
  const mcp=createMcpGateway({verify,forward});
  const widget=verifyWidget?createWidgetGateway({verify:verifyWidget,readStats:readWidgetStats}):null;
  return http.createServer({maxHeaderSize:16384},async(req,res)=>{
    try {
      const hosts=rawValues(req.rawHeaders,'host');
      const auth=rawValues(req.rawHeaders,'authorization');
      if(hosts.length!==1 || hosts[0]!=='waypoint.403.wtf' || auth.length>1 ||
         typeof req.url!=='string' || !req.url.startsWith('/') || req.url.startsWith('//'))return status(res,400);
      const q=req.url.indexOf('?');const rawPath=q<0?req.url:req.url.slice(0,q);
      if(!rawPath.startsWith('/') || rawPath.includes('#') || rawPath.includes('\\'))return status(res,400);
      if(rawPath==='/life-os/widget-stats' && (rawValues(req.rawHeaders,'transfer-encoding').length ||
         rawValues(req.rawHeaders,'content-length').some(v=>v!=='0')))return status(res,400);
      const body=await bounded(req,MAX_REQUEST);
      const url=new URL(ORIGIN+req.url);
      // Reject WHATWG normalization, percent-encoded aliases, and dot segments.
      if(url.origin!==ORIGIN || url.pathname!==rawPath)return status(res,404);
      const headers=new Headers();
      for(let i=0;i<req.rawHeaders.length;i+=2) {
        const name=req.rawHeaders[i].toLowerCase();
        if(name==='host' || name==='content-length' || name==='transfer-encoding' ||
           name.startsWith('x-forwarded-') || name==='forwarded')continue;
        headers.append(name,req.rawHeaders[i+1]);
      }
      const init={method:req.method,headers};
      if(!['GET','HEAD'].includes(req.method))init.body=body;
      else if(body.length)return status(res,400);
      const request=new Request(url,init);
      const response=rawPath===MCP || rawPath===META
        ?await mcp(request,{rawPath,authorizationValues:auth})
        :rawPath==='/life-os/widget-stats' && widget
          ?await widget(request,{rawPath,authorizationValues:auth,bodyPresent:body.length>0})
        :rawPath==='/auth/enroll' && request.method==='POST' && enrollmentRequest
          ?await enrollmentRequest(request)
        :['/','/auth/sign-in','/auth/consent','/auth/browser.js','/auth/enroll'].includes(rawPath) && pageRequest
          ?await pageRequest(request,{rawPath})
          :authPaths.has(rawPath)?await issuerRequest(request,{rawPath}):new Response(null,{status:404});
      const out={};
      for(const [name,value] of response.headers)if(name!=='set-cookie' && name!=='content-length' && name!=='connection')out[name]=value;
      const cookies=response.headers.getSetCookie();if(cookies.length)out['set-cookie']=cookies;
      const responseBody=response.body?await bounded(response.body,MAX_RESPONSE):Buffer.alloc(0);
      res.writeHead(response.status,out);res.end(responseBody);
    } catch {status(res,400);}
  });
}
