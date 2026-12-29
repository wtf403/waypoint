// Private systemd service entrypoint. Never accepts runtime credentials over HTTP.
import {readFileSync,openSync,closeSync,fstatSync,constants} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {getMigrations} from 'better-auth/db/migration';
import {createWaypointIssuer,verifyMcpGrant,verifyWidgetGrant} from './issuer.mjs';
import {createHttpAdapter,createPrivateForwarder} from './http-adapter.mjs';
import {createPageHandler} from './pages.mjs';
import {createEnrollment,createCodexEnrollment,effectiveCodexEnrollment} from './enrollment.mjs';
import {createOwnerAggregateAuthority,createOwnerAggregateHandler,readOwnerAggregatePolicy} from './owner-aggregate.mjs';
import {createOwnerAggregateReader} from './owner-aggregate-provider.mjs';
import {createOwnerDashboard} from './owner-dashboard.mjs';
import {createWidgetReader} from './widget-reader.mjs';
import {createActivatedNativeApple} from './native-apple-activation.mjs';
import {createWidgetVerifier} from './native-widget-verifier.mjs';
import {openCanonicalMaintenanceWindow} from './canonical-maintenance-window.mjs';
import {createCanonicalMaintenanceOwnerAction} from './canonical-maintenance-owner-action.mjs';
import {configuredLearning} from './learning-access.mjs';
import {createActivatedNotebook} from './notebook-activation.mjs';

