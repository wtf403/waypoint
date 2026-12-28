"""Actual installed Radicale and vobject, isolated WSGI in process.
Synthetic storage and authentication only. No socket/listener/network.
"""
import asyncio,base64,bcrypt,io,tempfile
from pathlib import Path
from wsgiref.util import setup_testing_defaults
import radicale,radicale.config
from reader import *
from dataclasses import replace
from test_reader import G,NOW,event,ics

async def run():
    with tempfile.TemporaryDirectory(prefix='waypoint-calendar-fictional-') as tmp:
        root=Path(tmp);password=b'fictional-calendar-fixture'
        (root/'users').write_bytes(b'waypoint:'+bcrypt.hashpw(password,bcrypt.gensalt())+b'\n')
        config=radicale.config.load([])
        config.update({'auth':{'type':'htpasswd','htpasswd_filename':str(root/'users'),'htpasswd_encryption':'autodetect'},
            'rights':{'type':'owner_only','permit_delete_collection':'False','permit_overwrite_collection':'False'},
            'storage':{'filesystem_folder':str(root/'collections')},'web':{'type':'none'}},'fictional fixture')
        app=radicale.Application(config)
        def call(method,path,body=b'',depth=None,auth=True,ctype='application/xml'):
            env={};setup_testing_defaults(env);env.update({'REQUEST_METHOD':method,'PATH_INFO':path,'wsgi.input':io.BytesIO(body),'CONTENT_LENGTH':str(len(body)),'CONTENT_TYPE':ctype})
            if depth is not None:env['HTTP_DEPTH']=depth
            if auth:env['HTTP_AUTHORIZATION']='Basic '+base64.b64encode(b'waypoint:'+password).decode()
            status=[]
            def started(s,h):status.append(int(s.split()[0]))
            returned=app(env,started)
            try: content=b''.join(returned)
            finally:
                if hasattr(returned,'close'):returned.close()
            return Reply(status[0],content)
        assert call('PROPFIND','/waypoint/',depth='0').status==207
        for path,kind in [(G.collection_path,'VEVENT'),('/waypoint/habits/','VTODO')]:
            body=('<C:mkcalendar xmlns:D="DAV:" xmlns:C="urn:ietf:params:xml:ns:caldav"><D:set><D:prop><C:supported-calendar-component-set><C:comp name="'+kind+'"/></C:supported-calendar-component-set></D:prop></D:set></C:mkcalendar>').encode()
            result=call('MKCALENDAR',path,body)
            assert result.status==201,result.status
        # Fictional recurring timed event and one all-day item. Unapproved
        # description must be removed by server-side projection; no content logs.
        data=ics(event(uid='fictional-day',extra='DESCRIPTION:fictional-private-not-projected\r\n')).encode()
        assert call('PUT',G.collection_path+'day.ics',data,ctype='text/calendar').status==201
        timed=ics(event(uid='fictional-recurring',start='DTSTART:20270314T140000Z',end='DTEND:20270314T150000Z',extra='RRULE:FREQ=DAILY;COUNT=3\r\nDESCRIPTION:fictional-private-not-projected\r\n')).encode()
        assert call('PUT',G.collection_path+'timed.ics',timed,ctype='text/calendar').status==201
        observed=[];wire=[]
        async def transport(method,url,depth,body):
            assert url==ORIGIN+G.collection_path and method in ('PROPFIND','REPORT')
            observed.append((method,depth));reply=call(method,G.collection_path,body,depth)
            wire.append(reply)
            return reply
        reader=SelectedCalDavReader(AuthorizedTransport(G.binding_id,transport),G,clock=lambda:NOW)
        result=await reader.read()
        print('Synthetic Radicale response statuses:',[x.status for x in wire])
        # Strip fixture contents in receipt; only metadata counts reported.
        print('Calendar result status:',result['status'],'returned rows:',len(result.get('data',{}).get('items',[])))
        assert observed==[('PROPFIND','0'),('REPORT','1')]
        assert result['status']=='unavailable'
        assert b'DESCRIPTION' in wire[-1].body and b'RRULE' not in wire[-1].body
        print('PASS strict default refuses Radicale response: property selection ignored, recurrence expanded')
        compound=replace(G,consent=COMPOUND_CONSENT)
        observed.clear();wire.clear()
        result=await SelectedCalDavReader(AuthorizedTransport(compound.binding_id,transport,compound.consent),compound,clock=lambda:NOW).read()
        assert result['status']=='ready',result['status']
        assert len(result['data']['items'])==4
        assert sum(x['allDay'] for x in result['data']['items'])==1
        assert 'fictional-private-not-projected' not in str(result)
        # Diagnose boundary behavior using fictional all-day day=exclusive-end.
        edge=ics(event(uid='fictional-end-boundary',start='DTSTART;VALUE=DATE:20270320',end='DTEND;VALUE=DATE:20270321')).encode()
        assert call('PUT',G.collection_path+'edge.ics',edge,ctype='text/calendar').status==201
        observed.clear();wire.clear()
        resultEdge=await SelectedCalDavReader(AuthorizedTransport(compound.binding_id,transport,compound.consent),compound,clock=lambda:NOW).read()
        print('Exact home-zone date boundary response:',resultEdge['status'],'boundary returned by provider:',b'fictional-end-boundary' in wire[-1].body)
        assert resultEdge['status']=='unavailable' and b'fictional-end-boundary' in wire[-1].body
        padded=replace(G,consent=RADICALE_WINDOW_CONSENT)
        observed.clear();wire.clear()
        resultPadded=await SelectedCalDavReader(AuthorizedTransport(padded.binding_id,transport,padded.consent),padded,clock=lambda:NOW).read()
        assert resultPadded['status']=='ready' and len(resultPadded['data']['items'])==4
        assert all(row['start']<'2027-03-20' for row in resultPadded['data']['items'])
        print('PASS separately consented UTC/home union retains exact seven-day display and excludes first next-day event')
        assert call('PROPFIND',G.collection_path,depth='0',auth=False).status==401
        print('PASS actual Radicale WSGI: VEVENT component, exact REPORT/expansion, strict/compound consent separation, one all-day plus three recurrences, anonymous401; no real service')
if __name__=='__main__':asyncio.run(run())
