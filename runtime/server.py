"""Standalone Waypoint internal-only MCP source; no OAuth issuer or external listener."""
import hashlib,json,os,re,secrets,stat
from pathlib import Path
from typing import Literal
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
import uvicorn
from contextvars import ContextVar

if __package__:
    from .widget_stats import get_widget_stats
    from .progress_store import ProgressStore
else:
    from widget_stats import get_widget_stats
    from progress_store import ProgressStore

ROOT=Path(__file__).resolve().parent.parent
MIME='text/html;profile=mcp-app'
TOKEN_FILE=Path('/run/secrets/waypoint-internal-token')
ROUTE='/life-os/mcp'
READ_ONLY=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)
WRITE=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=True,openWorldHint=False)
PROGRESS_WRITE=ContextVar('waypoint_progress_write',default=False)

def unique(items):
    result={}
    for key,value in items:
        if key in result: raise RuntimeError('duplicate descriptor field')
        result[key]=value
    return result

def read_regular(path,limit):
    if path.resolve()!=path: raise RuntimeError('invalid source path')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size<1 or st.st_size>limit:
            raise RuntimeError('invalid source size or type')
        data=os.read(fd,limit+1)
        if len(data)!=st.st_size: raise RuntimeError('source read mismatch')
        return data
    finally: os.close(fd)

def descriptor():
    value=json.loads(read_regular(ROOT/'app.json',4096),object_pairs_hook=unique)
    if set(value)!={'route','server_name','title','tool_name','resource_uri','html_sha256'}:
        raise RuntimeError('invalid descriptor')
    if (value['route'],value['server_name'],value['title'],value['tool_name'])!=('life-os','life-os-preview','Waypoint','life_os.open'):
        raise RuntimeError('incorrect app identity')
    uri=value['resource_uri']
    version=re.fullmatch(r'ui://life-os-preview/today-v((?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5}))',uri)
    data=read_regular(ROOT/'app/index.html',524288)
    if not version or hashlib.sha256(data).hexdigest()!=value['html_sha256']:
        raise RuntimeError('resource mismatch')
    return uri,version[1],data.decode('utf-8')

def read_internal_token():
    # Synthetic-only dedicated secret; no external credential or environment value.
    # Never use the shared owner credential or a provider access token.
    fd=os.open(TOKEN_FILE,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid()
                or st.st_nlink!=1 or stat.S_IMODE(st.st_mode)!=0o400
                or not 43<=st.st_size<=129):
            raise RuntimeError('invalid internal credential file')
        raw=os.read(fd,130)
        if len(raw)!=st.st_size or not re.fullmatch(rb'[A-Za-z0-9_-]{43,128}\n?',raw):
            raise RuntimeError('invalid internal credential')
        return raw.rstrip(b'\n')
    finally: os.close(fd)

class InternalOnly:
    def __init__(self,app,token,stats=None):
        self.app=app
        self.stats=stats
        self.expected=b'Bearer '+token
    async def __call__(self,scope,receive,send):
        if scope['type']=='http':
            headers=[v for k,v in scope.get('headers',[]) if k==b'authorization']
            path=scope.get('path')
            if path not in ('/life-os/mcp','/life-os/widget-stats') or scope.get('raw_path')!=path.encode() or scope.get('query_string',b''):
                status=404
            elif len(headers)!=1 or not secrets.compare_digest(headers[0],self.expected):
                status=401
            else:
                if path=='/life-os/widget-stats':
                    if scope.get('method')!='GET':status=405
                    elif self.stats is None:status=503
                    else:
                        body=json.dumps(self.stats(),separators=(',',':')).encode()
                        await send({'type':'http.response.start','status':200,'headers':[(b'cache-control',b'private, no-store'),(b'content-type',b'application/json')]})
                        await send({'type':'http.response.body','body':body});return
                    await send({'type':'http.response.start','status':status,'headers':[(b'cache-control',b'no-store')]})
                    await send({'type':'http.response.body','body':b''});return
                writes=[v for k,v in scope.get('headers',[]) if k==b'x-waypoint-progress-write']
                context=PROGRESS_WRITE.set(writes==[b'1'])
                try:await self.app(scope,receive,send)
                finally:PROGRESS_WRITE.reset(context)
                return
            await send({'type':'http.response.start','status':status,'headers':[(b'cache-control',b'no-store')]})
            await send({'type':'http.response.body','body':b''});return
        await self.app(scope,receive,send)

