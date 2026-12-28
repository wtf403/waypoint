"""Exact pinned SDK catalog, source-only fixture. No real data or writes."""
import asyncio,hashlib
from pathlib import Path
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from server import build
TOKEN=('fixture_'+'x'*43).encode();URL='http://127.0.0.1:31121/life-os/mcp';URI='ui://life-os-preview/today-v0.2.9'
READ={'life_os.open','life_os.read','memory.metadata_list','waypoint.progress','waypoint.widget_stats'}
WRITE={'waypoint.habit_schedule','waypoint.habit_complete'}
async def check(write=False):
    app=build(TOKEN);inner=app.app
    async with inner.router.lifespan_context(inner):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False) as anon:
            assert (await anon.get(URL)).status_code==401
        headers={'Authorization':'Bearer '+TOKEN.decode()}
        if write:headers['x-waypoint-progress-write']='1' # exact existing internal verified-scope forwarding in synthetic fixture only
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False,headers=headers) as c:
            async with streamable_http_client(URL,http_client=c) as (r,w):
                async with ClientSession(r,w) as session:
                    await session.initialize()
                    tools={t.name:t for t in (await session.list_tools()).tools}
                    assert set(tools)==(READ|WRITE if write else READ),set(tools)
                    for n,t in tools.items():
                        assert t.meta['securitySchemes']==[{'type':'oauth2','scopes':['waypoint.mcp.read']+(['waypoint.progress.write'] if n in WRITE else [])}],n
                    assert tools['life_os.open'].meta['openai/ui']['entrypoints']==[{'type':'global'}]
                    assert tools['life_os.open'].meta['ui']['resourceUri']==URI
                    assert tools['life_os.open'].input_schema=={'type':'object','properties':{}}
                    resource=(await session.read_resource(URI)).contents[0]
                    assert hashlib.sha256(resource.text.encode()).hexdigest()=='afa2a57c340572d12c56603e92b3284c3990c18d508aac69f5ba45ebf40016c1'
                    if not write:
                        result=await session.call_tool('waypoint.habit_complete',{'habit_id':'fictional','day':'2026-12-25','done':True,'expected_version':1})
                        assert result.is_error
                    print('PASS', 'explicit authorized legacy write catalog' if write else 'read-only dashboard catalog',sorted(tools), 'global entrypoint and exact live HTML; no anonymous access')
async def main():
 await check();await check(True)
if __name__=='__main__':asyncio.run(main())
