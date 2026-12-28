"""Pure synthetic native inbox -> Today device lane; no actual event access."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json
import unittest
from snapshot_contract import DeviceCalendarGrant,CONSENT,SCOPE
from today_inbox import TodayInbox,Enrollment,VerifiedContext,AUDIENCE,READ
from device_events import read_device_events,COVERAGE
from agenda import project_today
import test_today_inbox as fixture_helpers
from test_today_inbox import NOW,ZONE,row,wire

class DeviceEventTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture_helpers.InboxTests(methodName="test_exact_accepted_snapshot_coverage_and_minimal_public_ack")
        self.fixture.setUp()
    def result(self,context=None,zone=ZONE):
        return read_device_events(inbox=self.fixture.inbox,context=context or self.fixture.read,
                                  now=self.fixture.now,time_zone=zone)
    def test_private_rows_and_count_summary_distinct_coverage(self):
        self.fixture.accept()
        summary,private=self.result()
        self.assertEqual(summary,{"source":"eventkit-device-calendar-v1","status":"ready",
                                 "coverage":COVERAGE,"eventCount":3,"displayCount":3,"truncated":False})
        self.assertEqual(private["coverage"],COVERAGE)
        self.assertEqual(private["items"][0]["firstDay"],"2027-03-13")
        self.assertEqual(private["items"][0]["lastDay"],"2027-03-14")
        self.assertNotIn("Fictional event",json.dumps(summary))
        self.assertNotIn("event-",json.dumps(summary))
        # Independent existing Today projection retains Reminders availability
        # and original Calendar wire unchanged; explicit composition substitutes
        # only the approved selected-device event lane.
        agenda=project_today(time_zone=ZONE,now=NOW)
        reminders=agenda["reminders"]
        agenda["events"]=private
        self.assertEqual(agenda["reminders"],reminders)
        self.assertNotEqual(private["coverage"],"selected-calendar-window")
    def test_wrong_actor_scope_and_zone_never_leak(self):
        self.fixture.accept()
        for ctx in (replace(self.fixture.read,owner_ref="fictional-other"),
                    replace(self.fixture.read,app_only=False),
                    replace(self.fixture.read,scopes=frozenset({"waypoint.mcp.read"})),
                    replace(self.fixture.read,scopes=frozenset({READ,SCOPE})),
                    replace(self.fixture.read,request_bound=False)):
            summary,private=self.result(ctx)
            self.assertEqual(private["status"],"unavailable")
            self.assertNotIn("eventCount",summary)
        self.assertEqual(self.result(zone="Europe/Moscow")[1]["status"],"unavailable")
    def test_empty_vs_disconnected_and_revocation(self):
        self.assertEqual(self.result()[1]["status"],"unavailable")
        self.fixture.accept(wire())
        summary,private=self.result()
        self.assertEqual(summary["eventCount"],0)
        self.assertEqual(private["items"],[])
        self.assertEqual(private["coverage"],COVERAGE)
        self.fixture.enrollment=None
        self.assertEqual(self.result()[1]["status"],"unavailable")
    def test_truncate_without_fake_total_and_bound_context_expiry(self):
        self.fixture.accept(wire(*[row(i,"2027-03-14T17:00:00.000Z","2027-03-14T18:00:00.000Z") for i in range(1,32)]))
        ctx=replace(self.fixture.read,expires_at=int(NOW.timestamp())+30)
        summary,private=self.result(ctx)
        self.assertEqual(summary["eventCount"],31)
        self.assertEqual(len(private["items"]),30)
        self.assertTrue(private["truncated"])
        self.assertLessEqual(private["expiresInMs"],30000)
    def test_stale_no_new_upload_or_read(self):
        self.fixture.accept()
        self.fixture.now=NOW+timedelta(seconds=301)
        self.fixture.refresh_context()
        summary,private=self.result()
        self.assertEqual(private,{"status":"stale"})
        self.assertNotIn("eventCount",summary)
    def test_exact_swift_today_export_into_actual_inbox(self):
        p=Path(__file__).resolve().parent.parent/"eventkit/fixture-today-wire.json"
        raw=p.read_bytes();value=json.loads(raw)
        instant=datetime.fromisoformat(value["observedAt"].replace("Z","+00:00"))
        grant=DeviceCalendarGrant(CONSENT,"fictional-owner",value["bindingID"],tuple(value["calendarAliases"]),value["timeZone"])
        enrollment=Enrollment(grant,"fictional-revision","fictional-device",int(instant.timestamp())+600,True)
        upload=VerifiedContext(grant.owner_ref,"fictional-native",grant.binding_id,enrollment.revision,enrollment.device_ref,AUDIENCE,frozenset({SCOPE}),int(instant.timestamp())+120,"native",True,True,True,False)
        read=VerifiedContext(grant.owner_ref,"fictional-app",grant.binding_id,enrollment.revision,None,AUDIENCE,frozenset({READ}),int(instant.timestamp())+120,"app",True,True,True,True)
        inbox=TodayInbox(enabled=True,enrollment_lookup=lambda:enrollment,clock=lambda:instant)
        challenge=inbox.challenge(context=upload)
        self.assertEqual(challenge["day"],value["day"])
        self.assertEqual(inbox.upload(context=upload,challenge=challenge["challenge"],raw=raw)["status"],"accepted")
        summary,private=read_device_events(inbox=inbox,context=read,now=instant,time_zone=value["timeZone"])
        self.assertEqual(summary["eventCount"],2)
        self.assertEqual(private["coverage"],COVERAGE)
        self.assertTrue(private["items"][0]["allDay"])
        for secret in (grant.owner_ref,enrollment.device_ref,*grant.calendar_aliases):
            self.assertNotIn(secret,json.dumps((summary,private)))
if __name__=="__main__":unittest.main()
