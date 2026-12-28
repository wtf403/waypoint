// Fixed same-origin pages. No data from the request is interpolated into HTML.
const common={'cache-control':'no-store','referrer-policy':'no-referrer',
  'x-content-type-options':'nosniff','x-frame-options':'DENY',
  'content-security-policy':"default-src 'none'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const page=content=>`<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Waypoint</title></head><body><main><h1>Waypoint</h1>${content}<p id="status" role="status"></p></main><script type="module" src="/auth/browser.js"></script></body></html>`;
const signIn=page('<p>Sign in to your private Waypoint account.</p><button id="sign-in">Continue with GitHub</button>');
const enrollment=page('<p>Sign in as the Waypoint owner, then enroll the app clients.</p><button id="enroll-sign-in">Continue with GitHub</button> <button id="enroll">Enroll clients</button>');
const maintenanceProvision=page('<p>Private Waypoint maintenance window. Sign in as the owner and prepare the dedicated read-only canonical verification client. This does not activate the connection. If successful, “Clients enrolled” means the private one-use preparation finished; do not retry after a failure.</p><button id="enroll-sign-in">Continue with GitHub</button> <button id="enroll">Prepare verification client</button>');
const maintenanceProposal=page('<p>Private Waypoint maintenance window. Sign in as the owner and confirm preparation of the reviewed activation proposal. This does not activate the connection. “Clients enrolled” means the private proposal was prepared; do not retry after a failure.</p><button id="enroll-sign-in">Continue with GitHub</button> <button id="enroll">Prepare activation proposal (not active)</button>');
const consent=page('<p>Allow this application to access the requested Waypoint data?</p><button data-consent="allow">Allow</button> <button data-consent="deny">Deny</button>');
const landing=page('<p>Your private Waypoint server is online.</p><p>Add the Waypoint remote connection in ChatGPT to open your dashboard.</p><p><a href="https://chatgpt.com/plugins">Open ChatGPT Plugins</a></p>');
// Better Auth's default callback failure route must terminate in a fixed page, not its auth API.
// Never reflect query fields, replay callback state, or fetch any external resource.
const callbackError='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Waypoint sign-in</title></head><body><main><h1>Could not connect to Waypoint</h1><p>Return to ChatGPT and start the connection again.</p></main></body></html>';
const errorHeaders={...common,'content-type':'text/html; charset=utf-8',
 'content-security-policy':"default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
export function createPageHandler(browserBundle,{enrollmentEnabled=false,canonicalMaintenanceMode}={}) {
 if(canonicalMaintenanceMode!==undefined&&(typeof canonicalMaintenanceMode!=='function'||enrollmentEnabled))throw Error('Conflicting canonical maintenance page');
 if(typeof browserBundle!=='string' || !browserBundle.length || browserBundle.length>524288)throw Error('invalid browser bundle');
 return (request,{rawPath}={})=>{
  if(request.method!=='GET')return new Response(null,{status:405,headers:{...common,allow:'GET'}});
  if(rawPath==='/api/auth/error')return new Response(callbackError,{status:400,headers:errorHeaders});
  if(rawPath==='/')return new Response(landing,{headers:{...common,'content-type':'text/html; charset=utf-8'}});
  if(rawPath==='/auth/enroll' && enrollmentEnabled)return new Response(enrollment,{headers:{...common,'content-type':'text/html; charset=utf-8'}});
  if(rawPath==='/auth/enroll' && canonicalMaintenanceMode&&!new URL(request.url).search){
    const mode=canonicalMaintenanceMode();
    if(mode==='provision'||mode==='proposal')return new Response(mode==='provision'?maintenanceProvision:maintenanceProposal,{headers:{...common,'content-type':'text/html; charset=utf-8'}});
  }
  if(rawPath==='/auth/sign-in')return new Response(signIn,{headers:{...common,'content-type':'text/html; charset=utf-8'}});
  if(rawPath==='/auth/consent')return new Response(consent,{headers:{...common,'content-type':'text/html; charset=utf-8'}});
  if(rawPath==='/auth/browser.js' && !new URL(request.url).search)return new Response(browserBundle,{headers:{...common,'content-type':'text/javascript; charset=utf-8'}});
  return new Response(null,{status:404,headers:common});
 };
}
