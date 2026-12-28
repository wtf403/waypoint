"""Waypoint reader over fixed private socket; no root, provider state, or credentials."""
import asyncio,json,os,stat
from pathlib import Path
from contextlib import asynccontextmanager
from mcp.types import ListToolsResult,CallToolResult,TextContent
try:
    from .reminders_socket_wire import V,CURRENT_V,MAX_FRAME,need,exact,scope,decode,read_frame,write_frame,valid_catalog,valid_lists,valid_tasks,valid_current_records,raise_unavailable_reply
    from .reminders_binding import SelectedListMcpReader
except ImportError:
    from reminders_socket_wire import V,CURRENT_V,MAX_FRAME,need,exact,scope,decode,read_frame,write_frame,valid_catalog,valid_lists,valid_tasks,valid_current_records,raise_unavailable_reply
    from reminders_binding import SelectedListMcpReader

FIXED_SOCKET="/run/waypoint-reminders/selected.sock"
SCOPE_PATH=Path("/etc/waypoint-reminders/selected-scope.json")
def configured_scope():
    # No new files in exact app-token credential directory. Independent root-managed
    # alias-only consent projection; actual provider checks against current manifest.
    parent=SCOPE_PATH.parent
    if not parent.exists():return None
    need(parent.resolve()==parent)
    fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        s=os.fstat(fd);need(s.st_uid==0 and s.st_gid==os.getegid() and stat.S_IMODE(s.st_mode)==0o750)
        try:f=os.open(SCOPE_PATH.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=fd)
        except FileNotFoundError:return None
        try:
            s=os.fstat(f);need(stat.S_ISREG(s.st_mode) and s.st_uid==0 and s.st_gid==os.getegid() and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o640 and 0<s.st_size<=8192)
            data=os.read(f,8193);need(len(data)<=8192)
        finally:os.close(f)
    finally:os.close(fd)
    doc=decode(data);need(exact(doc,("schemaVersion","selected")) and type(doc["schemaVersion"]) is int and doc["schemaVersion"]==V and scope(doc["selected"]))
    return tuple(doc["selected"])

def tool_payload(d):
    return CallToolResult(content=[TextContent(type="text",text=json.dumps(d,separators=(",",":"),ensure_ascii=True))])

class ScopedSession:
    def __init__(self,reader,writer,selected,catalog,lists):
        self.reader=reader;self.writer=writer;self.selected=selected
        self.catalog=catalog;self.lists=lists;self.seen=set()
    async def list_tools(self):return self.catalog
    async def call_tool(self,name,args):
        if name=="reminders.list_lists":
            need(args=={});return tool_payload(self.lists)
        need(name=="reminders.list_tasks" and exact(args,("list_id",)) and type(args["list_id"]) is str)
        lid=args["list_id"];need(lid in self.selected and lid not in self.seen);self.seen.add(lid)
        await write_frame(self.writer,{"schemaVersion":V,"op":"list_tasks","listId":lid})
        d=await read_frame(self.reader);raise_unavailable_reply(d)
        need(exact(d,("schemaVersion","status","tasks")) and type(d["schemaVersion"]) is int and d["schemaVersion"]==V and d["status"]=="ready")
        return tool_payload(valid_tasks(d["tasks"],lid))

@asynccontextmanager
async def connect_selected(path,selected):
    need(scope(selected))
    reader,writer=await asyncio.open_unix_connection(path,limit=MAX_FRAME+1)
    try:
        await write_frame(writer,{"schemaVersion":V,"op":"open","scope":list(selected)})
        d=await read_frame(reader);raise_unavailable_reply(d)
        need(exact(d,("schemaVersion","status","catalog","lists")) and type(d["schemaVersion"]) is int and d["schemaVersion"]==V and d["status"]=="ready")
        catalog=valid_catalog(ListToolsResult.model_validate(d["catalog"]))
        lists=valid_lists(d["lists"],selected)
        yield ScopedSession(reader,writer,selected,catalog,lists)
    finally:
        writer.close()
        try:await writer.wait_closed()
        except Exception:pass

class SelectedSocketReader:
    def __init__(self,selected,zone,*,socket_path=None):
        need(scope(selected));self.selected=tuple(selected);self.zone=zone;self.path=socket_path if socket_path is not None else FIXED_SOCKET
    async def read(self):
        async def scoped():
            async with connect_selected(self.path,self.selected) as session:
                return await SelectedListMcpReader(session,self.selected,self.zone).read()
        try:return await asyncio.wait_for(scoped(),timeout=26)
        except Exception:return None

# Explicit v2 client only; existing v1 reader stays byte-for-byte compatible
# in behavior. This mode must not be fed into HabitHistory/CoverageEvidence.
class CurrentScopedSession(ScopedSession):
    async def call_tool(self,name,args):
        if name=="reminders.list_lists":
            need(args=={});return tool_payload(self.lists)
        need(name=="reminders.list_current_records" and exact(args,("list_id",)) and type(args["list_id"]) is str)
        lid=args["list_id"];need(lid in self.selected and lid not in self.seen);self.seen.add(lid)
        await write_frame(self.writer,{"schemaVersion":CURRENT_V,"op":"list_current_records","listId":lid})
        d=await read_frame(self.reader);raise_unavailable_reply(d,version=CURRENT_V)
        need(exact(d,("schemaVersion","status","currentRecords")) and type(d["schemaVersion"]) is int and d["schemaVersion"]==CURRENT_V and d["status"]=="ready")
        return tool_payload(valid_current_records(d["currentRecords"],lid))

@asynccontextmanager
async def connect_current_selected(path,selected):
    need(scope(selected))
    reader,writer=await asyncio.open_unix_connection(path,limit=MAX_FRAME+1)
    try:
        await write_frame(writer,{"schemaVersion":CURRENT_V,"op":"open_current","scope":list(selected)})
        d=await read_frame(reader);raise_unavailable_reply(d,version=CURRENT_V)
        need(exact(d,("schemaVersion","status","catalog","lists")) and type(d["schemaVersion"]) is int and d["schemaVersion"]==CURRENT_V and d["status"]=="ready")
        catalog=valid_catalog(ListToolsResult.model_validate(d["catalog"]),current=True)
        lists=valid_lists(d["lists"],selected)
        yield CurrentScopedSession(reader,writer,selected,catalog,lists)
    finally:
        writer.close()
        try:await writer.wait_closed()
        except Exception:pass
