"""Source-only exact base/candidate comparison and synthetic scope separation."""
import asyncio,hashlib,importlib.util,json
from pathlib import Path
from datetime import datetime,timezone
from typing import Any
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from server import build
from calendar_binding import CalendarGrant,AuthorizedCalendarSearch,CONSENT,PROVIDER
from test_reminders_binding import Fake,SCOPE,OTHER

BASE=Path(__file__).resolve().parents[2]/'base/runtime/server.py'
spec=importlib.util.spec_from_file_location('exact_live_base',BASE)
previous=importlib.util.module_from_spec(spec);spec.loader.exec_module(previous)
TOKEN=('fictional_'+'x'*43).encode()
URL='http://127.0.0.1:31121/life-os/mcp'
URI='ui://life-os-preview/today-v0.2.7'
HTML_SHA='709a99a8733cc9a5ca2242202970dbd319d6e5cc167698dd4405c365b78993b9'
def obj(model):return model.model_dump(mode='json',by_alias=True,exclude_none=True)
async def run(app,callback):
    inner=app.app
    async with inner.router.lifespan_context(inner):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False) as anon:
            assert (await anon.get(URL)).status_code==401
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),trust_env=False,headers={'Authorization':'Bearer '+TOKEN.decode()}) as client:
            async with streamable_http_client(URL,http_client=client) as (rx,tx):
                async with ClientSession(rx,tx) as session:
                    await session.initialize()
                    return await callback(session)
async def collect(s):
    tools=sorted([obj(t) for t in (await s.list_tools()).tools],key=lambda x:x['name'])
    names={t['name'] for t in tools}
    read={'life_os.open','life_os.read','memory.metadata_list','waypoint.progress','waypoint.widget_stats'}
    assert names in (read, read|{'waypoint.habit_schedule','waypoint.habit_complete'})
    open_tool=next(t for t in tools if t['name']=='life_os.open')
    assert open_tool['inputSchema']=={'type':'object','properties':{}}
    assert open_tool['_meta']['openai/ui']['entrypoints']==[{'type':'global'}]
    response=await s.read_resource(URI);r=obj(response)
    text=r['contents'][0]['text'];assert hashlib.sha256(text.encode()).hexdigest()==HTML_SHA
    resources=[obj(x) for x in (await s.list_resources()).resources]
    calls={}
    for name,args in [('life_os.open',{}),('life_os.read',{'view':'tasks'}),('life_os.read',{'view':'calendar'}),('memory.metadata_list',{}),('waypoint.progress',{})]:
        calls[name+json.dumps(args)]=obj(await s.call_tool(name,args))
    assert (await s.call_tool('waypoint.habit_complete',{'habit_id':'x','day':'2026-12-25','done':True,'expected_version':1})).is_error
    return tools,resources,calls
async def main():
    old=await run(previous.build(TOKEN),collect);new=await run(build(TOKEN),collect)
    assert old[1:]==new[1:],'Default-disabled read results or resource changed'
    old_read=[t for t in old[0] if t['name'] not in ('waypoint.habit_schedule','waypoint.habit_complete')]
    assert len(new[0])==5
    for before,after in zip(old_read,new[0],strict=True):
        assert after['_meta'].pop('securitySchemes')==[{'type':'oauth2','scopes':['waypoint.mcp.read']}]
        assert before==after
    print('PASS intentional narrow 5-tool catalog, otherwise same annotations/input/output & global entrypoint, five read results, resource metadata + byte-identical live HTML, anonymous401 and denied legacy write')
    # Explicit fictional separately selected sources coexist without cross-lane calls.
    fake=Fake();cal_calls=[]
    grant=CalendarGrant(CONSENT,'f'*32,('fictional-calendar-A',),'UTC')
    async def calendar(args):
        cal_calls.append(args)
        return {'events':[],'has_more':False}
    app=build(TOKEN,authorized_reminders_session=fake,selected_reminders_scope=SCOPE,
              authorized_calendar_search=AuthorizedCalendarSearch(PROVIDER,grant.binding_id,calendar),selected_calendar_grant=grant)
    assert not fake.calls and not cal_calls
    async def check(s):
        assert {x.name for x in (await s.list_tools()).tools}=={x['name'] for x in old_read}
        task=(await s.call_tool('life_os.read',{'view':'tasks'})).structured_content
        assert task['items']['status']=='ready' and task['items']['coverage']=='unknown'
        assert task['aggregate']=={'status':'unavailable'} and 'habitHistory' not in task
        assert fake.calls==[('reminders.list_lists',{}),('reminders.list_tasks',{'list_id':SCOPE[0]})] and not cal_calls
        events=(await s.call_tool('life_os.read',{'view':'calendar'})).structured_content
        assert events['status']=='ready' and events['data']['items']==[]
        assert len(cal_calls)==1 and cal_calls[0]['calendar_ids']==['fictional-calendar-A']
        assert len(fake.calls)==2
        assert (await s.call_tool('waypoint.progress',{})).structured_content=={'status':'disconnected'}
        assert json.loads((await s.call_tool('memory.metadata_list',{})).content[0].text)=={'state':'disconnected'}
        assert len(fake.calls)==2 and len(cal_calls)==1
    await run(app,check)
    try:build(TOKEN,authorized_calendar_search=AuthorizedCalendarSearch(PROVIDER,'0'*32,calendar),selected_calendar_grant=grant)
    except ValueError:pass
    else:raise AssertionError('Calendar mismatched binding permitted')
    assert len(cal_calls)==1
    wrong=Fake(OTHER)
    async def no_cross(s):
        result=(await s.call_tool('life_os.read',{'view':'tasks'})).structured_content
        assert result['items']=={'status':'unavailable'}
        assert wrong.calls==[('reminders.list_lists',{})]
    await run(build(TOKEN,authorized_reminders_session=wrong,selected_reminders_scope=SCOPE),no_cross)
    print('PASS independently selected fictional Reminders and Calendar in one actual SDK app; exact scopes, unknown coverage, no cross-lane reads; v2, Memory preview, Learning remain unregistered when disabled')
if __name__=='__main__':asyncio.run(main())
