import {WIDGET_PATH,WIDGET_RESOURCE,WIDGET_SCOPE} from './issuer.mjs';
const common={'cache-control':'private, no-store','x-content-type-options':'nosniff'};
const empty=status=>new Response(null,{status,headers:{...common,...(status===401?{'www-authenticate':'Bearer'}:{})}});
// Until a trusted producer is configured, report unavailable rather than fabricating counts.
const unavailable=Object.freeze({schemaVersion:1,kind:'waypoint.widget-stats',availability:'unavailable',
 observed_at:null,date:null,timezone:null,scheduled_total:null,done:null,streak_days:null,state:'unknown',synthetic:false});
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
  if(!readStats)return Response.json(unavailable,{headers:common});
  try {
   const stats=await readStats();
   const keys=Object.keys(unavailable);
   if(stats?.schemaVersion!==1 || stats.kind!=='waypoint.widget-stats' || stats.synthetic!==false ||
      !['ready','unavailable','stale'].includes(stats.availability) ||
      Object.keys(stats).length!==keys.length || !keys.every(key=>Object.hasOwn(stats,key)))return empty(503);
   if(stats.availability==='ready' && (!Number.isSafeInteger(stats.done)||!Number.isSafeInteger(stats.scheduled_total)||
      stats.done<0||stats.done>stats.scheduled_total||stats.scheduled_total>4096))return empty(503);
   return Response.json(stats,{headers:common});
  } catch{return empty(503);}
 };
}