function credential(name,limit) {
 const dir=process.env.CREDENTIALS_DIRECTORY;
 if(dir!=='/run/credentials/waypoint-auth.service')throw Error('credential directory unavailable');
 const fd=openSync(dir+'/'+name,constants.O_RDONLY|constants.O_NOFOLLOW);
 try {
  const st=fstatSync(fd);
  if(!st.isFile() || st.size<1 || st.size>limit)throw Error('invalid credential');
  return readFileSync(fd,'utf8');
 } finally {closeSync(fd);}
}
const settings=JSON.parse(credential('config.json',8192));
const github=JSON.parse(credential('github-oauth.json',4096));
if(Object.keys(github).sort().join(',')!=='client_id,client_secret')throw Error('invalid GitHub credential');
const baseConfig={...settings,githubClientId:github.client_id,githubClientSecret:github.client_secret};
const stateFile='/var/lib/waypoint-auth/clients.json';
let config=baseConfig;
if(!baseConfig.localEnrollment) {
 const clients=JSON.parse(readFileSync(stateFile,'utf8'));
 if(clients.phase!=='complete')throw Error('client enrollment incomplete');
 const {phase,...clientConfig}=clients;
 // Legacy enrollment state may supply the enrolled native/MCP/Codex and
 // legacy introspection clients, never canonical mode or identity authority.
 // Reject even false/undefined-like persisted canonical keys; the protected
 // original setting is the sole source and absent identity keys stay absent.
 if(['canonicalMcpEnabled','canonicalChatgptCimdEnabled','canonicalMcpClientId',
     'canonicalMcpRedirectURI','canonicalCimdIntrospectionClientId','canonicalCimdIntrospectionClientSecret']
   .some(name=>Object.hasOwn(clientConfig,name)))throw Error('Persisted enrollment cannot supply canonical policy');
 config={...baseConfig,...clientConfig,canonicalMcpEnabled:baseConfig.canonicalMcpEnabled===true,
  // A persisted client enrollment cannot turn on a new OAuth mode.
  canonicalChatgptCimdEnabled:baseConfig.canonicalChatgptCimdEnabled===true,
  // Optional Learning is gated by original protected startup config only,
  // not a persisted client record or any canonical resource parameter.
  learningAccess:baseConfig.learningAccess};
}
config=effectiveCodexEnrollment(config);
const privateToken=credential('app-token',129).trimEnd();
const database=new DatabaseSync('/var/lib/waypoint-auth/waypoint.sqlite');
database.exec('PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON;');
if(process.argv.length!==3 || !['--migrate','--serve'].includes(process.argv[2]))throw Error('invalid service mode');
const enrollmentEnabled=config.localEnrollment===true || config.codexEnrollment===true;
if(config.localEnrollment && config.codexEnrollment)throw Error('conflicting enrollment modes');
let maintenance;
if(process.argv[2]==='--serve' && !config.localEnrollment && !config.codexEnrollment &&
   config.canonicalMcpEnabled!==true && config.canonicalChatgptCimdEnabled!==true) {
 try{maintenance=openCanonicalMaintenanceWindow(config);}catch{} // ordinary OFF/closed
}
// A separately authorized provider never starts inside a legacy enrollment
// or a canonical maintenance window. The unchanged historical exact-source
// window remains closed for any source/receipt mismatch; no old pin is reset.
const optionalProviderOff=enrollmentEnabled||maintenance!==undefined;
if(optionalProviderOff)config={...config,learningAccess:undefined};
const issuer=createWaypointIssuer(database,config,{canonicalMaintenanceLogin:maintenance?()=>maintenance.isOpen():undefined});
if(process.argv[2]==='--migrate') {
 await (await getMigrations(issuer.auth.options)).runMigrations();
 database.close();
} else {
 const enrollmentRequest=config.localEnrollment?createEnrollment({auth:issuer.auth,ownerOnly:issuer.ownerOnly,
  database,stateFile,mcpRedirectURI:baseConfig.enrollmentRedirect}):config.codexEnrollment?
  createCodexEnrollment({auth:issuer.auth,ownerOnly:issuer.ownerOnly,stateFile,redirectURI:baseConfig.enrollmentCodexRedirect}):undefined;
 const bundle=readFileSync(new URL('./browser.bundle.js',import.meta.url),'utf8');
 // Scoped native-only activation; failure leaves existing OAuth/MCP online.
 const nativeApple=await createActivatedNativeApple({issuer,readCredential:credential});
 if(!nativeApple.available)console.error('Waypoint native Apple auth unavailable');
 // Separate owner browser-only provider. The original service-manager
 // protected setting, not merged enrollment state, is its only policy.
 const notebook=await createActivatedNotebook({issuer,policy:optionalProviderOff?undefined:settings.notebookAccess});
 if(!optionalProviderOff&&settings.notebookAccess!==undefined&&!notebook.available)console.error('Waypoint Notebook integration unavailable');
 const learning=optionalProviderOff?null:configuredLearning(config);
 const readWidgetStats=createWidgetReader(privateToken);
 // Only the original service-manager settings may enable the route. The
 // separate, current operator approval is still required for every read.
 const authorizeOwnerAggregate=!optionalProviderOff&&settings.ownerAggregateEnabled===true&&
  settings.ownerGithubId===config.ownerGithubId
  ?createOwnerAggregateAuthority({issuer,ownerGithubId:settings.ownerGithubId})
  :undefined;
 const ownerAggregateRequest=authorizeOwnerAggregate
  ?createOwnerAggregateHandler({issuer,authorize:authorizeOwnerAggregate,readAggregate:createOwnerAggregateReader({
    ownerGithubId:settings.ownerGithubId,providerGid:settings.ownerAggregateProviderGid})})
  :undefined;
 const ownerDashboardRequest=authorizeOwnerAggregate
  ?createOwnerDashboard({issuer,ownerGithubId:settings.ownerGithubId,readPolicy:readOwnerAggregatePolicy,
    authorize:authorizeOwnerAggregate,artifactSha256:settings.ownerDashboardSha256})
  :undefined;
 const server=createHttpAdapter({issuerRequest:issuer.issuerRequest,learning,ownerAggregateRequest,ownerDashboardRequest,
  canonicalMcpEnabled:config.canonicalMcpEnabled===true,
  canonicalChatgptCimdEnabled:config.canonicalChatgptCimdEnabled===true,
  verify:(authorizationValues,resource)=>verifyMcpGrant({auth:issuer.auth,authorizationValues,config,resource,canonicalConsentAuthority:issuer.canonicalConsentAuthority}),
  verifyWidget:createWidgetVerifier({
    verifyOAuth:authorizationValues=>verifyWidgetGrant({auth:issuer.auth,authorizationValues,config}),
    verifyNative:nativeApple.verifyNativeSession,nativeEnabled:nativeApple.available}),
  readWidgetStats,
  forward:createPrivateForwarder(privateToken,'http://127.0.0.1:31121/life-os/mcp',learning),pageRequest:createPageHandler(bundle,{enrollmentEnabled,
    canonicalMaintenanceMode:maintenance?()=>maintenance.isOpen()?maintenance.operation:null:undefined}),enrollmentRequest,
  canonicalMaintenanceRequest:maintenance?createCanonicalMaintenanceOwnerAction({window:maintenance,database,config,issuer}):undefined,
  // Only native V2 and the exact native credential class are activated.
  nativeAppleRequest:nativeApple.route,notebookRequest:notebook.route});
 server.requestTimeout=15000;server.headersTimeout=10000;server.keepAliveTimeout=2000;
 server.listen(31124,'127.0.0.1');
 const shutdown=()=>server.close(()=>{try{notebook.close();}finally{nativeApple.close();database.close();process.exit(0);}});
 process.once('SIGTERM',shutdown);process.once('SIGINT',shutdown);
}
