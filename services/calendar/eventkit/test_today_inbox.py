"""Fictional independently selected Today device inbox; no account/provider."""
import json
import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone

from snapshot_contract import DeviceCalendarGrant,CONSENT,SCOPE,MAX_BYTES
from today_inbox import TodayInbox,Enrollment,VerifiedContext,READ,AUDIENCE

ZONE="America/New_York"
NOW=datetime(2027,3,14,6,30,tzinfo=timezone.utc) # DST transition day
DAY="2027-03-14"
CAL="cal-"+"a"*64
FOREIGN="cal-"+"b"*64
GRANT=DeviceCalendarGrant(CONSENT,"fictional-owner","1"*32,(CAL,),ZONE)

def row(n,start,end,all_day=False,calendar=CAL):
    return {"calendarAlias":calendar,"eventAlias":"event-"+format(n,"064x"),
            "title":"Fictional event "+str(n),"allDay":all_day,"start":start,"end":end}

def wire(*rows,observed="2027-03-14T06:30:00.000Z",day=DAY,aliases=None):
    return json.dumps({"bindingID":GRANT.binding_id,"calendarAliases":list(aliases or GRANT.calendar_aliases),
        "coverage":"selected-device-query-only","day":day,"events":list(rows),"observedAt":observed,
        "schemaVersion":1,"source":"eventkit-device-calendar-v1","timeZone":ZONE}).encode()

ROWS=[row(1,"2027-03-13","2027-03-15",True),
      row(2,"2027-03-14T06:45:00.000Z","2027-03-14T07:30:00.000Z"),
      row(3,"2027-03-14T11:00:00.000Z","2027-03-14T11:00:00.000Z")]

