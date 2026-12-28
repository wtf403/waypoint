"""Health integration seam. No default listener, OAuth grant or source-data access.

A future gateway must validate audience, owner, consent, scope and the reviewed
native producer revision. VerifiedContext is INTERNAL, never parsed from client
body/header/URL. This module deliberately cannot resolve an identity or token.
"""
from .sleep_store import HealthSleepStore, VerifiedContext, SyncError, READ, UPLOAD
import json

UPLOAD_PATH="/api/native/health/v1/main-sleep"
READ_TOOL="waypoint.health_sleep_daily"
ERROR={"status":"unavailable","view":"health"}
DISCONNECTED={"status":"disconnected","view":"health"}
NO_STORE_HEADERS={"content-type":"application/json","cache-control":"private, no-store","x-content-type-options":"nosniff"}

def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("duplicate key")
        result[k]=v
    return result

def _bad_constant(_):raise ValueError("invalid number")

class HealthSyncBinding:
    def __init__(self,store=None):
        if store is not None and type(store) is not HealthSleepStore:raise TypeError("invalid store")
        self.store=store
    def native_request(self,method,path,content_type,body,*,verified_context=None):
        """Only a separately authenticated private gateway may call this seam.
        Do not publish it publicly or derive verified_context from request fields."""
        absent=(404,{"status":"unavailable"},NO_STORE_HEADERS.copy())
        denied=(401,{"status":"unauthorized"},NO_STORE_HEADERS.copy())
        if self.store is None or path!=UPLOAD_PATH:return absent
        if method!="POST":return (405,{"status":"unavailable"},NO_STORE_HEADERS.copy())
        try:self.store.context(verified_context,UPLOAD)
        except SyncError:return denied
        if content_type!="application/json" or type(body) is not bytes or len(body)>512:
            return (400,{"status":"invalid"},NO_STORE_HEADERS.copy())
        try:
            payload=json.loads(body,object_pairs_hook=_unique,parse_constant=_bad_constant)
            result=self.store.mutate(verified_context,payload)
            return 200,result,NO_STORE_HEADERS.copy()
        except (UnicodeError,ValueError,TypeError) as e:
            # Never disclose a body, identity, grant, database path or measurement in errors.
            code=str(e) if type(e) is SyncError else "invalid"
            if code=="unauthorized":return denied
            if code in ("conflict","request_conflict","deleted"):return 409,{"status":"conflict"},NO_STORE_HEADERS.copy()
            if code=="outside_window":return 422,{"status":"outside_window"},NO_STORE_HEADERS.copy()
            if code=="limit":return 429,{"status":"limited"},NO_STORE_HEADERS.copy()
            if code=="unavailable":return 503,{"status":"unavailable"},NO_STORE_HEADERS.copy()
            return 400,{"status":"invalid"},NO_STORE_HEADERS.copy()
    def plugin_read(self,verified_context=None):
        if self.store is None:return DISCONNECTED.copy()
        try:return self.store.read(verified_context)
        except (SyncError,ValueError,TypeError):return ERROR.copy()
    def register_plugin_read(self,server,context_provider):
        """Optional, no default registration. The host supplies trusted request-local
        context. No model-visible tool, no public upload/write tool, no user arguments."""
        if self.store is None:return False
        if not callable(context_provider):raise TypeError("missing trusted context provider")
        from mcp.types import ToolAnnotations
        @server.tool(name=READ_TOOL,title="Read authorized Noop main sleep history",
                     description="Read only the selected, owner-authorized Noop main-sleep aggregate.",
                     annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False),
                     meta={"securitySchemes":[{"type":"oauth2","scopes":[READ]}],"ui":{"visibility":["app"]}},
                     structured_output=True)
        def health_read()->dict:
            try:ctx=context_provider()
            except Exception:return ERROR.copy()
            return self.plugin_read(ctx)
        return True
