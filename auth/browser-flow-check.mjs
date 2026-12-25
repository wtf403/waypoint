// Fictional browser DOM/fetch only: exercise the actual browser entry point.
import assert from 'node:assert/strict';
function button(dataset={}) {
  return {dataset,disabled:false,addEventListener(type,fn){assert.equal(type,'click');this.click=fn;}};
}
const signIn=button(), allow=button({consent:'allow'}), deny=button({consent:'deny'});
const status={textContent:''};
const nodes={'sign-in':signIn,status};
globalThis.document={getElementById:id=>nodes[id]??null,
  querySelectorAll:selector=>selector==='button'?[signIn,allow,deny]:selector==='[data-consent]'?[allow,deny]:[],
  addEventListener(){}, visibilityState:'visible'};
globalThis.window={document,location:{search:'?sig=fictional&ba_param=client_id&client_id=fixture'},
  addEventListener(){},removeEventListener(){}};
let fail=false,requests=[];
globalThis.fetch=async(request,init)=>{
  const url=String(request?.url??request);
  const body=JSON.parse(init.body);
  requests.push({url,body});
  return new Response(JSON.stringify(fail?{message:'private server detail',code:'fixture_error'}:
    {url:'https://github.com/login/oauth/authorize?client_id=fixture',redirect:true}),
    {status:fail?400:200,headers:{'content-type':'application/json'}});
};
await import('./browser.mjs');
assert.equal(typeof signIn.click,'function','sign-in button must have a handler');
await signIn.click({isTrusted:true});
assert.equal(requests.length,1);
assert.ok(requests[0].url.endsWith('/api/auth/sign-in/social'));
assert.equal(requests[0].body.provider,'github');
assert.ok(requests[0].body.oauth_query.includes('sig=fictional'));
assert.ok(window.location.href.startsWith('https://github.com/'));
await allow.click({isTrusted:true});
assert.equal(requests.at(-1).body.accept,true);
assert.ok(requests.at(-1).url.endsWith('/api/auth/oauth2/consent'));
await deny.click({isTrusted:true});
assert.equal(requests.at(-1).body.accept,false);
const count=requests.length;
await signIn.click({isTrusted:false});
assert.equal(requests.length,count);
fail=true;
await signIn.click({isTrusted:true});
assert.ok(status.textContent.startsWith('Could not continue.'));
assert.ok(!status.textContent.includes('private server detail'));
assert.equal(signIn.disabled,false);
console.log('PASS actual browser entry binds sign-in/consent, preserves OAuth context, navigates and shows safe retry errors');

// An actual signed authorization redirect should initiate GitHub on page load,
// without automatically approving a consent or enrollment operation.
fail=false;
const beforeAuto=requests.length;
window.location.pathname='/auth/sign-in';
await import('./browser.mjs?automatic');
await new Promise(resolve=>setTimeout(resolve,0));
assert.equal(requests.length,beforeAuto+1);
assert.ok(requests.at(-1).url.endsWith('/api/auth/sign-in/social'));
assert.equal(requests.at(-1).body.provider,'github');
assert.ok(requests.at(-1).body.oauth_query.includes('sig=fictional'));
window.location.pathname='/auth/enroll';
const beforeEnroll=requests.length;
await import('./browser.mjs?enroll');
await new Promise(resolve=>setTimeout(resolve,0));
assert.equal(requests.length,beforeEnroll);
console.log('PASS automatic signed sign-in continuation; enrollment and consent not automated');