class InboxTests(unittest.TestCase):
    def setUp(self):
        self.now=NOW
        self.enrollment=Enrollment(GRANT,"fictional-revision","fictional-device",int(NOW.timestamp())+7200,True)
        self.upload=VerifiedContext(GRANT.owner_ref,"fictional-native-session",GRANT.binding_id,
            self.enrollment.revision,self.enrollment.device_ref,AUDIENCE,frozenset({SCOPE}),
            int(NOW.timestamp())+300,"native",True,True,True,False)
        self.read=VerifiedContext(GRANT.owner_ref,"fictional-app-session",GRANT.binding_id,
            self.enrollment.revision,None,AUDIENCE,frozenset({READ}),
            int(NOW.timestamp())+300,"app",True,True,True,True)
        self.lookups=0
        def lookup():
            self.lookups+=1
            return self.enrollment
        self.inbox=TodayInbox(enabled=True,enrollment_lookup=lookup,clock=lambda:self.now)
    def create(self,context=None):
        return self.inbox.challenge(context=context or self.upload)["challenge"]
    def accept(self,raw=None,challenge=None,context=None):
        if raw is None:raw=wire(*ROWS)
        return self.inbox.upload(context=context or self.upload,challenge=challenge or self.create(),raw=raw)
    def fetch(self,context=None):
        return self.inbox.read(context=context or self.read)
    def refresh_context(self):
        expires=int(self.now.timestamp())+240
        self.upload=replace(self.upload,expires_at=expires)
        self.read=replace(self.read,expires_at=expires)
    def test_disabled_no_lookup_or_data(self):
        d=TodayInbox(enrollment_lookup=lambda:self.fail("disabled lookup executed"))
        self.assertEqual(d.challenge(context=self.upload)["status"],"unavailable")
        self.assertEqual(d.upload(context=self.upload,challenge="a"*43,raw=wire(*ROWS))["status"],"unavailable")
        self.assertEqual(d.read(context=self.read)["status"],"unavailable")
        self.assertEqual(self.lookups,0)
    def test_widget_scope_general_mcp_or_wrong_owner_device_never_authorized(self):
        for ctx in (replace(self.upload,scopes=frozenset({"widget.stats.read"})),
                    replace(self.upload,scopes=frozenset({SCOPE,READ})),
                    replace(self.upload,owner_ref="fictional-foreign"),
                    replace(self.upload,device_ref="fictional-other-device"),
                    replace(self.upload,revision="old-revision"),
                    replace(self.upload,request_bound=False),
                    replace(self.upload,explicit_action=False),
                    replace(self.upload,audience="wrong"),
                    replace(self.upload,expires_at=int(NOW.timestamp()))):
            self.assertEqual(self.inbox.challenge(context=ctx)["reason"],"not-authorized")
        self.assertEqual(self.inbox.read(context=replace(self.read,scopes=frozenset({"waypoint.mcp.read"})))["reason"],"not-authorized")
        self.assertEqual(self.inbox.read(context=replace(self.read,app_only=False))["reason"],"not-authorized")
        self.assertEqual(self.inbox.read(context=replace(self.read,explicit_action=False))["reason"],"not-authorized")
    def test_exact_accepted_snapshot_coverage_and_minimal_public_ack(self):
        result=self.accept()
        self.assertEqual(result,{"status":"accepted","coverage":"selected-device-query-only","storedInMemory":True})
        value=self.fetch()
        self.assertEqual(value["day"],DAY);self.assertEqual(value["coverage"],"selected-device-query-only")
        self.assertEqual(value["expiresInMs"],300000)
        self.assertEqual(len(value["events"]),3)
        raw=json.dumps(value)
        for hidden in (CAL,GRANT.owner_ref,self.enrollment.device_ref,self.enrollment.revision,self.upload.session_ref):
            self.assertNotIn(hidden,raw)
        self.assertEqual(set(value["events"][0]),{"key","title","allDay","start","end"})
        value["events"][0]["title"]="mutated fake local copy"
        self.assertEqual(self.fetch()["events"][0]["title"],"Fictional event 1")
    def test_today_intersection_same_day_exclusive_end_and_no_future_rows(self):
        self.assertEqual(self.accept(wire(row(1,"2027-03-15","2027-03-16",True)))["reason"],"snapshot-outside-today")
        self.assertEqual(self.accept(wire(row(1,"2027-03-15T04:00:00.000Z","2027-03-15T04:00:00.000Z")))["reason"],"snapshot-outside-today")
        # Event ending at the next midnight belongs to current day; prior-day
        # exclusive midnight was already refused by existing snapshot validator.
        r=row(1,"2027-03-14T23:00:00.000Z","2027-03-15T04:00:00.000Z")
        self.assertEqual(self.accept(wire(r))["status"],"accepted")
        self.assertEqual(len(self.fetch()["events"]),1)
        old=row(2,"2027-03-13","2027-03-14",True)
        self.assertEqual(self.accept(wire(old))["status"],"unavailable")
        # No new clock is invented by a client; home day differs from UTC
        # after local evening, same owner IANA zone retained.
    def test_challenge_one_use_invalid_payload_consumes_exact_token(self):
        token=self.create()
        e=self.inbox.upload(context=self.upload,challenge=token,raw=b"not json")
        self.assertEqual(e["reason"],"snapshot-unavailable")
        self.assertEqual(self.inbox.upload(context=self.upload,challenge=token,raw=wire(*ROWS))["reason"],"challenge-required")
        new=self.create();self.assertNotEqual(new,token)
        self.assertEqual(self.inbox.upload(context=self.upload,challenge=new,raw=wire(*ROWS))["status"],"accepted")
        self.assertEqual(self.inbox.upload(context=self.upload,challenge=new,raw=wire(*ROWS))["reason"],"challenge-required")
    def test_wrong_actor_does_not_consume_pending_or_read_rows(self):
        token=self.create()
        wrong=replace(self.upload,session_ref="different-native-session")
        self.assertEqual(self.inbox.upload(context=wrong,challenge=token,raw=wire(*ROWS))["reason"],"challenge-required")
        self.assertEqual(self.inbox.upload(context=self.upload,challenge="a"*43,raw=wire(*ROWS))["reason"],"challenge-required")
        self.assertEqual(self.inbox.challenge(context=self.upload)["reason"],"upload-pending")
        self.assertEqual(self.inbox.upload(context=self.upload,challenge=token,raw=wire(*ROWS))["status"],"accepted")
        self.assertEqual(self.fetch(replace(self.read,owner_ref="foreign"))["status"],"unavailable")
        self.assertEqual(self.fetch()["status"],"ready")
    def test_pending_expiry_and_no_automatic_retry(self):
        token=self.create()
        self.now+=timedelta(seconds=121)
        self.refresh_context()
        self.assertEqual(self.inbox.upload(context=self.upload,challenge=token,raw=wire(*ROWS))["reason"],"challenge-required")
        self.assertNotEqual(self.create(),token)
    def test_rotation_or_revoke_clears_old_snapshot_and_challenge(self):
        self.assertEqual(self.accept()["status"],"accepted")
        token=self.create()
        self.enrollment=replace(self.enrollment,revision="new-revision")
        self.assertEqual(self.fetch()["status"],"unavailable")
        self.assertEqual(self.inbox.upload(context=self.upload,challenge=token,raw=wire(*ROWS))["status"],"unavailable")
        self.read=replace(self.read,revision="new-revision")
        self.assertEqual(self.fetch()["reason"],"device-snapshot-missing")
        self.enrollment=None
        self.assertEqual(self.fetch()["reason"],"not-authorized")
    def test_expiry_day_rollover_and_local_purge_no_stale_data(self):
        self.assertEqual(self.accept()["status"],"accepted")
        self.now+=timedelta(seconds=301)
        self.refresh_context()
        self.inbox.expire()
        self.assertEqual(self.fetch(),{"status":"stale","source":"eventkit-device-calendar-v1","coverage":"selected-device-query-only"})
        self.assertIsNone(self.inbox._snapshot)
        self.now=NOW;self.refresh_context();self.assertEqual(self.accept()["status"],"accepted")
        self.now+=timedelta(days=1)
        self.enrollment=replace(self.enrollment,expires_at=int(self.now.timestamp())+1000)
        self.refresh_context()
        self.assertEqual(self.fetch()["status"],"unavailable")
        self.assertIsNone(self.inbox._snapshot)
    def test_future_clock_skew_never_extends_read_window(self):
        raw=wire(*ROWS,observed="2027-03-14T06:30:45.000Z")
        self.assertEqual(self.accept(raw)["status"],"accepted")
        self.assertEqual(self.fetch()["expiresInMs"],300000)
        self.now+=timedelta(milliseconds=2000)
        self.assertEqual(self.fetch()["expiresInMs"],298000)
    def test_foreign_alias_duplicate_oversize_and_bad_context_no_false_empty(self):
        for raw in (wire(row(1,"2027-03-14","2027-03-15",True,calendar=FOREIGN)),
                    wire(ROWS[0],ROWS[0]),b"x"*(MAX_BYTES+1)):
            self.assertEqual(self.accept(raw)["status"],"unavailable")
            self.assertEqual(self.fetch()["reason"],"device-snapshot-missing")
        self.assertEqual(self.accept(wire())["status"],"accepted")
        ready=self.fetch();self.assertEqual(ready["events"],[])
        self.assertEqual(ready["coverage"],"selected-device-query-only")
    def test_grant_changed_during_snapshot_check_discards(self):
        token=self.create()
        lookup_count=0
        def moving():
            nonlocal lookup_count
            lookup_count+=1
            if lookup_count>1:return replace(self.enrollment,revision="rotated-while-reading")
            return self.enrollment
        self.inbox._lookup=moving   # trusted fixture injection, never a request input
        self.assertEqual(self.inbox.upload(context=self.upload,challenge=token,raw=wire(*ROWS))["status"],"unavailable")
        self.assertIsNone(self.inbox._snapshot)

if __name__=="__main__":unittest.main()
