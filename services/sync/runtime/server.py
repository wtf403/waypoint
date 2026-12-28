"""Standalone Waypoint internal-only MCP source; no OAuth issuer or external listener."""
import asyncio,hashlib,json,os,re,secrets,stat,sys
from pathlib import Path
from typing import Literal
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations, CallToolResult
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
LEARNING_REQUEST=ContextVar('waypoint_learning_request',default=None)
MEMORY_REQUEST=ContextVar('waypoint_memory_selected_request',default=None)
# OAuth metadata describes the actual authorization required by each tool.
READ_SCHEME=[{'type':'oauth2','scopes':['waypoint.mcp.read']}]
WRITE_SCHEME=[{'type':'oauth2','scopes':['waypoint.mcp.read','waypoint.progress.write']}]
LEARNING_SCHEME=[{'type':'oauth2','scopes':['waypoint.mcp.read','learning.read']}]
PROGRESS_WRITE_TOOLS=frozenset(('waypoint.habit_schedule','waypoint.habit_complete'))

class ScopedMCPServer(MCPServer):
    async def list_tools(self):
        # InternalOnly derives context only from the authenticated gateway.
        # Even when the optional Learning store is enabled, it remains absent
        # from the catalog without the separately consented signed read context.
        tools=await super().list_tools()
        return [tool for tool in tools
                if (tool.name not in PROGRESS_WRITE_TOOLS or PROGRESS_WRITE.get())
                and (tool.name!='learning.list' or LEARNING_REQUEST.get() is not None)
                and (tool.name!='memory.preview_selected' or
                     (getattr(self,'memory_binding',None) is not None and self.memory_binding.can_preview()))]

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
    def __init__(self,app,token,stats=None,*,learning_enabled=False,memory_context_key=None):
        self.app=app
        self.stats=stats
        self.learning_enabled=learning_enabled
        self.memory_context_key=memory_context_key
        self.private_token=token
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
                learning_headers=[v for k,v in scope.get('headers',[]) if k.lower()==b'x-waypoint-learning-context']
                grant=None
                memory_proof=None
                memory_headers=[v for k,v in scope.get('headers',[]) if k.lower()==b'x-waypoint-memory-context']
                if memory_headers:
                    # Optional separately scoped read route, no caller-supplied
                    # owner/consent and no reuse of the ordinary internal bearer.
                    if (self.memory_context_key is None or len(memory_headers)!=1
                            or scope.get('method')!='POST' or learning_headers or writes):
                        await send({'type':'http.response.start','status':403,'headers':[(b'cache-control',b'no-store')]})
                        await send({'type':'http.response.body','body':b''});return
                    if __package__:
                        from .memory_context import buffered_body,replay_body,verify_memory_context
                    else:
                        from memory_context import buffered_body,replay_body,verify_memory_context
                    try:
                        body=await buffered_body(receive)
                        memory_proof=verify_memory_context(memory_headers[0],self.memory_context_key,body)
                        receive=replay_body(receive,body)
                    except Exception:
                        await send({'type':'http.response.start','status':401,'headers':[(b'cache-control',b'no-store')]})
                        await send({'type':'http.response.body','body':b''});return
                if learning_headers:
                    # Only the authenticated internal gateway may supply this
                    # signed exact-body read context. Default-off or malformed
                    # context is denied, never treated as owner proof.
                    if not self.learning_enabled or len(learning_headers)!=1 or scope.get('method')!='POST':
                        await send({'type':'http.response.start','status':403,'headers':[(b'cache-control',b'no-store')]})
                        await send({'type':'http.response.body','body':b''});return
                    if __package__:
                        from .learning_context import buffered_body,replay_body,verify_learning_context
                    else:
                        from learning_context import buffered_body,replay_body,verify_learning_context
                    try:
                        body=await buffered_body(receive)
                        grant=verify_learning_context(learning_headers[0],self.private_token,body)
                        receive=replay_body(receive,body)
                    except Exception:
                        await send({'type':'http.response.start','status':401,'headers':[(b'cache-control',b'no-store')]})
                        await send({'type':'http.response.body','body':b''});return
                context=PROGRESS_WRITE.set(writes==[b'1'])
                learning_context=LEARNING_REQUEST.set(grant)
                memory_context=MEMORY_REQUEST.set(memory_proof)
                try:await self.app(scope,receive,send)
                finally:
                    MEMORY_REQUEST.reset(memory_context)
                    LEARNING_REQUEST.reset(learning_context)
                    PROGRESS_WRITE.reset(context)
                return
            await send({'type':'http.response.start','status':status,'headers':[(b'cache-control',b'no-store')]})
            await send({'type':'http.response.body','body':b''});return
        await self.app(scope,receive,send)

