"""Optional request-local composition for one selected Noop aggregate per grant.

Not mounted by current runtime, no server credentials, no network listener and
no fallback from existing Apple widget or broad MCP scope. Only an independently
reviewed issuer/gateway may supply authenticated contexts to these methods.
"""
from .aggregate_store import AggregateStore,AggregateStoreError
from .daily_aggregate_contract import METRICS,MAX_BODY

UPLOAD_PATH='/api/native/health/v1/daily-aggregate'
READ_TOOLS={'recovery_score':'waypoint.health_recovery_daily','strain_effort':'waypoint.health_strain_daily','hrv_rmssd_ms':'waypoint.health_hrv_daily'}
NO_STORE={'content-type':'application/json','cache-control':'private, no-store','x-content-type-options':'nosniff'}
UNAVAILABLE={'status':'unavailable','view':'health'}
DISCONNECTED={'status':'disconnected','view':'health'}

class AggregateBinding:
    def __init__(self,store=None):
        if store is not None and type(store) is not AggregateStore:raise TypeError('invalid store')
        self.store=store
    def native_request(self,method,path,content_type,body,*,verified_context=None):
        def reply(code,status):return code,{'status':status},NO_STORE.copy()
        if self.store is None or path!=UPLOAD_PATH:return reply(404,'unavailable')
        if method!='POST':return reply(405,'unavailable')
        if content_type!='application/json' or type(body) is not bytes or not 0<len(body)<=MAX_BODY:return reply(400,'invalid')
        try:return 200,self.store.upload(verified_context,body),NO_STORE.copy()
        except AggregateStoreError as e:
            code=str(e)
            if code in ('unauthorized','unauthorized_or_invalid'):return reply(401,'unauthorized')
            if code in ('conflict','request_conflict','deleted'):return reply(409,'conflict')
            if code=='limited':return reply(429,'limited')
            return reply(503,'unavailable')
    def read_tool(self,tool,*,verified_context=None):
        if self.store is None:return DISCONNECTED.copy()
        if type(tool) is not str or tool not in READ_TOOLS.values():return UNAVAILABLE.copy()
        metric=next(m for m,v in READ_TOOLS.items() if v==tool)
        try:return self.store.read(verified_context,metric)
        except (AggregateStoreError,ValueError,TypeError):return UNAVAILABLE.copy()
    def register_plugin_reads(self,server,context_providers):
        """Explicit allowlist mapping: metric -> trusted request-local context callable.
        No registration by default and no caller-controlled tool parameters.
        Each provider must prove that exact plugin+owner/consent+read scope.
        """
        if self.store is None:return False
        if type(context_providers) is not dict or not context_providers or not set(context_providers)<=READ_TOOLS.keys() or not all(callable(p) for p in context_providers.values()):raise TypeError('missing trusted context providers')
        from mcp.types import ToolAnnotations
        def register(metric,provider):
            name=READ_TOOLS[metric]
            @server.tool(name=name,title='Read selected Noop daily '+metric,description='Read one owner-authorized daily aggregate only.',
              annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False),
              meta={'securitySchemes':[{'type':'oauth2','scopes':[METRICS[metric][5]]}],'ui':{'visibility':['app']}},structured_output=True)
            def read()->dict:
                try:ctx=provider()
                except Exception:return UNAVAILABLE.copy()
                return self.read_tool(name,verified_context=ctx)
            return read
        for metric,provider in context_providers.items():register(metric,provider)
        return True
