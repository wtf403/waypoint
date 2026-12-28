import assert from 'node:assert/strict';
import {verifiedContext,ownerRef,clientRef,envelope,permittedMessage,READ,BASE,AUDIENCE,CATALOG,CURRENT} from './gateway_guard.mjs';
const owner='fictional-owner',client='fictional-app',now=1798290000000,provider='a'.repeat(32),revision='r'.repeat(32),key=Buffer.alloc(32,7);
const policy={mode:'owner-private-read-v3',clientId:client,ownerRef:ownerRef(owner),providerAccountRef:provider,revision};const active={active:true,sub:owner,client_id:client,azp:client,sid:'fictional-sid',aud:AUDIENCE,scope:BASE+' '+READ,exp:now/1000+90};
let c=verifiedContext(active,owner,policy,now);assert.ok(c);for(const other of [{scope:BASE},{scope:BASE+' '+READ+' waypoint.progress.write'},{client_id:'fixture-codex'},{sub:'wrong-owner'},{azp:'other'},{exp:now/1000-1}])assert.equal(verifiedContext({...active,...other},owner,policy,now),null);
assert.equal(verifiedContext(active,owner,null,now),null);assert.equal(permittedMessage({method:'tools/call',params:{name:CURRENT,arguments:{list_alias:'*'}}}),false);
assert.equal(permittedMessage({method:'tools/call',params:{name:CATALOG,arguments:{account:'anything'}}}),false);
assert.equal(permittedMessage({method:'tools/call',params:{name:'reminders.write',arguments:{}}}),false);
let body=Buffer.from(JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name:CURRENT,arguments:{list_alias:'list-'+'a'.repeat(64)}}}));let proof=envelope(key,c,body,now);process.stdout.write(JSON.stringify({body:body.toString('utf8'),proof,now,ownerRef:policy.ownerRef,providerAccountRef:provider,revision,sessionRef:c.sessionRef,clientRef:clientRef(client)}));
