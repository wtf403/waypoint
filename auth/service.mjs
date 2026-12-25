// Private systemd service entrypoint. Never accepts runtime credentials over HTTP.
import {readFileSync,openSync,closeSync,fstatSync,constants} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {getMigrations} from 'better-auth/db/migration';
import {createWaypointIssuer,verifyMcpGrant,verifyWidgetGrant} from './issuer.mjs';
import {createHttpAdapter,createPrivateForwarder} from './http-adapter.mjs';
import {createPageHandler} from './pages.mjs';
import {createEnrollment,createCodexEnrollment,effectiveCodexEnrollment} from './enrollment.mjs';
import {createWidgetReader} from './widget-reader.mjs';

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
 config={...baseConfig,...clientConfig};
}
config=effectiveCodexEnrollment(config);
const privateToken=credential('app-token',129).trimEnd();
const database=new DatabaseSync('/var/lib/waypoint-auth/waypoint.sqlite');
database.exec('PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON;');
const issuer=createWaypointIssuer(database,config);
if(process.argv.length!==3 || !['--migrate','--serve'].includes(process.argv[2]))throw Error('invalid service mode');
if(process.argv[2]==='--migrate') {
 await (await getMigrations(issuer.auth.options)).runMigrations();
 database.close();
} else {
 const enrollmentEnabled=config.localEnrollment===true || config.codexEnrollment===true;
 if(config.localEnrollment && config.codexEnrollment)throw Error('conflicting enrollment modes');
 const enrollmentRequest=config.localEnrollment?createEnrollment({auth:issuer.auth,ownerOnly:issuer.ownerOnly,
  database,stateFile,mcpRedirectURI:baseConfig.enrollmentRedirect}):config.codexEnrollment?
  createCodexEnrollment({auth:issuer.auth,ownerOnly:issuer.ownerOnly,stateFile,redirectURI:baseConfig.enrollmentCodexRedirect}):undefined;
 const bundle=readFileSync(new URL('./browser.bundle.js',import.meta.url),'utf8');
 const server=createHttpAdapter({issuerRequest:issuer.issuerRequest,
  verify:authorizationValues=>verifyMcpGrant({auth:issuer.auth,authorizationValues,config}),
  verifyWidget:authorizationValues=>verifyWidgetGrant({auth:issuer.auth,authorizationValues,config}),
  readWidgetStats:createWidgetReader(privateToken),
  forward:createPrivateForwarder(privateToken),pageRequest:createPageHandler(bundle,{enrollmentEnabled}),enrollmentRequest});
 server.requestTimeout=15000;server.headersTimeout=10000;server.keepAliveTimeout=2000;
 server.listen(31124,'127.0.0.1');
 const shutdown=()=>server.close(()=>{database.close();process.exit(0);});
 process.once('SIGTERM',shutdown);process.once('SIGINT',shutdown);
}
