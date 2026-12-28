// Strictly fictional composition fixtures. Never read production credentials,
// account records, Notebook data or network. Real HTTP only isolated loopback.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {mkdtempSync,mkdirSync,writeFileSync,chmodSync,symlinkSync,linkSync,lstatSync,realpathSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import http from 'node:http';
import {once} from 'node:events';
import {createActivatedNotebook,openNotebookDatabase,validateNotebookAccess} from './notebook-activation.mjs';
import {createHttpAdapter} from './http-adapter.mjs';
import {READ_SCOPE,CALLBACK} from '../integrations/notebook/adapter.mjs';
const ORIGIN='https://waypoint.403.wtf',P='/api/integrations/notebook/';
const CLIENT_ID='WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_ID',SECRET='WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_SECRET',KEY='WAYPOINT_NOTEBOOK_STORAGE_KEY';
const APPROVED='100000000000-fictional-dedicated.apps.googleusercontent.com';
const OTHER='200000000000-fictional-other.apps.googleusercontent.com';
const POLICY=Object.freeze({schemaVersion:1,mode:'owner-selected-readonly-v1',dedicatedClientApproved:true,clientId:APPROVED,scope:READ_SCOPE,callback:CALLBACK});
const A='550e8400-e29b-41d4-a716-446655440000',B='550e8400-e29b-41d4-a716-446655440001',S='770e8400-e29b-41d4-a716-446655440111';
const now=Date.parse('2027-01-02T00:00:00Z');
function fixture({policy=POLICY,actualClient=APPROVED,key=Buffer.alloc(32,17).toString('base64url'),missing,ownerActive=true,dbFn,scope=READ_SCOPE}={}){
 const log={probe:[],read:[],owner:0,db:0,fetch:[]};let db;
 const issuer={auth:{api:{async getSession({headers,query}){log.owner++;assert.deepEqual([...headers.keys()],['cookie']);assert.deepEqual(query,{disableCookieCache:true,disableRefresh:true});const c=headers.get('cookie');if(!ownerActive||!['fixture=owner-A','fixture=owner-B'].includes(c))return null;return {user:{id:'fixture-owner'},session:{id:c==='fixture=owner-A'?'sessionA':'sessionB',userId:'fixture-owner',expiresAt:new Date(now+3600000)}};}}},ownerOnly:async o=>{log.owner++;return o==='fixture-owner'&&ownerActive},resolveOwnerSubject:async()=>{log.owner++;return ownerActive?'fixture-owner':null}};
 const probe=async name=>{log.probe.push(name);assert([CLIENT_ID,SECRET,KEY].includes(name));return name!==missing;};
 const read=async name=>{log.read.push(name);assert([CLIENT_ID,SECRET,KEY].includes(name));return name===KEY?key:name===CLIENT_ID?actualClient:'fictional-secret';};
 const fetcher=async(raw,init)=>{
  const url=String(raw);log.fetch.push([url,init.method]);assert.equal(init.credentials,'omit');assert.equal(init.redirect,'error');assert.equal(init.cache,'no-store');
  if(url==='https://oauth2.googleapis.com/token'){
   assert.equal(init.body.get('client_id'),APPROVED);assert.equal(init.body.get('client_secret'),'fictional-secret');
   assert.equal(init.body.has('scope'),false);const access={token_type:'Bearer',access_token:'fictional-access',expires_in:3600};
   return Response.json(init.body.get('grant_type')==='authorization_code'?{...access,scope,refresh_token:'fictional-refresh'}:access);
  }
  assert.equal(init.method,'GET');assert.equal(init.headers.authorization,'Bearer fictional-access');
  const nb=id=>({name:'notebooks/'+id,displayName:'Fictional Notebook'});
  if(url.endsWith('/notebooks?pageSize=50'))return Response.json({notebooks:[nb(A),nb(B)]});
  if(url.endsWith('/notebooks/'+A+'/sources?pageSize=50'))return Response.json({sources:[{name:'notebooks/'+A+'/sources/'+S,displayName:'Fictional reading',textContent:{content:'never project'}}]});
  assert(url.endsWith('/notebooks/'+A));return Response.json(nb(A));
 };
 return {log,options:{policy,issuer,probe,read,openDatabase:()=>{log.db++;db=dbFn?dbFn():new DatabaseSync(':memory:');return db;},fetcher,clock:()=>now},db:()=>db};
}
function direct(g,path,{action,cookie='fixture=owner-A',bearer,body={},origin=ORIGIN}={}){
 const headers=new Headers({cookie});if(action){headers.set('Content-Type','application/json');headers.set('Origin',origin);headers.set('X-Waypoint-Notebook-Action',action);headers.set('Sec-Fetch-Site','same-origin');}if(bearer)headers.set('Authorization',bearer);
 return g.route(new Request(ORIGIN+path,{method:action?'POST':'GET',headers,...(action?{body:JSON.stringify(body)}:{})}),{rawPath:path.split('?')[0],authorizationValues:bearer?[bearer]:[],cookieValues:[cookie],contentTypes:action?['application/json']:[],originValues:action?[origin]:[],intentValues:action?[action]:[],bodyPresent:!!action});
}
async function connected(g){const r=await direct(g,P+'connect',{action:'connect'});assert.equal(r.status,200);const u=new URL((await r.json()).authorizationUrl);assert.equal(u.origin,'https://accounts.google.com');assert.equal(u.searchParams.get('client_id'),APPROVED);assert.equal(u.searchParams.get('scope'),READ_SCOPE);assert.equal(u.searchParams.get('redirect_uri'),CALLBACK);assert.equal(u.searchParams.get('include_granted_scopes'),'false');assert.equal(u.searchParams.get('code_challenge_method'),'S256');assert(!u.searchParams.has('client_secret'));return u.searchParams.get('state');}
async function complete(g,state,opts={}){return direct(g,P+'oauth/callback?state='+state+'&code=fictional-code',opts);}

