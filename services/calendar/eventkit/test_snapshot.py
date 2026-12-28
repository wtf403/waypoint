"""Fictional Swift fixture wire and adversarial schema validation only."""
import copy,json,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from dataclasses import replace
from snapshot_contract import *

FIXTURE=Path(__file__).with_name('fixture-wire.json')
BASE=json.loads(FIXTURE.read_bytes())
NOW=datetime.fromisoformat(BASE['observedAt'].replace('Z','+00:00'))
G=DeviceCalendarGrant(CONSENT,'fictional-owner',BASE['bindingID'],tuple(BASE['calendarAliases']),BASE['timeZone'])
C=VerifiedNativeCalendarContext('fictional-owner',frozenset({SCOPE}),True)
def check(value=BASE,g=G,c=C,now=NOW):
    return validate_snapshot(json.dumps(value).encode(),g,c,now)

class TestContract(unittest.TestCase):
    def test_exact_swift_cross_language_wire(self):
        result=check()
        self.assertEqual(result['status'],'validated-device-snapshot')
        self.assertEqual(result['coverage'],'selected-device-query-only')
        self.assertEqual(len(result['events']),3)
        self.assertNotIn('bindingID',result);self.assertNotIn('calendarAliases',result)
    def test_no_false_cloud_empty(self):
        result=check({**BASE,'events':[]})
        self.assertEqual(result['coverage'],'selected-device-query-only')
        self.assertEqual(result['status'],'validated-device-snapshot')
        self.assertEqual(result['events'],[])
    def test_scope_and_context_separate(self):
        for g,c in [(replace(G,owner_ref='other'),C),(G,replace(C,scopes=frozenset())),
                    (G,replace(C,request_bound=False)),(replace(G,consent='reminders'),C),
                    (replace(G,binding_id='2'*32),C),(replace(G,calendar_aliases=('cal-'+'a'*64,)),C)]:
            self.assertEqual(check(g=g,c=c),UNAVAILABLE)
    def test_freshness_and_day(self):
        for now in (NOW+timedelta(seconds=301),NOW-timedelta(seconds=61),NOW+timedelta(days=1)):
            self.assertEqual(check(now=now),UNAVAILABLE)
        self.assertEqual(check({**BASE,'day':'2027-03-14'}),UNAVAILABLE)
    def test_extra_and_wrong_fields(self):
        for variant in ({**BASE,'calendarIds':['raw-private']},{**BASE,'coverage':'full-cloud'},
                        {**BASE,'timeZone':'UTC'},{**BASE,'schemaVersion':True},{**BASE,'calendarAliases':[]},
                        {**BASE,'events':[dict(BASE['events'][0],notes='fictional secret')]}):
            self.assertEqual(check(variant),UNAVAILABLE)
    def test_duplicate_and_outside_bounds(self):
        for rows in ([BASE['events'][0]]*2,[BASE['events'][0]]*101,
                     [dict(BASE['events'][0],calendarAlias='cal-'+'a'*64)],
                     [dict(BASE['events'][0],start='2027-03-20',end='2027-03-21')],
                     [dict(BASE['events'][1],start='2027-03-20T04:00:00.000Z',end='2027-03-20T04:00:00.000Z')],
                     [dict(BASE['events'][0],title='bad\ntext')],
                     [dict(BASE['events'][1],start='bad')]):
            self.assertEqual(check({**BASE,'events':rows}),UNAVAILABLE)
    def test_duplicate_json_member_and_oversized_wire(self):
        self.assertEqual(validate_snapshot(b'{"schemaVersion":1,"schemaVersion":1}',G,C,NOW),UNAVAILABLE)
        self.assertEqual(validate_snapshot(b' '*262145,G,C,NOW),UNAVAILABLE)

if __name__=='__main__':unittest.main()
