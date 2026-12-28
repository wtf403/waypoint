import json, os, socket, subprocess, time, tempfile, urllib.request, urllib.error
from html.parser import HTMLParser
from urllib.parse import urlsplit
from pathlib import Path
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}/mcp'
env={'PATH':os.environ['PATH'],'HOME':str(Path.cwd()),'NODE_ENV':'production','MCP_URL':f'http://127.0.0.1:{port}','HOST':'127.0.0.1','PORT':str(port)}
with tempfile.TemporaryFile(mode='w+') as log:
    p=subprocess.Popen(['node_modules/.bin/mcp-use','start','--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        def rpc(method,params=None,id=1):
            msg={'jsonrpc':'2.0','id':id,'method':method,'params':params or {}}
            req=urllib.request.Request(url,json.dumps(msg).encode(),{'Content-Type':'application/json','Accept':'application/json, text/event-stream','MCP-Protocol-Version':'2025-06-18'})
            try:
                resp=urllib.request.urlopen(req,timeout=8)
            except urllib.error.HTTPError as exc: resp=exc
            raw=resp.read().decode(); typ=resp.headers.get('content-type','');
            if typ.startswith('text/event-stream'): raw=next(x[6:] for x in raw.splitlines() if x.startswith('data: '))
            return json.loads(raw)
        for n in range(40):
            try: init=rpc('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'local-synthetic-check','version':'0.1.0'}}); break
            except (OSError,ValueError):
                if p.poll() is not None: raise RuntimeError('server exited');
                time.sleep(.25)
        else: raise RuntimeError('server missing')
        print('initialize',json.dumps(init)[:1000]); assert 'result' in init
        tools=rpc('tools/list'); print('tools/list',json.dumps(tools)[:1800]); t=tools['result']['tools']; assert len(t)==1 and t[0]['name']=='life_os.open'; assert t[0]['_meta']['openai/ui']['entrypoints']==[{'type':'global'}]; assert t[0]['_meta']['ui']['visibility']==['app']; assert t[0]['annotations']['readOnlyHint'] is True; uri=t[0]['_meta']['ui']['resourceUri']
        call=rpc('tools/call',{'name':'life_os.open','arguments':{}}); print('call',json.dumps(call)[:800]); assert call['result']['structuredContent']=={'schemaVersion':1,'mode':'source-preview','status':'disconnected'}
        bad=rpc('tools/call',{'name':'life_os.open','arguments':{'unapproved':'reject'}}); assert 'error' in bad or bad.get('result',{}).get('isError') is True
        r=rpc('resources/read',{'uri':uri}); contents=r['result']['contents'][0]; print('resource',contents['uri'],contents['mimeType'],'bytes',len(contents['text'].encode()),'metadata',json.dumps(contents.get('_meta',{}))[:1500]); assert contents['mimeType']=='text/html;profile=mcp-app'; assert contents['_meta']['openai/ui']['preferredDisplayMode']=='fullscreen'; assert 'fullscreen' in contents['_meta']['openai/ui']['availableDisplayModes']; expected_origin=f'http://127.0.0.1:{port}'
        csp=contents['_meta']['ui']['csp']; assert csp.get('connectDomains')==[expected_origin]; assert csp.get('resourceDomains')==[expected_origin]; assert not csp.get('frameDomains')
        class AssetParser(HTMLParser):
            def __init__(self): super().__init__(); self.urls=[]
            def handle_starttag(self,tag,attrs):
                attrs=dict(attrs)
                if tag=='script' and 'src' in attrs: self.urls.append(attrs['src'])
                if tag=='link' and 'href' in attrs: self.urls.append(attrs['href'])
        parser=AssetParser(); parser.feed(contents['text']); assert len(parser.urls)==2
        for asset in parser.urls:
            parts=urlsplit(asset); assert f'{parts.scheme}://{parts.netloc}'==expected_origin and parts.path.startswith('/mcp/_mcp-use/views/dashboard/assets/') and not parts.query
            with urllib.request.urlopen(asset,timeout=8) as response: assert response.status==200 and len(response.read())>0
        print('verified actual synthetic MCP protocol and same-origin hosted assets; not zero-domain/self-contained')
    finally:
        import signal
        os.killpg(p.pid,signal.SIGTERM); p.wait(timeout=10)
