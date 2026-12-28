// Source-only adapter for the pinned, existing Better Auth issuer instance.
// This adds no server, storage migration, credentials, public management route,
// enrollment, token minting, or synthetic production grant.
const ORIGIN="https://waypoint.403.wtf", ISSUER=ORIGIN+"/api/auth", RESOURCE=ORIGIN+"/mcp";
const SCOPE="waypoint.canonical.read", CLAIM="waypoint_canonical_grant";
const exact=(v,pattern)=>typeof v==="string"&&pattern.test(v);
const singleton=(v,s)=>Array.isArray(v)&&v.length===1&&v[0]===s;
const fail=()=>{throw Error("Canonical issuer authority not configured or unavailable")};
const id=v=>exact(v,/^[!-~]{1,512}$/);
const ref=v=>exact(v,/^[A-Za-z0-9_-]{32,128}$/);
const generation=(g,b,subject)=>g&&g.active===true&&g.githubId===b.ownerGithubId&&g.subject===subject&&
  g.clientId===b.clientId&&g.resource===RESOURCE&&g.scope===SCOPE&&ref(g.reference)&&
  Number.isSafeInteger(g.issuedAfter)&&g.issuedAfter<Math.floor(Date.now()/1000);
const ownerLinked=async(issuer,subject)=>id(subject)&&await issuer.resolveOwnerSubject()===subject&&await issuer.ownerOnly(subject)===true;