def build(token, snapshot_path: str | None = None, progress_path: str | None = None, progress_zone: str = 'UTC'):
    uri,version,html=descriptor()
    server=MCPServer('life-os-preview',version=version,log_level='CRITICAL')
    @server.tool(name='life_os.open',title='Waypoint',description='Open Waypoint read-only dashboard with Memory tab.',annotations=READ_ONLY,meta={'ui':{'resourceUri':uri,'visibility':['app']},'openai/ui':{'entrypoints':[{'type':'global'}]}})
    def open_waypoint()->str:return 'Waypoint read-only dashboard opened.'
    @server.tool(name='life_os.read',title='Read Waypoint',description='Report disconnected view status.',annotations=READ_ONLY,meta={'ui':{'visibility':['app']}})
    def life_read(view:Literal['today','goals','tasks','calendar'])->dict:return {'status':'disconnected','view':view}
    @server.tool(name='memory.metadata_list',title='Read Memory metadata',description='Report disconnected Memory observer.',annotations=READ_ONLY,meta={'ui':{'visibility':['app']}})
    def memory_metadata()->dict:return {'state':'disconnected'}
    def stored_progress():
        if not progress_path:return None
        store=ProgressStore(progress_path)
        try:
            stats=store.stats(progress_zone)
            return {'stats':stats,'habits':store.day(stats['date'])}
        finally:store.close()
    @server.tool(name='waypoint.progress',title='Read Waypoint progress',description='Read stored daily habits and their confirmed completion state.',annotations=READ_ONLY,meta={'ui':{'visibility':['app']}},structured_output=True)
    def progress()->dict:
        value=stored_progress()
        return {'status':'ready',**value} if value is not None else {'status':'disconnected'}
    def write_store():
        if not PROGRESS_WRITE.get():raise PermissionError('Waypoint progress write authorization required')
        if not progress_path:raise RuntimeError('Waypoint progress store is not configured')
        return ProgressStore(progress_path)
    @server.tool(name='waypoint.habit_schedule',title='Schedule a Waypoint habit',description='Create or update a habit and schedule one daily occurrence. Requires explicit progress write authorization.',annotations=WRITE,meta={'ui':{'visibility':['app']}},structured_output=True)
    def habit_schedule(habit_id:str,title:str,day:str)->dict:
        store=write_store()
        try:store.schedule(habit_id,title,day);return {'status':'saved','day':day}
        finally:store.close()
    @server.tool(name='waypoint.habit_complete',title='Update habit completion',description='Set completion for a scheduled daily habit using its current version. Rejects conflicting edits.',annotations=WRITE,meta={'ui':{'visibility':['app']}},structured_output=True)
    def habit_complete(habit_id:str,day:str,done:bool,expected_version:int)->dict:
        store=write_store()
        try:return {'version':store.complete(habit_id,day,done,expected_version)}
        finally:store.close()
    @server.tool(name='waypoint.widget_stats',title='Read Waypoint widget stats',description='Read bounded owner-scoped widget totals from configured local snapshot, or explicit unavailable/stale status.',annotations=READ_ONLY,meta={'ui':{'visibility':['app']}},structured_output=True)
    def widget_stats()->dict:
        value=stored_progress()
        return value['stats'] if value is not None else get_widget_stats(snapshot_path)
    @server.resource(uri,name='Waypoint',title='Waypoint',description='Read-only dashboard; no owner store connected',mime_type=MIME,meta={'ui':{'csp':{'connectDomains':[],'resourceDomains':[],'frameDomains':[]}},'openai/ui':{'availableDisplayModes':['fullscreen'],'preferredDisplayMode':'fullscreen'}})
    def resource()->str:return html
    return InternalOnly(server.streamable_http_app(streamable_http_path=ROUTE,json_response=True,stateless_http=True,max_request_body_size=16384),token,widget_stats)

if __name__=='__main__':
    # Loopback-only: never accept arbitrary listener config or run behind an
    # unreviewed proxy. Production owner OAuth integration is a separate gate.
    uvicorn.run(build(read_internal_token(),os.environ.get('WAYPOINT_WIDGET_STATS_FILE'),os.environ.get('WAYPOINT_PROGRESS_FILE'),os.environ.get('WAYPOINT_TIMEZONE','UTC')),host='127.0.0.1',port=31121,proxy_headers=False,access_log=False,log_level='critical')
