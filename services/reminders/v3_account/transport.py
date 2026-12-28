"""Parked v3 private Unix accepted-socket dispatch, no live listener or login.
Only a separately reviewed startup may provide exact owner consent loader,
fixed v3 provider context manager and existing legacy handler. Default delegates
legacy unchanged. No caller-selected tool/process, account or wildcard.
"""
import asyncio,socket,struct,time
from dataclasses import dataclass
from .wire import (V,MAX_FRAME,need,ref,decode,read_frame,send_frame,valid_req,payload,catalog,current,client_reply,unavailable)
CATALOG_TOOL='reminders.account_catalog';CURRENT_TOOL='reminders.account_current_list'
TOOLS={CATALOG_TOOL,CURRENT_TOOL}
@dataclass(frozen=True)
class BoundAccountConsent:
    binding_ref:str  # protected local config, not a public tool parameter
    owner_ref:str
    provider_account_ref:str
    revision:str
    active:bool=False
    all_private_read:bool=False
    shared_discovery_acknowledged:bool=False
    writes:bool=False
    shared_task_read:bool=False

def accepted_binding(b,requested):
    return (type(b) is BoundAccountConsent and b.active is True and b.all_private_read is True and b.shared_discovery_acknowledged is True and
            b.writes is False and b.shared_task_read is False and all(ref(x) for x in (b.binding_ref,b.owner_ref,b.provider_account_ref,b.revision)) and b.binding_ref==requested)

def linux_peer_uid(writer):
    s=writer.get_extra_info('socket');need(s is not None and s.family==socket.AF_UNIX)
    return struct.unpack('3i',s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize('3i')))[1]

class _Prefetched:
    def __init__(self,raw,reader):self.raw=raw;self.reader=reader
    async def readline(self):
        if self.raw is not None:raw=self.raw;self.raw=None;return raw
        return await self.reader.readline()

async def _v3(req,writer,load_binding,open_account_provider,now):
    start=now();valid_req(req);b=load_binding();need(accepted_binding(b,req['bindingRef']))
    def check():need(load_binding()==b and now()-start<60000)
    check()
    # Future startup supplies fixed AccountTools composition with exactly same
    # active account+owner revision. A fresh child catalogue on every explicit
    # detail request avoids trusting a UI token from another transport/session.
    async with open_account_provider(b) as provider:
        check();tools=(await provider.list_tools()).tools;need(len(tools)==2 and {t.name for t in tools}==TOOLS and all(t.annotations and t.annotations.read_only_hint is True and t.annotations.destructive_hint is False for t in tools));check()
        cat=catalog(payload(await provider.call_tool(CATALOG_TOOL,{})));check()
        expire=min(cat['expiresInMs'],60000-int(now()-start));need(expire>0)
        if req['op']=='catalog':
            # Provider session-bound catalogue ref never leaves local bridge.
            return {'schemaVersion':V,'status':'ready','kind':cat['kind'],'coverage':'unknown','expiresInMs':expire,'lists':cat['lists']},b
        chosen=next((r for r in cat['lists'] if r['listAlias']==req['listAlias']),None);need(chosen is not None)
        check();data=current(payload(await provider.call_tool(CURRENT_TOOL,{'catalog_ref':cat['catalogRef'],'list_alias':req['listAlias']})),cat['catalogRef'],req['listAlias']);check()
        ttl=min(data['expiresInMs'],expire-int(now()-start));need(ttl>0)
        return {'schemaVersion':V,'status':'ready','kind':data['kind'],'listAlias':req['listAlias'],'title':chosen['title'],'expiresInMs':ttl,'currentRecords':data['currentRecords']},b

async def dispatch(reader,writer,*,allowed_uid,legacy_handler,allow_account_read=False,
                   load_binding=None,open_account_provider=None,peer=linux_peer_uid,now=lambda:time.monotonic()*1000):
    # Default-off path does not even prefetch or inspect requests. The exact
    # existing legacy handler keeps its old selected v1/v2 grant behavior.
    if allow_account_read is not True:return await legacy_handler(reader,writer)
    owned=False;delegated=False
    try:
        need(callable(load_binding) and callable(open_account_provider))
        if peer(writer)!=allowed_uid:return
        owned=True;raw=await asyncio.wait_for(reader.readline(),timeout=4);need(raw.endswith(b'\n'))
        req=decode(raw[:-1]);need(type(req) is dict and type(req.get('schemaVersion')) is int)
        if req['schemaVersion'] in (1,2):
            delegated=True;return await legacy_handler(_Prefetched(raw,reader),writer)
        need(req['schemaVersion']==V)
        out,b=await asyncio.wait_for(_v3(req,writer,load_binding,open_account_provider,now),timeout=24)
        # Recheck consent immediately prior to publishing response. No fallback
        # to selected grant, no raw provider error, no unknown RPC forwarding.
        need(load_binding()==b and accepted_binding(b,req['bindingRef']))
        await send_frame(writer,client_reply(out,req))
    except Exception:
        if owned and not delegated:
            try:await send_frame(writer,unavailable())
            except Exception:pass
    finally:
        if not delegated:
            writer.close()
            try:await writer.wait_closed()
            except Exception:pass

class AccountSocketReader:
    """Future trusted Waypoint runtime client, same exact private socket.
    No route mounted; open_connection injection used only by fixture. No
    account binding or revision from MCP argument body.
    """
    def __init__(self,binding,path='/run/waypoint-reminders/selected.sock',*,allow_account_read=False,opener=None):
        self._binding=binding;self._path=path;self._enabled=allow_account_read is True;self._open=opener or asyncio.open_unix_connection
        if self._enabled:need(accepted_binding(binding,binding.binding_ref) and (path=='/run/waypoint-reminders/selected.sock' or opener is not None))
    async def request(self,op,list_alias=None):
        if not self._enabled:return unavailable()
        async def run():
            req={'schemaVersion':V,'op':op,'bindingRef':self._binding.binding_ref}
            if op=='current':req['listAlias']=list_alias
            valid_req(req);reader,writer=await self._open(self._path,limit=MAX_FRAME+1)
            try:await send_frame(writer,req);return client_reply(await read_frame(reader),req)
            finally:
                writer.close()
                try:await writer.wait_closed()
                except Exception:pass
        try:return await asyncio.wait_for(run(),timeout=25)
        except Exception:return unavailable()
