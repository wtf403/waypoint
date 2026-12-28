"""Trusted Waypoint owner/client bound account-read v3 projection.
Not mounted in legacy runtime, no issuer/scope/grant automatically enabled.
Verified context supplied only by separately authenticated gateway/middleware.
"""
from dataclasses import dataclass
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import json,time
from .wire import MAX_FRAME,ref,alias,valid_req,client_reply,unavailable
from .transport import BoundAccountConsent,accepted_binding,AccountSocketReader
READ_SCOPE='reminders.account.private.read'
BASE_SCOPE='waypoint.mcp.read'
AUDIENCE='https://waypoint.403.wtf/life-os/mcp'
UI_CATALOG='reminders.account_catalog'
UI_CURRENT='reminders.account_current_list'
TOOLS=frozenset((UI_CATALOG,UI_CURRENT))
@dataclass(frozen=True)
class VerifiedOwnerReadContext:
    owner_ref:str
    provider_account_ref:str
    revision:str
    session_ref:str
    client_ref:str
    expires_at:float
    audience:str=AUDIENCE
    scopes:frozenset=frozenset()
    verified:bool=False

class AccountReadBinding:
    def __init__(self,transport=None,active_binding=None,verified_context=None,client_ref=None,zone='UTC',*,allow_account_read=False,
                 now=lambda:datetime.now(timezone.utc),monotonic=time.monotonic):
        self.enabled=allow_account_read is True;self._transport=transport;self._binding=active_binding;self._ctx=verified_context
        self._client=client_ref;self._zone=ZoneInfo(zone);self._now=now;self._mono=monotonic
        if self.enabled and not (type(transport) is AccountSocketReader and transport._enabled and callable(active_binding) and callable(verified_context) and ref(client_ref)):
            raise ValueError('incomplete trusted account-read binding')
    def _current(self):
        if not self.enabled:return None
        try:
            b=self._binding();g=self._ctx();now=self._now().timestamp()
            if (type(b) is BoundAccountConsent and accepted_binding(b,b.binding_ref) and self._transport._binding==b and type(g) is VerifiedOwnerReadContext and g.verified is True and
                g.audience==AUDIENCE and type(g.scopes) is frozenset and g.scopes==frozenset({BASE_SCOPE,READ_SCOPE}) and ref(g.session_ref) and ref(g.client_ref) and g.client_ref==self._client and
                (g.owner_ref,g.provider_account_ref,g.revision)==(b.owner_ref,b.provider_account_ref,b.revision) and type(g.expires_at) in (int,float) and 0<g.expires_at-now<=120):return b,g
        except Exception:pass
        return None
    def available(self):return self._current() is not None
    async def _read(self,op,lid=None):
        auth=self._current()
        if auth is None or op=='current' and not alias(lid,'list'):return unavailable()
        b,g=auth;start=self._mono();day=self._now().astimezone(self._zone).date().isoformat()
        try:
            req={'schemaVersion':3,'op':op,'bindingRef':b.binding_ref}
            if op=='current':req['listAlias']=lid
            valid_req(req)
            out=client_reply(await self._transport.request(op,lid),req)
            if self._current()!=auth or out['status']!='ready':return unavailable()
            ttl=min(out['expiresInMs']-int((self._mono()-start)*1000),int((g.expires_at-self._now().timestamp())*1000))
            if ttl<=0:return unavailable()
            if op=='current':
                if self._now().astimezone(self._zone).date().isoformat()!=day:return unavailable()
                # Device UI groups recorded current due dates in verified owner
                # civil zone; no inferred recurrence/occurrence coverage.
                return out|{'expiresInMs':ttl,'day':day,'timeZone':self._zone.key}
            return out|{'expiresInMs':ttl}
        except Exception:return unavailable()
    async def catalog(self):return await self._read('catalog')
    async def current(self,list_alias):return await self._read('current',list_alias)

    async def app_result(self,op,list_alias=None):
        """Outer host result only: status to model, validated private wire to app.
        The internal provider/Unix v3 wire and existing selected v1/v2 remain
        unchanged. A fresh verified exact owner/client context is checked before
        the operation and immediately before returning any app-only data.
        """
        auth=self._current()
        if auth is None or op not in ('catalog','current') or (op=='current' and not alias(list_alias,'list')) or (op=='catalog' and list_alias is not None):
            return app_unavailable()
        b,g=auth
        try:
            data=await self._read(op,list_alias)
            if self._current()!=auth or type(data) is not dict or data.get('status')!='ready':return app_unavailable()
            # Revalidate exact output again at the public-app boundary; no
            # arbitrary provider fields or a legacy/model-visible fallback.
            req={'schemaVersion':3,'op':op,'bindingRef':b.binding_ref}
            if op=='current':req['listAlias']=list_alias
            valid_req(req)
            if op=='current':
                day=self._now().astimezone(self._zone).date().isoformat()
                if data.get('day')!=day or data.get('timeZone')!=self._zone.key:return app_unavailable()
                bare={k:v for k,v in data.items() if k not in ('day','timeZone')}
                client_reply(bare,req)
            else:client_reply(data,req)
            ttl=min(data['expiresInMs'],int((g.expires_at-self._now().timestamp())*1000))
            if ttl<=0:return app_unavailable()
            # Copy/freeze only the strictly validated bounded app payload.
            raw=json.dumps(data|{'expiresInMs':ttl},separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
            if len(raw)>MAX_FRAME:return app_unavailable()
            payload=json.loads(raw)
            if self._current()!=auth:return app_unavailable()
            if op=='current' and self._now().astimezone(self._zone).date().isoformat()!=payload['day']:return app_unavailable()
            from mcp.types import CallToolResult
            return CallToolResult(content=[],structuredContent={'status':'ready'},_meta={'remindersAccountV3':payload})
        except Exception:return app_unavailable()

def app_unavailable():
    from mcp.types import CallToolResult
    return CallToolResult(content=[],structuredContent={'status':'unavailable'})

def register_account_tools(server,binding):
    # Future reviewed server.build calls this **only** after separately gated
    # middleware configuration; default server catalogue unchanged. Its
    # ScopedMCPServer.list_tools must additionally hide TOOLS unless
    # binding.available() per request. Caller cannot supply owner/grant.
    # Only actual verified host UI metadata delivery may enable the app route.
    if type(binding) is not AccountReadBinding or not binding.enabled:return False
    from typing import Annotated,Literal
    from pydantic import BaseModel,ConfigDict
    from mcp.types import CallToolResult,ToolAnnotations
    class PrivateAppSummary(BaseModel):
        model_config=ConfigDict(extra='forbid')
        status:Literal['ready','unavailable']
    read=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)
    meta={'securitySchemes':[{'type':'oauth2','scopes':[BASE_SCOPE,READ_SCOPE]}],'ui':{'visibility':['app']}}
    @server.tool(name=UI_CATALOG,title='Read Reminders lists',description='Read owner-authorized private list metadata in the app only.',annotations=read,meta=meta)
    async def catalog_tool()->Annotated[CallToolResult,PrivateAppSummary]:
        return await binding.app_result('catalog')
    @server.tool(name=UI_CURRENT,title='Read Reminders list',description='Read bounded observed records from one current owner-private list in the app only.',annotations=read,meta=meta)
    async def current_tool(list_alias:str)->Annotated[CallToolResult,PrivateAppSummary]:
        return await binding.app_result('current',list_alias)
    return True