test('absent, malformed, false, broad scope or wrong callback policy stays inert',async()=>{
 for(const policy of [undefined,null,{...POLICY,dedicatedClientApproved:false},{...POLICY,scope:READ_SCOPE+' https://www.googleapis.com/auth/drive.file'},{...POLICY,callback:'https://example.invalid/'},{...POLICY,clientId:'arbitrary'},{...POLICY,storagePath:'/tmp/other'},{...POLICY,mode:'enabled'}]){
  const f=fixture();const g=await createActivatedNotebook({...f.options,policy});assert.equal(g.available,false);assert.equal(g.route,undefined);g.close();assert.deepEqual(f.log,{probe:[],read:[],owner:0,db:0,fetch:[]});assert.equal(validateNotebookAccess(policy),null);
 }
 assert.deepEqual(validateNotebookAccess(POLICY),POLICY);
});
test('missing dedicated credential or inactive owner fails before reading credential values or opening DB',async()=>{
 for(const missing of [CLIENT_ID,SECRET,KEY]){const f=fixture({missing});const g=await createActivatedNotebook(f.options);assert(!g.available);assert.deepEqual(f.log.read,[]);assert.equal(f.log.db,0);assert.equal(f.log.owner,0);}
 const f=fixture({ownerActive:false});const g=await createActivatedNotebook(f.options);assert(!g.available);assert.deepEqual(f.log.read,[]);assert.equal(f.log.db,0);
 const bad=fixture({key:'not-a-32-byte-key'});assert(!(await createActivatedNotebook(bad.options)).available);assert.deepEqual(bad.log.read,[KEY]);assert.equal(bad.log.db,0);
});
test('configured exact-client gate reads only storage key at startup; unauthorized or mismatched client never reads secret/provider',async()=>{
 const f=fixture({actualClient:OTHER}),g=await createActivatedNotebook(f.options);assert(g.available);try{
  assert.deepEqual(f.log.read,[KEY]);assert.equal(f.log.db,1);assert.deepEqual(f.log.fetch,[]);
  assert.equal((await direct(g,P+'connect',{action:'connect',bearer:'Bearer fictional-mcp'})).status,403);
  assert.equal((await direct(g,P+'connect',{action:'connect',cookie:'fixture=wrong'})).status,403);assert.deepEqual(f.log.read,[KEY]);
  assert.equal((await direct(g,P+'connect',{action:'connect'})).status,503);assert.deepEqual(f.log.read,[KEY,CLIENT_ID]);assert.deepEqual(f.log.fetch,[]);
 }finally{g.close();g.close();}assert.equal((await direct(g,P+'connect',{action:'connect'})).status,404);
});
test('approved composition gives no grant auto-read until normal consent + explicit selection; selected GET-only metadata and no body',async()=>{
 const f=fixture(),g=await createActivatedNotebook(f.options);assert(g.available);try{
  assert.deepEqual((await(await direct(g,P+'read-selected',{action:'readSelected'})).json()),{schemaVersion:1,status:'disconnected'});assert.deepEqual(f.log.read,[KEY]);assert.deepEqual(f.log.fetch,[]);
  const state=await connected(g);assert.deepEqual(f.log.read,[KEY,CLIENT_ID]);assert.deepEqual(f.log.fetch,[]);
  assert.equal((await complete(g,state,{cookie:'fixture=owner-B'})).status,303);assert.deepEqual(f.log.fetch,[]);
  assert.equal((await complete(g,state)).status,303);assert.deepEqual(f.log.fetch,[['https://oauth2.googleapis.com/token','POST']]);
  const empty=await(await direct(g,P+'read-selected',{action:'readSelected'})).json();assert.deepEqual(empty.notebooks,[]);assert.equal(f.log.fetch.length,1);
  const select=await(await direct(g,P+'select',{action:'select',body:{notebooks:[{id:A}]}})).json();assert.deepEqual(select,{schemaVersion:1,status:'selected',count:1});
  const before=f.log.fetch.length;const value=await(await direct(g,P+'read-selected',{action:'readSelected'})).json();assert.equal(value.status,'ready');assert.equal(value.notebooks.length,1);assert.equal(value.notebooks[0].id,A);assert(!JSON.stringify(value).includes('never project'));
  assert.deepEqual(f.log.fetch.slice(before),[['https://oauth2.googleapis.com/token','POST'],['https://notebook.googleapis.com/v1/notebooks/'+A,'GET'],['https://notebook.googleapis.com/v1/notebooks/'+A+'/sources?pageSize=50','GET']]);
  assert(!f.log.fetch.some(([url])=>url.endsWith('/notebooks?pageSize=50')||url.includes(B)));assert(f.log.read.every(x=>[KEY,CLIENT_ID,SECRET].includes(x)));
  await direct(g,P+'disconnect',{action:'disconnect'});assert.equal((await(await direct(g,P+'read-selected',{action:'readSelected'})).json()).status,'disconnected');
 }finally{g.close();}
});
test('provider expanded Drive scope does not create grant; unrelated DB rejected and closed',async()=>{
 const f=fixture({scope:READ_SCOPE+' https://www.googleapis.com/auth/drive.file'}),g=await createActivatedNotebook(f.options);try{await complete(g,await connected(g));assert.equal((await(await direct(g,P+'read-selected',{action:'readSelected'})).json()).status,'disconnected');}finally{g.close();}
 const wrong=fixture({dbFn:()=>{const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE session(id TEXT)');return db;}});const disabled=await createActivatedNotebook(wrong.options);assert(!disabled.available);assert.throws(()=>wrong.db().prepare('SELECT 1'));assert.deepEqual(wrong.log.fetch,[]);
});
test('client identity binds encrypted grants across process restart; different client cannot use historical grant',async()=>{
 const folder=mkdtempSync(join(realpathSync(tmpdir()),'notebook-activation-fixture-'));chmodSync(folder,0o700);
 const dbFn=()=>openNotebookDatabase(folder);
 try{
  let f=fixture({dbFn}),g=await createActivatedNotebook(f.options);assert(g.available);await complete(g,await connected(g));g.close();
  f=fixture({dbFn});g=await createActivatedNotebook(f.options);assert(g.available);try{assert.equal((await(await direct(g,P+'read-selected',{action:'readSelected'})).json()).status,'ready');assert.deepEqual(f.log.fetch,[]);}finally{g.close();}
  f=fixture({dbFn,policy:{...POLICY,clientId:OTHER},actualClient:OTHER});g=await createActivatedNotebook(f.options);try{const r=await direct(g,P+'read-selected',{action:'readSelected'});assert.equal(r.status,200);assert.equal((await r.json()).status,'disconnected');assert.deepEqual(f.log.fetch,[]);assert.deepEqual(f.log.read,[KEY]);}finally{g.close();}
  f=fixture({dbFn});g=await createActivatedNotebook(f.options);try{assert.equal((await(await direct(g,P+'read-selected',{action:'readSelected'})).json()).status,'ready');assert.deepEqual(f.log.fetch,[]);}finally{g.close();}
 }finally{rmSync(folder,{recursive:true,force:true});}
});
test('dedicated SQLite path rejects unsafe mode, symlink and hardlink; accepts only private regular DB',()=>{
 const base=mkdtempSync(join(realpathSync(tmpdir()),'notebook-activation-path-fixture-'));chmodSync(base,0o700);
 try{
  const valid=join(base,'valid');mkdirSync(valid,{mode:0o700});const db=openNotebookDatabase(valid);db.close();assert.equal(lstatSync(join(valid,'state.sqlite')).mode&0o777,0o600);
  const bad=join(base,'wide');mkdirSync(bad,{mode:0o755});assert.throws(()=>openNotebookDatabase(bad));
  const alias=join(base,'alias');symlinkSync(valid,alias);assert.throws(()=>openNotebookDatabase(alias));
  const soft=join(base,'softfile');mkdirSync(soft,{mode:0o700});symlinkSync(join(valid,'state.sqlite'),join(soft,'state.sqlite'));assert.throws(()=>openNotebookDatabase(soft));
  const hard=join(base,'hardfile');mkdirSync(hard,{mode:0o700});linkSync(join(valid,'state.sqlite'),join(hard,'state.sqlite'));assert.throws(()=>openNotebookDatabase(hard));
  const widefile=join(base,'widefile');mkdirSync(widefile,{mode:0o700});writeFileSync(join(widefile,'state.sqlite'),'fictional',{mode:0o644});assert.throws(()=>openNotebookDatabase(widefile));
 }finally{rmSync(base,{recursive:true,force:true});}
});
async function withHttp(g,fn){
 const server=createHttpAdapter({issuerRequest:async()=>new Response('fixture issuer'),verify:async()=>null,forward:async()=>new Response('never forward'),nativeAppleRequest:async()=>new Response('fixture native'),notebookRequest:g.route});
 server.listen(0,'127.0.0.1');await once(server,'listening');const port=server.address().port;
 const request=(path,{action,cookie=true,extra={}}={})=>new Promise((resolve,reject)=>{const body=action?'{}':null;const r=http.request({host:'127.0.0.1',port,path,method:action?'POST':'GET',headers:{Host:'waypoint.403.wtf',...(cookie?{Cookie:'fixture=owner-A'}:{}),...(action?{'Content-Type':'application/json',Origin:ORIGIN,'X-Waypoint-Notebook-Action':action,'Content-Length':Buffer.byteLength(body)}:{}),...extra}},res=>{const chunks=[];res.on('data',b=>chunks.push(b));res.on('end',()=>resolve({status:res.statusCode,body:Buffer.concat(chunks).toString()}))});r.on('error',reject);r.end(body)});
 try{await fn(request);}finally{await new Promise(resolve=>server.close(resolve));}
}
test('actual HTTP adapter mounts exact browser route only when composition enabled; MCP/native/issuer unaffected',async()=>{
 const off=await createActivatedNotebook();await withHttp(off,async request=>{assert.equal((await request(P+'read-selected',{action:'readSelected'})).status,404);assert.equal((await request('/life-os/mcp')).status,401);assert.equal((await request('/api/native/apple/v2/challenge')).body,'fixture native');});
 const f=fixture(),g=await createActivatedNotebook(f.options);try{await withHttp(g,async request=>{
  assert.equal((await request(P+'read-selected',{action:'readSelected',cookie:false})).status,403);
  assert.equal((await request(P+'unknown',{action:'readSelected'})).status,404);
  assert.equal((await request(P+'read-selected',{action:'readSelected',extra:{Authorization:'Bearer fictional-mcp'}})).status,403);
  assert.deepEqual(JSON.parse((await request(P+'read-selected',{action:'readSelected'})).body),{schemaVersion:1,status:'disconnected'});
  assert.equal((await request('/life-os/mcp')).status,401);assert.equal((await request('/api/native/apple/v2/challenge')).body,'fixture native');assert.deepEqual(f.log.fetch,[]);
 });}finally{g.close();}
});