export function createCanonicalIssuerBinding({enabled=false,clientId,approvedCallback,ownerGithubId,legacyClientIds,
  readGeneration,issuerInstance}={}){
  if(enabled!==true)fail();
  // readGeneration is the independently maintained, *current* operator-authorized
  // generation registry, scoped to this one client and grant. It MUST rotate or
  // deactivate the old reference before revocation/reapproval. Never derive
  // it from a token, a newly read consent row, session cookie or claims.
  if(!id(clientId)||!exact(ownerGithubId,/^[1-9][0-9]{0,15}$/)||
    !Array.isArray(legacyClientIds)||legacyClientIds.length<3||legacyClientIds.some(x=>!id(x))||
    legacyClientIds.includes(clientId)||typeof readGeneration!=="function"||
    typeof issuerInstance!=="function")fail();
  const u=new URL(approvedCallback);
  if(u.origin!=="https://chatgpt.com"||u.href!==approvedCallback||u.username||u.password||u.search||u.hash||
    u.pathname==="/"||!/^\/[A-Za-z0-9_/-]+$/.test(u.pathname))fail();
  const b=Object.freeze({ownerGithubId,clientId});
  const current=async(subject)=>{
    const issuer=issuerInstance();
    if(!issuer||!await ownerLinked(issuer,subject))return null;
    const g=await readGeneration(subject);
    return generation(g,b,subject)?g:null;
  };
  const exactCanonicalScope=(scopes)=>singleton(scopes,SCOPE);
  const legacy=options=>{
    if(options.postLogin||options.customAccessTokenClaims||options.disableJwtPlugin!==true||
      options.allowDynamicClientRegistration!==false||options.allowUnauthenticatedClientRegistration!==false||
      options.accessTokenExpiresIn!==300||options.enforcePerClientResources!==true||options.storeTokens!=="hashed"||
      options.scopes.includes(SCOPE)||options.resources.some(r=>r.identifier===RESOURCE))fail();
    return options;
  };
  async function redirectToGithub(response,signal){
    if(signal?.aborted||!response.ok)fail();
    const data=await response.json();const target=new URL(data.url);
    if(target.origin!=="https://github.com"||target.pathname!=="/login/oauth/authorize"||
      target.username||target.password||target.hash||!id(target.searchParams.get("state"))||
      !exact(target.searchParams.get("code_challenge"),/^[A-Za-z0-9_-]{43}$/)||
      target.searchParams.get("code_challenge_method")!=="S256"||
      target.searchParams.get("redirect_uri")!==ORIGIN+"/auth/callback")fail();
    const out=new Headers({location:target.href,"cache-control":"no-store","referrer-policy":"no-referrer"});
    for(const cookie of response.headers.getSetCookie())out.append("set-cookie",cookie);
    return new Response(null,{status:303,headers:out});
  }
  const binding=Object.freeze({
    // Apply before constructing the reviewed existing issuer, never to the live
    // initialized instance. The original options/client sets remain unchanged.
    providerOptions(original){
      const opts=legacy(original);
      return {...opts,scopes:[...opts.scopes,SCOPE],
        resources:[...opts.resources,{identifier:RESOURCE,allowedScopes:[SCOPE],accessTokenTtl:300}],
        advertisedMetadata:{...opts.advertisedMetadata,scopes_supported:[...opts.advertisedMetadata.scopes_supported,SCOPE]},
        postLogin:{page:"/auth/consent",shouldRedirect:()=>false,async consentReferenceId({user,scopes}){
          if(!scopes.includes(SCOPE))return undefined; // exact legacy behavior
          const g=exactCanonicalScope(scopes)&&await current(user?.id);
          if(!g)fail();return g.reference;
        }},
        customAccessTokenClaims({referenceId,scopes,resources}){
          // Opaque token's actual persisted provider reference; never substitute
          // the current generation here. Otherwise revoked tokens could revive.
          if(!scopes.includes(SCOPE))return {};
          if(!exactCanonicalScope(scopes)||!singleton(resources,RESOURCE)||!ref(referenceId))return {};
          return {[CLAIM]:referenceId};
        }};
    },
    // Use only on canonical client's authorize/token/revoke requests, in the
    // existing trusted raw ingress boundary after exact parser/body checks.
    authorize(q){
      if(!(q instanceof URLSearchParams))return false;
      const required=["client_id","response_type","redirect_uri","scope","resource","code_challenge_method","code_challenge","state"];
      const extra=["prompt"];
      return [...q.keys()].every(k=>required.includes(k)||extra.includes(k))&&required.every(k=>q.getAll(k).length===1)&&extra.every(k=>q.getAll(k).length<=1)&&
        q.get("client_id")===clientId&&q.get("response_type")==="code"&&q.get("redirect_uri")===approvedCallback&&
        q.get("scope")===SCOPE&&q.get("resource")===RESOURCE&&q.get("code_challenge_method")==="S256"&&
        exact(q.get("code_challenge"),/^[A-Za-z0-9_-]{43}$/)&&exact(q.get("state"),/^[!-~]{1,512}$/)&&
        (!q.has("prompt")||q.get("prompt")==="consent");
    },
    token(q){
      if(!(q instanceof URLSearchParams))return false;
      const required=["grant_type","client_id","redirect_uri","code","code_verifier","resource"];
      return [...q.keys()].every(k=>required.includes(k))&&required.every(k=>q.getAll(k).length===1)&&
        q.get("grant_type")==="authorization_code"&&q.get("client_id")===clientId&&q.get("redirect_uri")===approvedCallback&&
        q.get("resource")===RESOURCE&&id(q.get("code"))&&exact(q.get("code_verifier"),/^[A-Za-z0-9._~-]{43,128}$/);
    },
    revoke(q){
      if(!(q instanceof URLSearchParams))return false;
      const required=["client_id","token"], optional=["token_type_hint"];
      return [...q.keys()].every(k=>required.includes(k)||optional.includes(k))&&required.every(k=>q.getAll(k).length===1)&&
        optional.every(k=>q.getAll(k).length<=1)&&q.get("client_id")===clientId&&
        exact(q.get("token"),/^[A-Za-z0-9_-]{24,2048}$/)&&(!q.has("token_type_hint")||q.get("token_type_hint")==="access_token");
    },
    async dispatchAuthorize(req,{rawTarget,signal}={}){
      try{
        const u=new URL(req.url);
        if(req.method!=="GET"||u.origin!==ORIGIN||u.pathname!=="/api/auth/oauth2/authorize"||
          rawTarget!==u.pathname+u.search||!binding.authorize(u.searchParams)||signal?.aborted)fail();
        const headers=new Headers({accept:"application/json"});
        const cookie=req.headers.get("cookie");if(cookie)headers.set("cookie",cookie);
        const issuer=issuerInstance();
        const response=await issuer.auth.handler(new Request(u,{headers,signal}));
        if(!response.ok||signal?.aborted)return response;
        const target=new URL((await response.clone().json()).url,ORIGIN);
        // Pass the provider's real owner-consent or callback onward unchanged.
        // Only the signed first-party sign-in continuation produced by this
        // invocation may automatically begin GitHub authentication.
        const approved=new URL(approvedCallback);
        const localConsent=target.origin===ORIGIN&&target.pathname==="/auth/consent";
        const clientCallback=target.origin===approved.origin&&target.pathname===approved.pathname&&
          target.searchParams.get("state")===u.searchParams.get("state")&&!target.username&&!target.password&&!target.hash;
        if(clientCallback||localConsent){
          if(localConsent&&(target.searchParams.get("client_id")!==clientId||target.searchParams.get("scope")!==SCOPE||
            target.searchParams.get("resource")!==RESOURCE||!target.searchParams.get("sig")))fail();
          const h=new Headers({location:target.href,"cache-control":"no-store","referrer-policy":"no-referrer"});
          for(const cookie of response.headers.getSetCookie())h.append("set-cookie",cookie);
          return new Response(null,{status:303,headers:h});
        }
        if(target.origin!==ORIGIN||target.pathname!=="/auth/sign-in")fail();
        if(target.searchParams.get("client_id")!==clientId||target.searchParams.get("scope")!==SCOPE||
          target.searchParams.get("resource")!==RESOURCE||target.searchParams.get("redirect_uri")!==approvedCallback||
          !target.searchParams.get("sig")||!target.searchParams.get("exp"))fail();
        const loginHeaders=new Headers({origin:ORIGIN,"content-type":"application/json"});
        if(cookie)loginHeaders.set("cookie",cookie);
        const signIn=await issuer.auth.handler(new Request(ISSUER+"/sign-in/social",{method:"POST",signal,headers:loginHeaders,
          body:JSON.stringify({provider:"github",oauth_query:target.search.slice(1),disableRedirect:true})}));
        return await redirectToGithub(signIn,signal);
      }catch{return new Response(null,{status:503,headers:{"cache-control":"no-store"}});}
    },
    // The approved canonical confidential introspector must be a separate,
    // server-only resource-scoped client. Credential is injected by the
    // existing issuer service operator (never read from env/request here).
    bindAuthorities({introspectionClientId,introspectionClientSecret}={}){
      if(!id(introspectionClientId)||!exact(introspectionClientSecret,/^[!-~]{32,512}$/)||
        [clientId,...legacyClientIds].includes(introspectionClientId))fail();
      return {
        async introspect(token,signal){
          if(signal?.aborted)fail();
          const issuer=issuerInstance();
          const result=await issuer.auth.api.oauth2Introspect({body:{token,token_type_hint:"access_token",
            client_id:introspectionClientId,client_secret:introspectionClientSecret}});
          if(signal?.aborted)fail();
          return result;
        },
        async currentEnrollment(subject,signal){
          if(signal?.aborted)fail();
          const g=await current(subject);if(!g)return null;
          const issuer=issuerInstance();
          // Independent maintained-provider consent row, tied to exact subject,
          // actual provider consent, current enrolled reference and scope.
          const rows=await (await issuer.auth.$context).adapter.findMany({model:"oauthConsent",where:[
            {field:"clientId",value:clientId},{field:"userId",value:subject},{field:"referenceId",value:g.reference}],limit:2});
          if(signal?.aborted)fail();
          const c=rows.length===1&&rows[0];
          if(!c||c.clientId!==clientId||c.userId!==subject||c.referenceId!==g.reference||
            !singleton(c.scopes,SCOPE)||!singleton(c.resources,RESOURCE))return null;
          // Recheck generation after reading provider consent to prevent races.
          const latest=await current(subject);
          if(!latest||latest.reference!==g.reference||latest.issuedAfter!==g.issuedAfter)return null;
          return {active:true,githubId:ownerGithubId,subject,reference:g.reference,clientId,resource:RESOURCE,scope:SCOPE,issuedAfter:g.issuedAfter};
        },
        async browserIdentity(req,signal){
          if(signal?.aborted)fail();
          const issuer=issuerInstance();const headers=new Headers();
          const cookie=req.headers.get("cookie");if(cookie)headers.set("cookie",cookie);
          const s=await issuer.auth.api.getSession({headers,query:{disableCookieCache:true}});
          if(signal?.aborted)fail();
          return s?.session?.userId===s?.user?.id&&await ownerLinked(issuer,s?.user?.id)?{githubId:ownerGithubId}:null;
        },
        async beginBrowserLogin(req,signal){
          // Explicit initial browser navigation only. The maintained Better Auth
          // provider owns state, PKCE, session, account linking and callback.
          if(signal?.aborted||req.method!=="GET"||new URL(req.url).href!==ORIGIN+"/")fail();
          const issuer=issuerInstance();const headers=new Headers({origin:ORIGIN});
          const cookie=req.headers.get("cookie");if(cookie)headers.set("cookie",cookie);
          const response=await issuer.auth.api.signInSocial({headers,
            body:{provider:"github",callbackURL:ORIGIN+"/",disableRedirect:true},asResponse:true});
          return await redirectToGithub(response,signal);
        }
      };
    }
  });
  return binding;
}
