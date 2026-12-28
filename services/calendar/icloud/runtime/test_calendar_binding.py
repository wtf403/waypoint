"""Synthetic official connector contract tests. No calendars or auth accessed."""
import asyncio
import copy
import json
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from calendar_binding import (AuthorizedCalendarSearch, CalendarGrant, CONSENT, PROVIDER,
                              SelectedCalendarReader, grant_valid, project_calendar)

GRANT = CalendarGrant(CONSENT, '1' * 32, ('fictional-selected-A', 'fictional-selected-B'), 'America/New_York')
DAY = date(2026, 3, 8)
START = datetime(2026, 3, 8, 15, tzinfo=timezone.utc)
UNAVAILABLE = {'status': 'unavailable', 'view': 'calendar'}


def event(uid='fictional-uid', *, calendar=GRANT.calendar_ids[0], recurring=False, instance_id=None,
          start=None, end=None, title='Fictional practice', status='CONFIRMED'):
    return {'calendar_id': calendar, 'event_id': 'opaque-nonexport-' + uid, 'uid': uid,
            'recurring': recurring, 'instance_id': instance_id, 'start': start or {'date_time':'2026-03-08T03:30:00-04:00'},
            'end': end or {'date_time':'2026-03-08T05:00:00-04:00'}, 'title': title, 'status': status,
            'description':'not displayed', 'location':'not displayed', 'attendees':[{'address':'fictional@example.invalid'}],
            'attachments':[{'name':'not displayed'}], 'url':'https://example.invalid/do-not-open'}


def response(*rows, has_more=False):
    return {'events': list(rows), 'has_more': has_more}


class ProjectionTests(unittest.TestCase):
    def test_exact_selected_empty_requires_explicit_complete(self):
        self.assertEqual(project_calendar(response(), GRANT, DAY), {'status':'ready','schemaVersion':1,'view':'calendar',
            'day':'2026-03-08','timeZone':GRANT.time_zone,'data':{'items':[],'truncated':False}})
        for invalid in ({}, {'events':[]}, response(has_more=True), {'events':[],'has_more':False,'incomplete':True}, None):
            self.assertEqual(project_calendar(invalid, GRANT, DAY), UNAVAILABLE)

    def test_all_day_floating_and_dst_timed_mapping_no_metadata(self):
        day_event = event('all-day', start={'date':'2026-03-07'}, end={'date':'2026-03-09'})
        result = project_calendar(response(event(), day_event), GRANT, DAY)
        self.assertEqual(result['status'], 'ready')
        row, timed = result['data']['items']
        self.assertEqual((row['allDay'],row['start'],row['end'],row['startHome'],row['endHome']),
                         (True,'2026-03-07','2026-03-09','2026-03-07','2026-03-09'))
        self.assertEqual((timed['allDay'],timed['start'],timed['end'],timed['startHome']),
                         (False,'2026-03-08T07:30:00Z','2026-03-08T09:00:00Z','2026-03-08T03:30:00-04:00'))
        for r in (row,timed):
            self.assertEqual(set(r),{'id','kind','recurrenceId','key','title','allDay','start','end','startHome','endHome'})
            self.assertEqual(json.loads(r['key']),['event',r['id'],None])
            self.assertTrue(1<=r['id']<(1<<53));self.assertIsNone(r['recurrenceId'])
        text=json.dumps(result)
        for never in ('fictional-selected','fictional-uid','opaque-nonexport','not displayed','example.invalid'):
            self.assertNotIn(never,text)

    def test_recurring_occurrences_stable_on_detached_reschedule(self):
        a=event('series',recurring=True,instance_id='source-instance-1')
        b=event('series',recurring=True,instance_id='source-instance-2',
                start={'date_time':'2026-03-09T13:00:00Z'},end={'date_time':'2026-03-09T14:00:00Z'})
        rows=project_calendar(response(a,b),GRANT,DAY)['data']['items']
        self.assertEqual(rows[0]['id'],rows[1]['id']);self.assertNotEqual(rows[0]['key'],rows[1]['key'])
        self.assertNotEqual(rows[0]['recurrenceId'],rows[1]['recurrenceId'])
        moved=copy.deepcopy(a);moved['start']={'date_time':'2026-03-10T13:00:00Z'};moved['end']={'date_time':'2026-03-10T14:00:00Z'}
        self.assertEqual(project_calendar(response(moved),GRANT,DAY)['data']['items'][0]['key'],rows[0]['key'])
        self.assertEqual(project_calendar(response(a,a),GRANT,DAY),UNAVAILABLE)
        self.assertEqual(project_calendar(response(event(recurring=True)),GRANT,DAY),UNAVAILABLE)

    def test_dst_ambiguous_nonexistent_and_outside_coverage_denied(self):
        for start,end,day in [
            ({'date_time':'2026-03-08T02:30:00','time_zone':GRANT.time_zone},{'date_time':'2026-03-08T04:00:00-04:00'},DAY),
            ({'date_time':'2026-11-01T01:30:00','time_zone':GRANT.time_zone},{'date_time':'2026-11-01T03:00:00-05:00'},date(2026,11,1)),
            ({'date_time':'2026-03-08T03:30:00'},{'date_time':'2026-03-08T04:00:00-04:00'},DAY),
            ({'date_time':'2026-03-08T03:30:00-00:00'},{'date_time':'2026-03-08T04:00:00Z'},DAY),
            ({'date':'2026-03-08'},{'date':'2026-03-08'},DAY),
            ({'date':'2026-03-15'},{'date':'2026-03-17'},DAY),
            ({'date_time':'2026-03-15T04:00:00Z'},{'date_time':'2026-03-15T04:00:00Z'},DAY),
            ({'date_time':'2026-03-07T05:00:00Z'},{'date_time':'2026-03-08T05:00:00Z'},DAY),
            ({'date':'2026-03-08'},{'date_time':'2026-03-09T04:00:00Z'},DAY),
        ]:
            with self.subTest(start=start,end=end):self.assertEqual(project_calendar(response(event(start=start,end=end)),GRANT,day),UNAVAILABLE)
        local=event(start={'date_time':'2026-03-08T03:30:00','time_zone':GRANT.time_zone},end={'date_time':'2026-03-08T04:00:00','time_zone':GRANT.time_zone})
        self.assertEqual(project_calendar(response(local),GRANT,DAY)['data']['items'][0]['start'],'2026-03-08T07:30:00Z')

    def test_exact_scope_invalid_title_status_and_cancelled(self):
        for row in (event(calendar='fictional-unselected'),event(title='bad\nlog'),event(title='x'*257),event(status='UNKNOWN')):
            self.assertEqual(project_calendar(response(row),GRANT,DAY),UNAVAILABLE)
        result=project_calendar(response(event('cancelled',status='CANCELLED'),event('untitled',title=None)),GRANT,DAY)
        self.assertEqual([r['title'] for r in result['data']['items']],['Untitled event'])

    def test_only_complete_source_can_be_display_truncated(self):
        rows=[event(str(i)) for i in range(31)]
        result=project_calendar(response(*rows),GRANT,DAY)
        self.assertEqual(len(result['data']['items']),30);self.assertIs(result['data']['truncated'],True)
        self.assertEqual(project_calendar(response(*rows,has_more=True),GRANT,DAY),UNAVAILABLE)
        self.assertEqual(project_calendar(response(*(event(str(i)) for i in range(101))),GRANT,DAY),UNAVAILABLE)


class ReaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_exact_selected_window_read_and_dst(self):
        calls=[]
        async def fixture(args):calls.append(args);return response(event())
        reader=SelectedCalendarReader(AuthorizedCalendarSearch(PROVIDER,GRANT.binding_id,fixture),GRANT,clock=lambda:START)
        self.assertEqual(calls,[])
        self.assertEqual((await reader.read())['status'],'ready')
        self.assertEqual(calls,[{'calendar_ids':list(GRANT.calendar_ids),'start_time':'2026-03-08T05:00:00Z',
                                 'end_time':'2026-03-15T04:00:00Z','time_zone':GRANT.time_zone,'limit':100}])

    async def test_invalid_grants_wrong_provider_and_binding_denied_before_read(self):
        calls=[]
        async def fixture(args):calls.append(args);return response()
        approved=AuthorizedCalendarSearch(PROVIDER,GRANT.binding_id,fixture)
        for grant in (None,replace(GRANT,consent='private-reminders-compound-read-v1'),replace(GRANT,calendar_ids=()),
                      replace(GRANT,calendar_ids=('duplicate','duplicate')),replace(GRANT,time_zone='Unknown/Zone')):
            self.assertFalse(grant_valid(grant))
            with self.assertRaises(ValueError):SelectedCalendarReader(approved,grant)
        for transport in (None,replace(approved,provider='reminders'),replace(approved,binding_id='2'*32)):
            with self.assertRaises(ValueError):SelectedCalendarReader(transport,GRANT)
        self.assertEqual(calls,[])

    async def test_error_partial_response_clock_drift_and_midnight_are_unavailable(self):
        async def fail(_):raise RuntimeError('fictional private error text')
        async def more(_):return response(event(),has_more=True)
        async def good(_):return response()
        for search in (fail,more):
            reader=SelectedCalendarReader(AuthorizedCalendarSearch(PROVIDER,GRANT.binding_id,search),GRANT,clock=lambda:START)
            self.assertEqual(await reader.read(),UNAVAILABLE)
        for pair in ([START,START+timedelta(seconds=6)],[START,START-timedelta(seconds=1)],
                     [datetime(2026,3,9,3,59,59,tzinfo=timezone.utc),datetime(2026,3,9,4,0,1,tzinfo=timezone.utc)]):
            times=iter(pair)
            reader=SelectedCalendarReader(AuthorizedCalendarSearch(PROVIDER,GRANT.binding_id,good),GRANT,clock=lambda:next(times))
            self.assertEqual(await reader.read(),UNAVAILABLE)


if __name__=='__main__': unittest.main()
