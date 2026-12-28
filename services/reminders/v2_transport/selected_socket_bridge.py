"""Single accepted Unix connection, owner-selected stdio provider only.
No listening/public socket, arbitrary RPC, logging, credential files or UID escalation.
systemd Accept=yes supplies a connected fd; kernel peer UID must match Waypoint.
"""
import argparse,asyncio,logging,os,pwd,socket,struct,hashlib
from contextlib import asynccontextmanager
from reminders_socket_wire import (V,CURRENT_V,MAX_FRAME,need,exact,scope,read_frame,write_frame,
    result_payload,valid_catalog,valid_lists,valid_tasks,valid_current_records,SAFE_FAILURE_STAGES)

def peer_uid(writer):
    sock=writer.get_extra_info("socket")
    need(sock is not None and sock.family==socket.AF_UNIX)
    return struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize("3i")))[1]

async def handle(reader,writer,*,allowed_uid,load_scope,open_provider,open_current_provider=None):
    verified_peer=False;matched_consent=False;stage=None;version=V;current_mode=False
    try:
        if peer_uid(writer)!=allowed_uid:return # before any request/manifest/provider read
        verified_peer=True
        request=await read_frame(reader)
        need(exact(request,("schemaVersion","op","scope")) and type(request["schemaVersion"]) is int and scope(request["scope"]))
        if request["schemaVersion"]==CURRENT_V:
            version=CURRENT_V
            need(request["op"]=="open_current" and callable(open_current_provider))
            current_mode=True
        else:need(request["schemaVersion"]==V and request["op"]=="open")
        selected,epoch=load_scope() # trusted local manifest validated inside provider identity
        need(scope(selected) and set(selected)==set(request["scope"]))
        matched_consent=True
        current=lambda: load_scope()==(selected,epoch)
        stage="provider_start"
        async with (open_current_provider if current_mode else open_provider)() as provider:
            stage="consent_changed";need(current())
            stage="provider_catalog";catalog=valid_catalog(await provider.list_tools(),current=current_mode)
            stage="provider_binding";lists=valid_lists(result_payload(await provider.call_tool("reminders.list_lists",{})),selected)
            stage="consent_changed";need(current())
            stage="response"
            await write_frame(writer,{"schemaVersion":version,"status":"ready","catalog":catalog.model_dump(mode="json",by_alias=True,exclude_none=True),"lists":lists})
            seen=set()
            for _ in selected:
                stage="request_invalid";req=await read_frame(reader)
                need(exact(req,("schemaVersion","op","listId")) and type(req["schemaVersion"]) is int and req["schemaVersion"]==version
                     and req["op"]==("list_current_records" if current_mode else "list_tasks") and type(req["listId"]) is str)
                lid=req["listId"]
                need(lid in selected and lid not in seen)
                stage="consent_changed";need(current())
                seen.add(lid)
                stage="provider_task"
                returned=result_payload(await provider.call_tool("reminders.list_current_records" if current_mode else "reminders.list_tasks",{"list_id":lid}))
                # Preserve explicit generic provider denials as a stage rather
                # than calling them malformed data; no raw error is returned.
                need(not (exact(returned,("source","status")) and returned["status"]=="unavailable"))
                stage="provider_task_result";data=(valid_current_records if current_mode else valid_tasks)(returned,lid)
                stage="consent_changed";need(current())
                stage="response"
                await write_frame(writer,{"schemaVersion":version,"status":"ready",("currentRecords" if current_mode else "tasks"):data})
    except Exception:
        # No provider error, credentials, task values or aliases in output/logs.
        if verified_peer:
            try:
                message={"schemaVersion":version,"status":"unavailable"}
                if matched_consent and stage in SAFE_FAILURE_STAGES:message["stage"]=stage
                await write_frame(writer,message)
            except Exception:pass
    finally:
        writer.close()
        try:await writer.wait_closed()
        except Exception:pass

def enrolled_scope():
    from reminders_mcp.owner_scope import STATE,load_selection
    from pyicloud.services.reminders.models import RemindersList
    account,selected=load_selection(STATE,RemindersList)
    aliases=tuple(row.alias for row in selected)
    # Ephemeral private binding equality only; NEVER return or persist epoch/account.
    epoch=hashlib.sha256((account+"\0"+"\0".join(aliases)).encode()).digest()
    return aliases,epoch

@asynccontextmanager
async def existing_provider():
    from mcp import Client,StdioServerParameters
    params=StdioServerParameters(command="/opt/reminders-mcp/venv/bin/python",
      args=["-m","reminders_mcp.owner_mcp","--owner-selected"],cwd="/opt/reminders-mcp/source")
    async with Client(params,read_timeout_seconds=12) as provider:
        yield provider

@asynccontextmanager
async def existing_current_provider():
    # Fixed private stdio mode; never arbitrary subprocess or caller-selected code.
    from mcp import Client,StdioServerParameters
    params=StdioServerParameters(command="/opt/reminders-mcp/venv/bin/python",
      args=["-m","reminders_mcp.owner_current_mcp","--owner-selected-current-records"],cwd="/opt/reminders-mcp/source")
    async with Client(params,read_timeout_seconds=12) as provider:
        yield provider

async def main(*,allow_current_records=False):
    need(os.geteuid()==pwd.getpwnam("reminders-mcp").pw_uid and os.geteuid()!=0)
    uid=pwd.getpwnam("sidebar-apps-waypoint").pw_uid
    sock=socket.socket(fileno=os.dup(0))
    reader,writer=await asyncio.open_connection(sock=sock,limit=MAX_FRAME+1)
    try:await asyncio.wait_for(handle(reader,writer,allowed_uid=uid,load_scope=enrolled_scope,open_provider=existing_provider,open_current_provider=existing_current_provider if allow_current_records is True else None),timeout=28)
    except Exception:
        writer.close()
        try:await writer.wait_closed()
        except Exception:pass

if __name__=="__main__":
    os.umask(0o077);logging.disable(logging.CRITICAL)
    # Default exact v1 executable remains unchanged. Current mode requires
    # explicit separately reviewed local service-template argument.
    parser=argparse.ArgumentParser()
    parser.add_argument("--allow-current-records",action="store_true")
    args=parser.parse_args()
    try:asyncio.run(main(allow_current_records=args.allow_current_records))
    except BaseException:raise SystemExit(1) from None
