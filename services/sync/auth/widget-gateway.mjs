import {unavailableWidgetStats,validWidgetStats} from './widget-projection.mjs';
import {WIDGET_PATH,WIDGET_RESOURCE,WIDGET_SCOPE} from './issuer.mjs';
const common={'cache-control':'private, no-store','x-content-type-options':'nosniff'};
const empty=status=>new Response(null,{status,headers:{...common,...(status===401?{'www-authenticate':'Bearer'}:{})}});
export function createWidgetGateway({verify,readStats}) {
 if(typeof verify!=='function')throw Error('verification required');
 return async (request,{rawPath,authorizationValues,bodyPresent=false}={})=>{
  const url=new URL(request.url);
  if(url.origin!==WIDGET_RESOURCE || rawPath!==WIDGET_PATH || url.pathname!==WIDGET_PATH || url.search)return empty(404);
  if(request.method!=='GET')return new Response(null,{status:405,headers:{...common,allow:'GET'}});
  if(bodyPresent || ![null,'0'].includes(request.headers.get('content-length')) || request.headers.has('transfer-encoding') ||
     ![null,WIDGET_RESOURCE].includes(request.headers.get('origin')) || ![null,'same-origin','none'].includes(request.headers.get('sec-fetch-site')))return empty(400);
  if(!Array.isArray(authorizationValues) || authorizationValues.length!==1)return empty(401);
  let grant;try {grant=await verify(authorizationValues);}catch{return empty(503);}
  if(!grant || grant.audience!==WIDGET_RESOURCE || grant.scopes?.length!==1 || grant.scopes[0]!==WIDGET_SCOPE ||
     !Number.isFinite(Date.parse(grant.expires_at)) || Date.parse(grant.expires_at)<=Date.now())return empty(401);
  if(!readStats)return Response.json(unavailableWidgetStats,{headers:common});
  try {
   const stats=await readStats();
   if(!validWidgetStats(stats))return empty(503);
   return Response.json(stats,{headers:common});
  } catch{return empty(503);}
 };
}
