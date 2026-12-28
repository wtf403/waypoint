from dataclasses import replace
from datetime import timedelta
import copy,json,unittest
from test_composition import Fixture, APP, SELECTED
from test_calcom import NOW,success
from today_calcom import AuthorizedBoard,project_calcom_today

class TodayCalcomTest(unittest.TestCase):
    def setUp(self):
        self.f=Fixture(); s,b=self.f.read()
        self.o=AuthorizedBoard(SELECTED,NOW,NOW+timedelta(milliseconds=50),s,b)
        self.now=NOW+timedelta(seconds=1)
        self.calls=copy.deepcopy(self.f.provider.calls)
    def project(self,**kw):
        args=dict(time_zone=SELECTED.provider.zone,now=self.now,current_grant=SELECTED,
                  verified_context=APP,observation=self.o,enabled=True)
        args.update(kw);v=project_calcom_today(**args)
        self.assertEqual(self.f.provider.calls,self.calls)
        return v
    def test_exact_existing_board_separate_lanes_no_extra_call(self):
        p=self.project()
        self.assertEqual(p["calendarEvents"],"not-provided")
        self.assertNotIn("events",p)
        self.assertEqual(p["busy"]["coverage"],"selected-busy-intervals-only")
        self.assertEqual(p["bookings"]["coverage"],"account-host-bookings-partial")
        self.assertEqual(len(p["busy"]["items"]),2)
        self.assertEqual(p["busy"]["items"][1]["end"],"2030-04-15T22:00:00.000Z")
        self.assertEqual(len(p["bookings"]["items"]),4)
        self.assertEqual({x["title"] for x in p["bookings"]["items"]},{"Cal.com booking"})
        self.assertIn("pending",{x["status"] for x in p["bookings"]["items"]})
        self.assertNotIn("private@example.invalid",json.dumps(p))
        self.assertNotIn("scheduleWindows",p)
        self.assertEqual(len(self.calls),5)
    def test_default_denied_and_wrong_identity(self):
        for kw in ({"enabled":False},{"verified_context":replace(APP,app_only=False)},
                    {"current_grant":replace(SELECTED,calendar_selection=((88,"other"),))},
                    {"verified_context":replace(APP,scopes=frozenset({"waypoint.calcom.read","other"}))}):
            self.assertEqual(self.project(**kw)["busy"]["status"],"unavailable")
    def test_stale_and_conservative_ttl(self):
        p=self.project();self.assertLess(p["bookings"]["expiresInMs"],299000)
        self.assertEqual(self.project(now=NOW+timedelta(seconds=300))["bookings"]["status"],"stale")
        self.assertEqual(self.project(now=NOW+timedelta(days=1))["bookings"]["status"],"unavailable")
    def test_bookings_are_always_partial_not_empty_calendar(self):
        b=copy.deepcopy(self.o.private_board);b["bookings"]=[]
        o=replace(self.o,private_board=b)
        p=self.project(observation=o)
        self.assertEqual(p["bookings"]["items"],[])
        self.assertEqual(p["bookings"]["coverage"],"account-host-bookings-partial")
        b["coverage"]["bookings"]="complete"
        self.assertEqual(self.project(observation=o)["bookings"]["status"],"unavailable")
    def test_busy_no_titles_source_or_calendar_attribution(self):
        b=copy.deepcopy(self.o.private_board);b["busy"][0]["title"]="Not an event"
        p=self.project(observation=replace(self.o,private_board=b))
        self.assertEqual(p["busy"]["status"],"unavailable")
        self.assertEqual(p["bookings"]["status"],"ready")
    def test_bookings_title_grant_not_inherited(self):
        b=copy.deepcopy(self.o.private_board);b["bookings"][0]["title"]="Fictional private"
        p=self.project(observation=replace(self.o,private_board=b))
        self.assertEqual(p["bookings"]["status"],"unavailable")
    def test_provider_failure_and_partial_busy_preserved(self):
        b=copy.deepcopy(self.o.private_board);b["coverage"]["bookings"]="unavailable";b["bookings"]=[]
        b["coverage"]["busy"]="partial"
        p=self.project(observation=replace(self.o,private_board=b))
        self.assertEqual(p["bookings"]["status"],"unavailable")
        self.assertEqual(p["busy"]["coverage"],"selected-busy-intervals-partial")
    def test_invalid_selection_counts_and_time_scope(self):
        for mutate in (lambda b:b["calendars"].append(b["calendars"][0]),
                       lambda b:b["range"].update(toDateExclusive="2030-04-23"),
                       lambda b:b.update(fetchedAt="2030-04-15T08:00:00.000Z")):
            b=copy.deepcopy(self.o.private_board);mutate(b)
            self.assertEqual(self.project(observation=replace(self.o,private_board=b))["busy"]["status"],"unavailable")
if __name__=="__main__":unittest.main()
