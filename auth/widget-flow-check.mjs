// Fictional aggregate only. Uses a temporary loopback listener; never live credentials.
import assert from 'node:assert/strict';
import http from 'node:http';
import {once} from 'node:events';
import {createWidgetReader} from './widget-reader.mjs';
import {createWidgetGateway} from './widget-gateway.mjs';

const token='fixture_only_'.padEnd(43,'x');
const data={schemaVersion:1,kind:'waypoint.widget-stats',availability:'ready',
 observed_at:new Date().toISOString(),date:'2026-12-25',timezone:'UTC',
 scheduled_total:2,done:1,streak_days:0,state:'in_progress',synthetic:false};
let reads=0;
const server=http.createServer((req,res)=>{
 assert.equal(req.url,'/life-os/widget-stats');
 assert.equal(req.headers.authorization,'Bearer '+token);
 reads++;res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify(data));
});
server.listen(31121,'127.0.0.1');
await once(server,'listening');
try {
 const gateway=createWidgetGateway({readStats:createWidgetReader(token),verify:async values=>
  values[0]==='Bearer fictional-native'?{audience:'https://waypoint.403.wtf',scopes:['widget.stats.read'],
   expires_at:new Date(Date.now()+60000).toISOString()}:null});
 const path='/life-os/widget-stats';
 const request=()=>new Request('https://waypoint.403.wtf'+path);
 assert.equal((await gateway(request(),{rawPath:path,authorizationValues:[]})).status,401);
 assert.equal(reads,0);
 const result=await gateway(request(),{rawPath:path,authorizationValues:['Bearer fictional-native']});
 assert.equal(result.status,200);
 assert.equal((await result.json()).done,1);
 assert.equal(reads,1);
 data.extra='must be rejected';
 assert.equal((await gateway(request(),{rawPath:path,authorizationValues:['Bearer fictional-native']})).status,503);
 console.log('PASS isolated native grant → private HTTP aggregate → projected response; anonymous and extra-field denial');
} finally {
 server.closeAllConnections();
 await new Promise(resolve=>server.close(resolve));
}
