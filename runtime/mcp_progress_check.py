"""Isolated real-SDK fixture. Temporary database and fictional credential only."""
import asyncio
from datetime import datetime, timezone
import multiprocessing
import tempfile

import httpx2
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from server import build


async def check(path):
    token = 'fixture_' + 'x' * 40
    process = multiprocessing.Process(target=uvicorn.run,
        args=(build(token.encode(), progress_path=path),),
        kwargs=dict(host='127.0.0.1', port=31129, log_level='critical', access_log=False))
    process.start()
    try:
        async with httpx2.AsyncClient() as client:
            for _ in range(40):
                try:
                    if (await client.get('http://127.0.0.1:31129/life-os/widget-stats')).status_code == 401:
                        break
                except Exception:
                    pass
                await asyncio.sleep(.1)
            else:
                raise RuntimeError('fixture listener did not become ready')
        day = datetime.now(timezone.utc).date().isoformat()
        for writable in (False, True):
            headers = {'authorization': 'Bearer ' + token}
            if writable:
                headers['x-waypoint-progress-write'] = '1'
            async with httpx2.AsyncClient(headers=headers) as client:
                async with streamable_http_client('http://127.0.0.1:31129/life-os/mcp', http_client=client) as streams:
                    async with ClientSession(*streams) as session:
                        await session.initialize()
                        result = await session.call_tool('waypoint.habit_schedule',
                            dict(habit_id='fictional', title='Fixture only', day=day))
                        assert bool(result.is_error) == (not writable), result
                        if writable:
                            result = await session.call_tool('waypoint.habit_complete',
                                dict(habit_id='fictional', day=day, done=True, expected_version=0))
                            assert not result.is_error, result
                            result = await session.call_tool('waypoint.progress', {})
                            assert result.structured_content['stats']['done'] == 1, result
                            response = await client.get('http://127.0.0.1:31129/life-os/widget-stats')
                            assert response.json()['done'] == 1
        print('PASS real MCP initialization, write denial, scheduling, completion and shared HTTP totals')
    finally:
        process.terminate()
        process.join(5)
        if process.is_alive():
            process.kill()
            process.join()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(check(directory + '/fixture.sqlite'))
