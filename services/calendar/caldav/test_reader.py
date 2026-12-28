"""Fictional provider XML/ICS only. No real collection or auth."""
from datetime import date,datetime,timezone
from dataclasses import replace
import unittest
from xml.etree import ElementTree as ET
from reader import *

NOW=datetime(2027,3,13,18,tzinfo=timezone.utc)
G=Grant(CONSENT,'a'*32,'/waypoint/calendar-test/','America/New_York')
PREFIX=G.collection_path

def response(propname,h,build,status='HTTP/1.1 200 OK'):
    root=ET.Element(D+'multistatus')
    r=ET.SubElement(root,D+'response');ET.SubElement(r,D+'href').text=h
    ps=ET.SubElement(r,D+'propstat');p=ET.SubElement(ps,D+'prop')
    build(p);ET.SubElement(ps,D+'status').text=status
    return Reply(207,ET.tostring(root,encoding='utf-8'))

def capability(kind='VEVENT'):
    def add(p):
        res=ET.SubElement(p,D+'resourcetype');ET.SubElement(res,D+'collection');ET.SubElement(res,C+'calendar')
        comps=ET.SubElement(p,C+'supported-calendar-component-set');ET.SubElement(comps,C+'comp',{'name':kind})
    return response('capability',PREFIX,add)

def ics(*events):
    return 'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Fictional//EN\r\n'+''.join(events)+'END:VCALENDAR\r\n'
def event(uid='private-fixture-uid',start='DTSTART;VALUE=DATE:20270314',end='DTEND;VALUE=DATE:20270315',extra=''):
    return 'BEGIN:VEVENT\r\nUID:'+uid+'\r\nDTSTAMP:20270313T180000Z\r\n'+start+'\r\n'+end+'\r\nSUMMARY:Fictional learning\r\n'+extra+'END:VEVENT\r\n'
def report(data=None,href=None,status='HTTP/1.1 200 OK'):
    return response('calendar-data',href or PREFIX+'test.ics',lambda p:setattr(ET.SubElement(p,C+'calendar-data'),'text',data or ics(event())),status)

async def read(cap=None,rep=None,g=G):
    calls=[]
    async def transport(method,url,depth,body):
        calls.append((method,url,depth,body))
        return cap or capability() if method=='PROPFIND' else rep or report()
    result=await SelectedCalDavReader(AuthorizedTransport(g.binding_id,transport,g.consent),g,clock=lambda:NOW).read()
    return result,calls

