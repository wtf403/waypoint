// Synthetic exact predecessor vs merged HTTP routing; isolated loopback only.
import assert from 'node:assert/strict';
import http from 'node:http';
import {once} from 'node:events';
import {createHttpAdapter as old} from '../../base/auth/http-adapter.mjs';
import {createHttpAdapter as merged} from './http-adapter.mjs';
const response=(body,status=200)=>Response.json(body,{status,headers:{'cache-control':'no-store'}});
const grant={audience:'https://waypoint.403.wtf/life-os/mcp',scopes:['waypoint.mcp.read'],expires_at:new Date(Date.now()+60000).toISOString()};
const calls=[];
const options={
 issuerRequest:async(req,{rawPath})=>response({fixture:'issuer',method:req.method,path:rawPath}),
 verify:async values=>values[0]==='Bearer fictional-read'?grant:null,
 forward:async(req)=>response({fixture:'forward',method:req.method}),
 nativeAppleRequest:async(req,{rawPath,authorizationValues,cookieValues,contentTypes})=>response({fixture:'native',method:req.method,path:rawPath,authorization:authorizationValues.length,cookies:cookieValues.length,contentTypes:contentTypes.length}),
 enrollmentRequest:async()=>response({fixture:'enroll'}),
 pageRequest:async(req,{rawPath})=>response({fixture:'page',path:rawPath}),
};
async function started(make,opts){
 const server=make(opts);server.listen(0,'127.0.0.1');await once(server,'listening');
 return {server,port:server.address().port};
}
function req(port,path,{method='GET',headers={},body}={}){
 return new Promise((resolve,reject)=>{
  const r=http.request({host:'127.0.0.1',port,path,method,headers:{Host:'waypoint.403.wtf',...headers,...(body?{'Content-Length':Buffer.byteLength(body)}:{})}},res=>{
   const chunks=[];res.on('data',b=>chunks.push(b));res.on('end',()=>resolve({status:res.statusCode,body:Buffer.concat(chunks).toString(),authenticate:res.headers['www-authenticate']??null,allow:res.headers.allow??null}));
  });r.on('error',reject);r.end(body);
 });
}
const a=await started(old,options),b=await started(merged,options);
const JSON_POST={method:'POST',headers:{'Content-Type':'application/json'},body:'{}'};
try{
 const routes=[
  ['/'],['/auth/sign-in'],['/auth/consent'],['/auth/enroll',JSON_POST],
  ['/api/auth/oauth2/authorize'],['/api/auth/oauth2/token',JSON_POST],['/api/auth/get-session'],['/auth/callback'],
  ['/.well-known/oauth-protected-resource/life-os/mcp'],['/life-os/mcp'],
  ['/life-os/mcp',{headers:{Authorization:'Bearer fictional-read'}}],
  ['/life-os/widget-stats'],['/not-a-waypoint-route'],
 ];
 for(const path of ['challenge','exchange','v2/challenge','v2/exchange','v2/refresh','v2/revoke']){
  routes.push(['/api/native/apple/'+path],['/api/native/apple/'+path,JSON_POST]);
 }
 for(const path of ['connect','oauth/callback','oauth/result','list-candidates','select','read-selected','disconnect']){
  routes.push(['/api/integrations/notebook/'+path],['/api/integrations/notebook/'+path,JSON_POST]);
 }
 for(const [url,opts] of routes)assert.deepEqual(await req(b.port,url,opts),await req(a.port,url,opts),url);
 console.log('PASS',routes.length,'exact old/new disabled HTTP path/method/body/challenge comparisons; native Apple routes forwarded to unchanged handlers; Notebook routes absent');
 const c=await started(merged,{...options,notebookRequest:async(req,ctx)=>{calls.push(ctx.rawPath);return response({fixture:'notebook',count:ctx.intentValues.length})}});
 try{
  const result=await req(c.port,'/api/integrations/notebook/connect',{...JSON_POST,headers:{...JSON_POST.headers,Origin:'https://waypoint.403.wtf','X-Waypoint-Notebook-Action':'connect',Cookie:'fixture=fictional'}});
  assert.equal(result.status,200);assert.equal(JSON.parse(result.body).count,1);
  assert.equal((await req(c.port,'/api/integrations/notebook/unknown')).status,404);
  assert.equal((await req(c.port,'/api/native/apple/v2/challenge',JSON_POST)).status,200);
  assert.deepEqual(calls,['/api/integrations/notebook/connect']);
  console.log('PASS optional Notebook exact path isolated, native Apple still dispatches; no real provider or owner session');
 }finally{await new Promise(resolve=>c.server.close(resolve))}
}finally{for(const x of [a,b])await new Promise(resolve=>x.server.close(resolve))}
