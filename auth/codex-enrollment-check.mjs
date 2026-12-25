// Fictional local-only enrollment checks; no network, real account or credentials.
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createCodexEnrollment,effectiveCodexEnrollment} from './enrollment.mjs';
import {ORIGIN} from './issuer.mjs';
const dir=mkdtempSync(join(tmpdir(),'waypoint-codex-test-'));
try {
 const stateFile=join(dir,'clients.json');
 const existing={phase:'complete',nativeClientId:'native',mcpClientId:'chatgpt',introspectionClientId:'introspection'};
 writeFileSync(stateFile,JSON.stringify(existing));
 let calls=0, owner=false;
 const auth={api:{getSession:async()=>({user:{id:'fictional'}}),
   adminCreateOAuthClient:async({body})=>{calls++;assert.equal(body.skip_consent,false);assert.equal(body.require_pkce,true);return {client_id:'codex'};}}};
 const enroll=createCodexEnrollment({auth,ownerOnly:async()=>owner,stateFile,redirectURI:'http://127.0.0.1/callback/fictional'});
 const request=(origin=ORIGIN,body='{}')=>new Request(ORIGIN+'/auth/enroll',{method:'POST',headers:{origin,'content-type':'application/json'},body});
 assert.equal((await enroll(request('https://other.invalid'))).status,403);
 assert.equal((await enroll(request())).status,403);assert.equal(calls,0);
 owner=true;assert.equal((await enroll(request(ORIGIN,'{"extra":true}'))).status,400);
 assert.equal((await enroll(request())).status,200);assert.equal(calls,1);
 const current=JSON.parse(readFileSync(stateFile,'utf8'));
 assert.deepEqual(current,{...existing,codexClientId:'codex',codexRedirectURI:'http://127.0.0.1/callback/fictional'});
 assert.equal((await enroll(request())).status,409);assert.equal(calls,1);
 assert.equal(effectiveCodexEnrollment({...current,codexEnrollment:true}).codexEnrollment,false);
 assert.equal(effectiveCodexEnrollment({codexEnrollment:true}).codexEnrollment,true);
 assert.throws(()=>effectiveCodexEnrollment({codexEnrollment:true,codexClientId:'codex'}),/incomplete/);
 assert.throws(()=>effectiveCodexEnrollment({codexEnrollment:true,localEnrollment:true}),/conflicting/);
 console.log('PASS owner-only Codex enrollment preserves existing clients and blocks replay');
} finally {rmSync(dir,{recursive:true,force:true});}