class TestReader(unittest.IsolatedAsyncioTestCase):
    async def test_exact_selected_depth_query_and_dst(self):
        result,calls=await read()
        self.assertEqual(result['status'],'ready')
        self.assertEqual(result['data']['items'][0]['start'],'2027-03-14')
        self.assertEqual(result['data']['items'][0]['end'],'2027-03-15')
        self.assertNotIn('private-fixture-uid',str(result))
        self.assertEqual([(m,u,d) for m,u,d,_ in calls],[('PROPFIND',ORIGIN+PREFIX,'0'),('REPORT',ORIGIN+PREFIX,'1')])
        xml=ET.fromstring(calls[1][3]);time_range=xml.find('.//'+C+'time-range');expand=xml.find('.//'+C+'expand')
        self.assertEqual(time_range.attrib,{'start':'20270313T050000Z','end':'20270320T040000Z'})
        self.assertEqual(expand.attrib,time_range.attrib)
        self.assertIn('America/New_York',xml.findtext(C+'timezone'))
        self.assertNotIn('DESCRIPTION',calls[1][3].decode())
    async def test_vtodo_rejected_before_report(self):
        result,calls=await read(capability('VTODO'))
        self.assertEqual(result,UNAVAILABLE);self.assertEqual(len(calls),1)
    async def test_floating_timed_and_unexpanded_rule_denied(self):
        for data in (ics(event(start='DTSTART:20270314T120000',end='DTEND:20270314T130000')),
                     ics(event(extra='RRULE:FREQ=DAILY\r\n')),ics(event(extra='DESCRIPTION:unapproved content\r\n'))):
            result,_=await read(rep=report(data));self.assertEqual(result,UNAVAILABLE)
    async def test_selected_expanded_recurrence_and_cancelled(self):
        a=event(start='DTSTART:20270314T140000Z',end='DTEND:20270314T150000Z')
        b=event(start='DTSTART:20270316T140000Z',end='DURATION:PT1H',extra='RECURRENCE-ID:20270315T140000Z\r\n')
        c=event(start='DTSTART:20270317T140000Z',end='DTEND:20270317T150000Z',extra='RECURRENCE-ID:20270317T140000Z\r\nSTATUS:CANCELLED\r\n')
        result,_=await read(rep=report(ics(a,b,c)))
        self.assertEqual(result['status'],'ready')
        rows=result['data']['items'];self.assertEqual(len(rows),2);self.assertEqual(rows[0]['id'],rows[1]['id'])
        self.assertIsNotNone(rows[1]['recurrenceId'])
    async def test_incomplete_external_cross_collection_duplicate_and_bad_type(self):
        for bad in (report(href='https://example.invalid/evil.ics'),report(href='/waypoint/habits/test.ics'),
                    report(status='HTTP/1.1 507 Insufficient Storage'),report(ics(event(),event())),
                    Reply(207,b'<!DOCTYPE foo [<!ENTITY x "fixture">]><foo/>'),Reply(507,b'failed'),
                    report(ics(event(start='DTSTART;VALUE=DATE:20270320',end='DTEND;VALUE=DATE:20270321')))):
            result,_=await read(rep=bad);self.assertEqual(result,UNAVAILABLE)
    async def test_explicit_compound_grant_projects_only_reviewed_fields(self):
        data=ics(event(extra='DESCRIPTION:synthetic-private\r\nLOCATION:fictional-location\r\n'))
        result,_=await read(rep=report(data),g=replace(G,consent=COMPOUND_CONSENT))
        self.assertEqual(result['status'],'ready')
        self.assertNotIn('synthetic-private',str(result));self.assertNotIn('fictional-location',str(result))
        with self.assertRaises(ValueError):SelectedCalDavReader(AuthorizedTransport(G.binding_id,lambda *x:None),replace(G,consent=COMPOUND_CONSENT))
    async def test_boundary_grant_is_explicit_and_bounded(self):
        g=replace(G,consent=RADICALE_WINDOW_CONSENT)
        edge=event(uid='excluded-boundary',start='DTSTART;VALUE=DATE:20270320',end='DTEND;VALUE=DATE:20270321')
        result,calls=await read(rep=report(ics(event(),edge)),g=g)
        self.assertEqual(result['status'],'ready');self.assertEqual(len(result['data']['items']),1)
        actual=ET.fromstring(calls[-1][3]).find('.//'+C+'time-range').attrib
        self.assertEqual(actual,{'start':'20270313T000000Z','end':'20270320T040000Z'})
        entirely_outside=event(uid='impossible',start='DTSTART;VALUE=DATE:20270325',end='DTEND;VALUE=DATE:20270326')
        untrusted,_=await read(rep=report(ics(entirely_outside)),g=g)
        self.assertEqual(untrusted,UNAVAILABLE)
    async def test_authoritative_empty_only_success(self):
        result,_=await read(rep=Reply(207,b'<D:multistatus xmlns:D="DAV:"/>'))
        self.assertEqual(result['status'],'ready');self.assertEqual(result['data']['items'],[])
        for bad in (replace(G,collection_path='/waypoint/habits/'),replace(G,collection_path='/waypoint/'),
                    replace(G,collection_path='/waypoint/../foo/')):
            with self.assertRaises(ValueError):
                SelectedCalDavReader(AuthorizedTransport(bad.binding_id,lambda *x:None),bad)
if __name__=='__main__':unittest.main()
