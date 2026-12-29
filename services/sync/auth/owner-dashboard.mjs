import {createHash} from 'node:crypto';
import {constants} from 'node:fs';
import {lstat,open,realpath} from 'node:fs/promises';

const ORIGIN='https://waypoint.403.wtf';
const DIRECTORY='/etc/waypoint-owner-dashboard';
const ARTIFACT=DIRECTORY+'/dashboard.html';
const MAX_BYTES=1048576;
export const OWNER_LOGIN_PATH='/owner/login';
const common={'cache-control':'private, no-store','referrer-policy':'no-referrer',
 'x-content-type-options':'nosniff','x-frame-options':'DENY'};
const empty=status=>new Response(null,{status,headers:common});
const hash=(bytes,format)=>createHash('sha256').update(bytes).digest(format);
const cspHash=content=>"'sha256-"+hash(content,'base64')+"'";
const htmlResponse=(html,script,style)=>new Response(html,{headers:{...common,
 'content-type':'text/html; charset=utf-8',
 'content-security-policy':"default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; connect-src 'self'; script-src "+
   cspHash(script)+(style?'; style-src '+cspHash(style):'')}});

const loginScript=`const status=document.querySelector('[role=status]');
async function signIn(){
 try{
  const response=await fetch('/owner/login',{method:'POST',credentials:'same-origin',mode:'same-origin',redirect:'error',cache:'no-store'});
  if(!response.ok)throw Error();
  const {url}=await response.json();
  const target=new URL(url);
  if(target.origin!=='https://github.com'||target.pathname!=='/login/oauth/authorize')throw Error();
  location.assign(target.href);
 }catch{status.textContent='Could not start Waypoint sign-in.';}
}
void signIn();`;
const loginPage='<!doctype html><html lang="en"><meta charset="utf-8"><title>Waypoint sign-in</title>'+
 '<main><h1>Waypoint</h1><p role="status">Opening GitHub sign-in…</p></main><script>'+loginScript+'</script></html>';

async function dashboard(expectedHash) {
 if(typeof expectedHash!=='string'||! /^[a-f0-9]{64}$/.test(expectedHash))return null;
 if(await realpath(DIRECTORY)!==DIRECTORY)return null;
 const dir=await lstat(DIRECTORY);
 if(!dir.isDirectory()||dir.uid!==0||(dir.mode&0o027)!==0)return null;
 const file=await open(ARTIFACT,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const stat=await file.stat();
  if(!stat.isFile()||stat.uid!==0||stat.nlink!==1||(stat.mode&0o137)!==0||
     stat.size<1||stat.size>MAX_BYTES)return null;
  const bytes=Buffer.alloc(stat.size+1);
  const {bytesRead}=await file.read(bytes,0,bytes.length,0);
  if(bytesRead!==stat.size||hash(bytes.subarray(0,bytesRead),'hex')!==expectedHash)return null;
  const html=new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(0,bytesRead));
  const scripts=[...html.matchAll(/<script type="module">([\s\S]*?)<\/script>/g)];
  const styles=[...html.matchAll(/<style>([\s\S]*?)<\/style>/g)];
  if(scripts.length!==1||styles.length!==1)return null;
  return {html,script:scripts[0][1],style:styles[0][1]};
 }finally{await file.close();}
}

export function createOwnerDashboard({issuer,ownerGithubId,readPolicy,authorize,artifactSha256}) {
 return async(request,{rawTarget,bodyPresent})=>{
  if(!['/',OWNER_LOGIN_PATH].includes(rawTarget)||request.url!==ORIGIN+rawTarget||
     bodyPresent||request.headers.has('authorization'))return empty(404);
  const login=rawTarget===OWNER_LOGIN_PATH;
  if(request.method!==(login?'POST':'GET'))return empty(405);
  if(login&&(request.headers.get('origin')!==ORIGIN||
     request.headers.get('sec-fetch-site')!=='same-origin'))return empty(403);
  try{
   const artifact=await dashboard(artifactSha256);
   const policy=artifact&&await readPolicy(ownerGithubId);
   if(!policy)return empty(503);
   const verified=await issuer.currentOwnerSession(request.headers);
   if(verified){
    if(login)return empty(409);
    const grant=await authorize({ownerId:verified.user.id,sessionId:verified.session.id,
      scope:'waypoint.browser.home.aggregate.read'});
    if(!grant||grant.version!==policy.version)return empty(403);
    return htmlResponse(artifact.html,artifact.script,artifact.style);
   }
   if(!login)return htmlResponse(loginPage,loginScript);
   // This fixed request enters Better Auth's normal provider handler. It
   // retains origin validation, provider state, and the existing callback.
   const headers=new Headers({'origin':ORIGIN,'content-type':'application/json'});
   const cookie=request.headers.get('cookie');
   if(cookie)headers.set('cookie',cookie);
   const response=await issuer.auth.handler(new Request(ORIGIN+'/api/auth/sign-in/social',{
    method:'POST',headers,body:JSON.stringify({provider:'github',callbackURL:ORIGIN+'/',disableRedirect:true}),
   }));
   if(!response.ok)return empty(503);
   const {url}=await response.json();
   const target=new URL(url);
   if(target.origin!=='https://github.com'||target.username||target.password||
      target.pathname!=='/login/oauth/authorize'||target.hash||
      target.searchParams.getAll('redirect_uri').length!==1||
      target.searchParams.get('redirect_uri')!==ORIGIN+'/auth/callback'||
      target.searchParams.getAll('state').length!==1||!target.searchParams.get('state'))return empty(503);
   const latest=await readPolicy(ownerGithubId);
   if(latest?.version!==policy.version)return empty(403);
   const reply=Response.json({url:target.href},{headers:common});
   for(const cookie of response.headers.getSetCookie())reply.headers.append('set-cookie',cookie);
   return reply;
  }catch{return empty(503);}
 };
}