def build(token, snapshot_path: str | None = None, progress_path: str | None = None, progress_zone: str = 'UTC', *,
          learning_path=None, authorized_reminders_session=None, authorized_reminders_socket=False, selected_reminders_scope=None, trusted_coverage_read=None,
          authorized_calendar_search=None, selected_calendar_grant=None,
          memory_routes=None, memory_context_key=None):
    # Trusted server-only inputs, all disabled by the current startup path.
    # Neither MCP arguments nor an account's Waypoint login establish a provider grant.
    # The distinct v2 current-record reader stays unregistered pending its separate
    # verified owner receipt and UI contract; never substitute current rows for v1 coverage.
    reminders_reader=None
    if authorized_reminders_session is not None or authorized_reminders_socket is True or trusted_coverage_read is not None:
        if __package__:
            from .reminders_binding import SelectedListMcpReader, project_tasks, project_progress, scope_valid
        else:
            from reminders_binding import SelectedListMcpReader, project_tasks, project_progress, scope_valid
        if not scope_valid(selected_reminders_scope):
            raise ValueError('explicit owner-selected Reminders scope required')
        if authorized_reminders_session is not None and authorized_reminders_socket:
            raise ValueError("one selected Reminders transport required")
        if authorized_reminders_session is not None:
            reminders_reader=SelectedListMcpReader(authorized_reminders_session, selected_reminders_scope, progress_zone)
        elif authorized_reminders_socket is True:
            if __package__:
                from .reminders_socket import SelectedSocketReader
            else:
                from reminders_socket import SelectedSocketReader
            reminders_reader=SelectedSocketReader(selected_reminders_scope, progress_zone)
    async def read_coverage():
        if trusted_coverage_read is None:return None
        try:return await asyncio.wait_for(trusted_coverage_read(),timeout=2)
        except Exception:return None
    calendar_reader=None
    if authorized_calendar_search is not None or selected_calendar_grant is not None:
        if __package__:
            from .calendar_binding import SelectedCalendarReader
        else:
            from calendar_binding import SelectedCalendarReader
        calendar_reader=SelectedCalendarReader(authorized_calendar_search,selected_calendar_grant)
    uri,version,html=descriptor()
    server=ScopedMCPServer('life-os-preview',version=version,log_level='CRITICAL')
    memory=None
    if memory_routes is not None or memory_context_key is not None:
        # Source-only optional composition. The existing startup and OAuth
        # gateway never supply this independently scoped transport or key.
        # Never pass a general provider credential, storage client, or owner.
        if __package__:
            from .memory_selection import WaypointMemoryBinding
        else:
            from memory_selection import WaypointMemoryBinding
        if (type(memory_context_key) is not bytes or len(memory_context_key)<32
                or secrets.compare_digest(memory_context_key,token)):
            raise ValueError('dedicated selected Memory context key required')
        memory=WaypointMemoryBinding(memory_routes,MEMORY_REQUEST.get)
        server.memory_binding=memory
    learning=None
    if learning_path is not None:
        # Trusted startup-only path. The systemd entrypoint requires a reviewed
        # root-managed policy and dedicated existing private state.
        try:
            if __package__:
                from .learning_readonly import optional_learning_readonly
            else:
                from learning_readonly import optional_learning_readonly
        except ImportError:
            print('Waypoint Learning read-only mount unavailable; disabled.',file=sys.stderr)
        else:
            learning=optional_learning_readonly(learning_path,verified_context_supplier=LEARNING_REQUEST.get)
            if learning is None:
                # Optional existing-only database/schema failure must not stop
                # unrelated core views. No write-store fallback or path logging.
                print('Waypoint Learning read-only mount unavailable; disabled.',file=sys.stderr)
        if learning is not None:
            @server.tool(name='learning.list',title='Read Learning library',description='Read explicitly owner-authorized private folder and link metadata.',annotations=READ_ONLY,meta={'securitySchemes':LEARNING_SCHEME,'ui':{'visibility':['app']}},structured_output=True)
            def learning_list()->dict:
                return learning.list()
        # Deliberately no prepare/commit or other write tool registration.
        # Existing host cannot attest a human form submit to the server.
    @server.tool(name='life_os.open',title='Waypoint',description='Open Waypoint read-only dashboard with Memory tab.',annotations=READ_ONLY,meta={'securitySchemes':READ_SCHEME,'ui':{'resourceUri':uri,'visibility':['app']},'openai/ui':{'entrypoints':[{'type':'global'}]}})
    def open_waypoint()->str:return 'Waypoint read-only dashboard opened.'
    # The incumbent disconnected tool has no structured result schema. The
    # actual SDK emits its dict only as text content by default, while the UI
    # consumes structuredContent. Preserve the exact default catalog; emit
    # structured output only for a separately configured provider composition.
    selected_views=reminders_reader is not None or trusted_coverage_read is not None or calendar_reader is not None
    @server.tool(name='life_os.read',title='Read Waypoint',description='Report disconnected view status.',annotations=READ_ONLY,meta={'securitySchemes':READ_SCHEME,'ui':{'visibility':['app']}},structured_output=True if selected_views else None)
    async def life_read(view:Literal['today','goals','tasks','calendar'])->dict:
        if view=='calendar' and calendar_reader is not None:
            return await calendar_reader.read()
        if view=='tasks' and (reminders_reader is not None or trusted_coverage_read is not None):
            items=await reminders_reader.read() if reminders_reader is not None else None
            proof=await read_coverage()
            return project_tasks(items,proof,selected_reminders_scope,progress_zone)
        return {'status':'disconnected','view':view}
    if memory is None:
        @server.tool(name='memory.metadata_list',title='Read Memory metadata',description='Report disconnected Memory observer.',annotations=READ_ONLY,meta={'securitySchemes':READ_SCHEME,'ui':{'visibility':['app']}})
        def memory_metadata()->dict:return {'state':'disconnected'}
    else:
        if __package__:
            from .memory_selection import METADATA, PREVIEW
            from .memory_preview import register_selected_preview
        else:
            from memory_selection import METADATA, PREVIEW
            from memory_preview import register_selected_preview
        metadata_scheme=[{'type':'oauth2','scopes':['waypoint.mcp.read',METADATA]}]
        @server.tool(name='memory.metadata_list',title='Read selected Memory metadata',description='Report explicitly owner-selected memory IDs only, without reading memories.',annotations=READ_ONLY,meta={'securitySchemes':metadata_scheme,'ui':{'visibility':['app']}})
        def memory_metadata_selected()->CallToolResult:
            return CallToolResult(content=[],structuredContent=memory.metadata())
        if memory.preview_enabled:
            register_selected_preview(server,memory.preview_rows,
                security_schemes=[{'type':'oauth2','scopes':['waypoint.mcp.read',PREVIEW]}])
    def stored_progress():
        if not progress_path:return None
        store=ProgressStore(progress_path)
        try:
            stats=store.stats(progress_zone)
            return {'stats':stats,'habits':store.day(stats['date'])}
        finally:store.close()
    @server.tool(name='waypoint.progress',title='Read Waypoint progress',description='Read stored daily habits and their confirmed completion state.',annotations=READ_ONLY,meta={'securitySchemes':READ_SCHEME,'ui':{'visibility':['app']}},structured_output=True)
    async def progress()->dict:
        value=stored_progress()
        if trusted_coverage_read is None:
            return {'status':'ready',**value} if value is not None else {'status':'disconnected'}
        return project_progress(value,await read_coverage(),selected_reminders_scope,progress_zone)
    def write_store():
        if not PROGRESS_WRITE.get():raise PermissionError('Waypoint progress write authorization required')
        if not progress_path:raise RuntimeError('Waypoint progress store is not configured')
        return ProgressStore(progress_path)
    @server.tool(name='waypoint.habit_schedule',title='Schedule a Waypoint habit',description='Create or update a habit and schedule one daily occurrence. Requires explicit progress write authorization.',annotations=WRITE,meta={'securitySchemes':WRITE_SCHEME,'ui':{'visibility':['app']}},structured_output=True)
    def habit_schedule(habit_id:str,title:str,day:str)->dict:
        store=write_store()
        try:store.schedule(habit_id,title,day);return {'status':'saved','day':day}
        finally:store.close()
    @server.tool(name='waypoint.habit_complete',title='Update habit completion',description='Set completion for a scheduled daily habit using its current version. Rejects conflicting edits.',annotations=WRITE,meta={'securitySchemes':WRITE_SCHEME,'ui':{'visibility':['app']}},structured_output=True)
    def habit_complete(habit_id:str,day:str,done:bool,expected_version:int)->dict:
        store=write_store()
        try:return {'version':store.complete(habit_id,day,done,expected_version)}
        finally:store.close()
    @server.tool(name='waypoint.widget_stats',title='Read Waypoint widget stats',description='Read bounded owner-scoped widget totals from configured local snapshot, or explicit unavailable/stale status.',annotations=READ_ONLY,meta={'securitySchemes':READ_SCHEME,'ui':{'visibility':['app']}},structured_output=True)
    def widget_stats()->dict:
        value=stored_progress()
        return value['stats'] if value is not None else get_widget_stats(snapshot_path)
    @server.resource(uri,name='Waypoint',title='Waypoint',description='Read-only dashboard; no owner store connected',mime_type=MIME,meta={'ui':{'csp':{'connectDomains':[],'resourceDomains':[],'frameDomains':[]}},'openai/ui':{'availableDisplayModes':['fullscreen'],'preferredDisplayMode':'fullscreen'}})
    def resource()->str:return html
    return InternalOnly(server.streamable_http_app(streamable_http_path=ROUTE,json_response=True,stateless_http=True,max_request_body_size=16384),token,widget_stats,learning_enabled=learning is not None,memory_context_key=memory_context_key)

if __name__=='__main__':
    # Loopback-only: never accept arbitrary listener config or run behind an
    # unreviewed proxy. Production owner OAuth integration is a separate gate.
    uvicorn.run(build(read_internal_token(),os.environ.get('WAYPOINT_WIDGET_STATS_FILE'),os.environ.get('WAYPOINT_PROGRESS_FILE'),os.environ.get('WAYPOINT_TIMEZONE','UTC')),host='127.0.0.1',port=31121,proxy_headers=False,access_log=False,log_level='critical')
