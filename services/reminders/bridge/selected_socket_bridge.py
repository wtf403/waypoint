"""Single accepted Unix connection, owner-selected stdio provider only.
No listening/public socket, arbitrary RPC, logging, credential files or UID escalation.
systemd Accept=yes supplies a connected fd; kernel peer UID must match Waypoint.
"""
import asyncio,logging,os,pwd,socket,struct,hashlib
from contextlib import asynccontextmanager
from reminders_socket_wire import (V,MAX_FRAME,need,exact,scope,read_frame,write_frame,
    result_payload,valid_catalog,valid_lists,valid_tasks)

def peer_uid(writer):
    sock=writer.get_extra_info("socket")
    need(sock is not None and sock.family==socket.AF_UNIX)
    return struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize("3i")))[1]

async def handle(reader,writer,*,allowed_uid,load_scope,open_provider):
    verified_peer=False
    try:
        if peer_uid(writer)!=allowed_uid:return # before any request/manifest/provider read
        verified_peer=True
        request=await read_frame(reader)
        need(exact(request,("schemaVersion","op","scope")) and type(request["schemaVersion"]) is int and request["schemaVersion"]==V and request["op"]=="open" and scope(request["scope"]))
        selected,epoch=load_scope() # trusted local manifest validated inside provider identity
        need(scope(selected) and set(selected)==set(request["scope"]))
        current=lambda: load_scope()==(selected,epoch)
        async with open_provider() as provider:
            need(current())
            catalog=valid_catalog(await provider.list_tools())
            lists=valid_lists(result_payload(await provider.call_tool("reminders.list_lists",{})),selected)
            need(current())
            await write_frame(writer,{"schemaVersion":V,"status":"ready","catalog":catalog.model_dump(mode="json",by_alias=True,exclude_none=True),"lists":lists})
            seen=set()
            for _ in selected:
                req=await read_frame(reader)
                need(exact(req,("schemaVersion","op","listId")) and type(req["schemaVersion"]) is int and req["schemaVersion"]==V and req["op"]=="list_tasks" and type(req["listId"]) is str)
                lid=req["listId"]
                need(lid in selected and lid not in seen and current())
                seen.add(lid)
                data=valid_tasks(result_payload(await provider.call_tool("reminders.list_tasks",{"list_id":lid})),lid)
                need(current())
                await write_frame(writer,{"schemaVersion":V,"status":"ready","tasks":data})
    except Exception:
        # No provider error, credentials, task values or aliases in output/logs.
        if verified_peer:
            try:await write_frame(writer,{"schemaVersion":V,"status":"unavailable"})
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

async def main():
    need(os.geteuid()==pwd.getpwnam("reminders-mcp").pw_uid and os.geteuid()!=0)
    uid=pwd.getpwnam("sidebar-apps-waypoint").pw_uid
    sock=socket.socket(fileno=os.dup(0))
    reader,writer=await asyncio.open_connection(sock=sock,limit=MAX_FRAME+1)
    try:await asyncio.wait_for(handle(reader,writer,allowed_uid=uid,load_scope=enrolled_scope,open_provider=existing_provider),timeout=28)
    except Exception:
        writer.close()
        try:await writer.wait_closed()
        except Exception:pass

if __name__=="__main__":
    os.umask(0o077);logging.disable(logging.CRITICAL)
    try:asyncio.run(main())
    except BaseException:raise SystemExit(1) from None
