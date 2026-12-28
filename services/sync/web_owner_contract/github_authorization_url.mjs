// Parked first-party owner login output boundary. No route, provider request,
// session, cookie, OAuth implementation, environment or logging. Default OFF.
// Use only for the actual reconciled issuer's library-produced response,
// never for a URL or client identity supplied by a browser/request.
const DESTINATION='https://github.com/login/oauth/authorize';
const CALLBACK='https://waypoint.403.wtf/auth/callback';
const PREFIX=DESTINATION+'?';
const MAX_URL=2048;
const CLIENT_ID=/^[A-Za-z0-9_-]{1,128}$/;
const STATE=/^[A-Za-z0-9_-]{32}$/;
// SHA-256 has 32 bytes: unpadded base64url is 43 characters with a
// canonical final symbol. This checks representation only, not cryptography.
const CHALLENGE=/^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$/;
const PARAMS=new Set(['response_type','client_id','state','scope','redirect_uri','code_challenge_method','code_challenge']);
// JavaScript's $ can match before a final line terminator; require the entire
// original value to match, including the absence of decoded control bytes.
const wholeMatch=(pattern,value)=>typeof value==='string'&&pattern.exec(value)?.[0]===value;

// configuredClientId must come from the original trusted existing issuer
// configuration, never request data. Return a Boolean only. The caller must
// preserve the exact library URL and cookies verbatim separately on success.
export function createOwnerGithubAuthorizationURLValidator(enabled=false,configuredClientId=undefined){
 if(enabled!==true||!wholeMatch(CLIENT_ID,configuredClientId))return ()=>false;
 return raw=>{
  if(typeof raw!=='string'||raw.length<=PREFIX.length||raw.length>MAX_URL||
     !raw.startsWith(PREFIX)||/[^\x21-\x7e]/.test(raw))return false;
  try{
   const target=new URL(raw);
   if(target.href!==raw||target.origin!=='https://github.com'||target.pathname!=='/login/oauth/authorize'||
      target.username||target.password||target.port||target.hash)return false;
   const query=target.searchParams;
   // The pinned provider emits URLSearchParams' canonical serialization.
   // Reject malformed/alternate name encoding, empty pairs and aliases;
   // never reconstruct or return a normalized redirect URL.
   if(query.toString()!==raw.slice(PREFIX.length))return false;
   const seen=new Set();
   for(const [name,value] of query){
    if(!PARAMS.has(name)||seen.has(name)||!value)return false;
    seen.add(name);
   }
   if(seen.size!==PARAMS.size)return false;
   return query.get('response_type')==='code'&&query.get('client_id')===configuredClientId&&
     query.get('scope')==='read:user user:email'&&query.get('redirect_uri')===CALLBACK&&
     query.get('code_challenge_method')==='S256'&&wholeMatch(STATE,query.get('state'))&&
     wholeMatch(CHALLENGE,query.get('code_challenge'));
  }catch{return false;}
 };
}
