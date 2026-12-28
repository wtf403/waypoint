// Actual existing Notebook adapter, fictional injected provider transport only.
// No network, real credentials/grants/records or broad list. Output fixture wire.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createNotebookLearningProducer} from './project_selected.mjs';
import {createNotebookAdapter,READ_SCOPE} from '../integration/adapter.mjs';
const A='11111111-1111-4111-8111-111111111111',B='22222222-2222-4222-8222-222222222222',S='33333333-3333-4333-8333-333333333333';
const NOW=1798763400000;
const owner={ownerId:'fictional-owner-from-issuer',sessionId:'fictional-browser-session'},context=Object.freeze({});
const grant={grantId:'fictional-grant-reference',revision:2,scope:READ_SCOPE,refreshToken:'fictional-refresh-not-a-real-token',selected:[{id:A,openUrl:'https://notebook.google.com/notebook/'+A},{id:B,openUrl:null}]};
const calls=[];
const adapter=createNotebookAdapter({enabled:true,clock:()=>NOW,
 authorizeOwner:async(ctx,action)=>{assert.equal(ctx,context);assert.equal(action,'readSelected');return owner;},
 vault:{get:async(id)=>{assert.equal(id,owner.ownerId);return grant;},rotateRefresh:async()=>{throw Error('fixture no rotation');}},
 readProtected:async(name)=>{assert(['WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_ID','WAYPOINT_NOTEBOOK_GOOGLE_CLIENT_SECRET'].includes(name));return 'fictional-value-not-a-real-credential';},
 transport:async(raw,init)=>{
  calls.push([raw,init.method]);
  if(raw==='https://oauth2.googleapis.com/token'){assert.equal(init.method,'POST');assert.equal(init.body.get('grant_type'),'refresh_token');return Response.json({token_type:'Bearer',access_token:'fictional-access-not-a-real-token',expires_in:300,scope:READ_SCOPE});}
  assert.equal(init.method,'GET');
  if(raw==='https://notebook.googleapis.com/v1/notebooks/'+A)return Response.json({name:'notebooks/'+A,displayName:'Fictional Notebook course',createTime:new Date(NOW-100000).toISOString()});
  if(raw==='https://notebook.googleapis.com/v1/notebooks/'+B)return Response.json({name:'notebooks/'+B});
  if(raw==='https://notebook.googleapis.com/v1/notebooks/'+A+'/sources?pageSize=50')return Response.json({sources:[{name:'notebooks/'+A+'/sources/'+S,displayName:'Fictional private source label',mimeType:'text/plain',state:'ACTIVE',originalUrl:'https://example.invalid/private-source-url'}],nextPageToken:'fictional-page-token'});
  if(raw==='https://notebook.googleapis.com/v1/notebooks/'+B+'/sources?pageSize=50')return Response.json({sources:[]});
  throw Error('unreviewed fixture path');
 }});
const snapshot=await adapter.readSelected(context);
assert.equal(snapshot.status,'ready');
assert.deepEqual(calls,[['https://oauth2.googleapis.com/token','POST'],['https://notebook.googleapis.com/v1/notebooks/'+A,'GET'],['https://notebook.googleapis.com/v1/notebooks/'+A+'/sources?pageSize=50','GET'],['https://notebook.googleapis.com/v1/notebooks/'+B,'GET'],['https://notebook.googleapis.com/v1/notebooks/'+B+'/sources?pageSize=50','GET']]);
const ref=name=>createHash('sha256').update('fictional-fixture-'+name).digest('hex');
const current={ownerRef:ref('owner'),clientRef:ref('client'),providerGrantRef:ref('grant'),selectionRevision:2,providerExpiresAtMs:NOW+600000,
 selected:[{notebookId:A,approvedOpenUrl:'https://notebook.google.com/notebook/'+A},{notebookId:B,approvedOpenUrl:null}],shareRef:ref('share'),shareRevision:4,shareExpiresAtMs:NOW+600000,
 shareMode:'owner-selected-learning-read-v1',providerScope:READ_SCOPE,verified:true,approved:true};
const receipt={ownerRef:ref('owner'),browserSessionRef:ref('browser'),current,issuedAtMs:NOW-100,expiresAtMs:NOW+20000,authenticated:true,requestBound:true,
 explicitSelectedRead:true,explicitLearningShare:true,provenance:'owner-browser-selected-read-v1'};
const disabled=createNotebookLearningProducer({authorizePublisher:()=>{throw Error('disabled should never call')},clock:()=>{throw Error('disabled should never call clock')}});
assert.equal(await disabled(context,snapshot),null);
let callsToAuthority=0;const producer=createNotebookLearningProducer({enabled:true,clock:()=>NOW,authorizePublisher:async ctx=>{assert.equal(ctx,context);callsToAuthority++;return receipt;}});
const reduced=await producer(context,snapshot);assert.equal(callsToAuthority,2);assert.ok(reduced);
assert(!JSON.stringify(reduced).includes('Fictional private source label'));assert(!JSON.stringify(reduced).includes(S));assert(!JSON.stringify(reduced).includes('example.invalid'));
assert.equal(reduced.courses.length,2);assert.equal(reduced.courses[0].sourceCount,1);assert.equal(reduced.courses[0].sourceCountTruncated,true);
assert.equal(await createNotebookLearningProducer({enabled:true,clock:()=>NOW,authorizePublisher:async()=>({...receipt,explicitLearningShare:false})})(context,snapshot),null);
let changed=0;assert.equal(await createNotebookLearningProducer({enabled:true,clock:()=>NOW,authorizePublisher:async()=>++changed===1?receipt:{...receipt,current:{...current,shareRevision:5}}})(context,snapshot),null);
assert.equal(await producer(context,{...snapshot,notebooks:[...snapshot.notebooks].reverse()}),null);
console.log(JSON.stringify(process.argv.includes('--materialized')?reduced:snapshot));
