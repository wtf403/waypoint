"""Fictional contract fixtures; no provider, health DB or account access."""
import json,unittest,uuid
from dataclasses import replace
from datetime import datetime,timezone
from .daily_aggregate_contract import (
    METRICS,SOURCE,PUBLISHER,TrustedAggregateGrant,VerifiedAggregatePublisher,
    InvalidAggregate,validate_upload)
from .sleep_store import VerifiedContext,UPLOAD as SLEEP_UPLOAD

NOW=int(datetime(2042,5,4,10,tzinfo=timezone.utc).timestamp())
CONSENTED=int(datetime(2042,5,1,10,tzinfo=timezone.utc).timestamp())
REVISION="a"*64
DAY="2042-05-02"
ID="11111111-2222-3333-4444-555555555555"

def grant(metric="hrv_rmssd_ms",**changes):
    return replace(TrustedAggregateGrant("fictional-owner","fictional-consent","fictional-producer",REVISION,
        metric,METRICS[metric][0],"UTC",DAY,CONSENTED,CONSENTED+10*86400,True,True),**changes)
def ctx(metric="hrv_rmssd_ms",**changes):
    return replace(VerifiedAggregatePublisher("fictional-owner","fictional-consent","fictional-producer",REVISION,
        "fictional-session",frozenset((METRICS[metric][4],)),PUBLISHER,True,True),**changes)
def wire(metric="hrv_rmssd_ms",value=513,**changes):
    d=dict(schemaVersion=1,requestId=ID,day=DAY,expectedVersion=0,metric=metric,valueTenths=value)
    d.update(changes);return json.dumps(d,separators=(",",":")).encode()
def check(raw,context=None,consent=None,now=NOW,revs=frozenset((REVISION,))):
    return validate_upload(raw,context or ctx(),consent or grant(),now=now,approved_revisions=revs)

class AggregateContractTests(unittest.TestCase):
    def test_single_metric_exact_units_and_method(self):
        for metric,value in (("recovery_score",723),("strain_effort",413),("hrv_rmssd_ms",513)):
            out=check(wire(metric,value),ctx(metric),grant(metric))
            self.assertEqual((out.metric,out.value_tenths,out.source,out.method,out.unit),
                             (metric,value,SOURCE,METRICS[metric][0],METRICS[metric][1]))
            self.assertEqual(out.day,DAY);self.assertEqual(out.request_id,ID)
            self.assertFalse(hasattr(out,"owner_ref"));self.assertFalse(hasattr(out,"sample"))
    def test_old_widget_sleep_and_read_scope_cannot_publish(self):
        wrong=[frozenset(("widget.stats.read",)),frozenset((SLEEP_UPLOAD,)),frozenset((METRICS["hrv_rmssd_ms"][5],)),frozenset((METRICS["hrv_rmssd_ms"][4],"offline_access"))]
        for scopes in wrong:
            with self.assertRaises(InvalidAggregate):check(wire(),ctx(scopes=scopes))
        with self.assertRaises(InvalidAggregate):check(wire(),VerifiedContext("a","b","c",frozenset((SLEEP_UPLOAD,)),"native-health-publisher",True,True))
    def test_one_metric_scope_and_method_not_cross_authorized(self):
        with self.assertRaises(InvalidAggregate):check(wire("recovery_score",123),ctx(),grant())
        with self.assertRaises(InvalidAggregate):check(wire("strain_effort",123),ctx("strain_effort"),grant("strain_effort",method="banister"))
        with self.assertRaises(InvalidAggregate):check(wire(),ctx(),grant(method="deep-window"))
    def test_owner_consent_producer_revision_isolation(self):
        for c in (ctx(owner_ref="other"),ctx(consent_ref="other"),ctx(producer_ref="other"),ctx(producer_revision="b"*64),ctx(channel="owner-health-control"),ctx(authenticated=False),ctx(request_bound=False)):
            with self.assertRaises(InvalidAggregate):check(wire(),c)
        with self.assertRaises(InvalidAggregate):check(wire(),revs=frozenset(("b"*64,)))
    def test_explicit_opt_in_and_expiry(self):
        for g in (grant(explicitly_selected=False),grant(enabled=False),grant(expires_at=NOW),grant(expires_at=CONSENTED+31*86400),grant(consented_at=NOW+1)):
            with self.assertRaises(InvalidAggregate):check(wire(),consent=g)
    def test_payload_exact_no_raw_or_other_metrics(self):
        for extra in ({"rawSamples":[1]},{"hrv":99},{"ownerRef":"other"},{"method":"x"},{"unit":"bpm"},{"coverage":True}):
            with self.assertRaises(InvalidAggregate):check(wire(**extra))
        for raw in (b"{}",b"[]",b'{"metric":"hrv_rmssd_ms","metric":"strain_effort"}',b"{" + b" " * 513,b'{"valueTenths":NaN}',b"\xff"):
            with self.assertRaises(InvalidAggregate):check(raw)
    def test_value_bounds_zero_and_exact_integer(self):
        for metric in ("recovery_score","strain_effort"):
            self.assertEqual(check(wire(metric,0),ctx(metric),grant(metric)).value_tenths,0)
            self.assertEqual(check(wire(metric,1000),ctx(metric),grant(metric)).value_tenths,1000)
            for bad in (-1,1001,None,True,33.3,"33"):
                with self.assertRaises(InvalidAggregate):check(wire(metric,bad),ctx(metric),grant(metric))
        for bad in (0,-1,20001,None,True,3.5):
            with self.assertRaises(InvalidAggregate):check(wire(value=bad))
    def test_closed_date_and_consent_first_day(self):
        for day in ("2042-05-01","2042-05-04","2042-05-05","2042-02-30","2042-5-2","2042-04-01"):
            with self.assertRaises(InvalidAggregate):check(wire(day=day))
        with self.assertRaises(InvalidAggregate):check(wire(),consent=grant(first_day="2042-05-01"))
        with self.assertRaises(InvalidAggregate):check(wire(),consent=grant(time_zone="not/a/zone"))
    def test_dst_window_not_full_86400(self):
        consented=int(datetime(2024,3,9,12,tzinfo=timezone.utc).timestamp());now=int(datetime(2024,3,12,12,tzinfo=timezone.utc).timestamp())
        g=grant(time_zone="America/New_York",consented_at=consented,expires_at=consented+10*86400,first_day="2024-03-10")
        with self.assertRaises(InvalidAggregate):check(wire(day="2024-03-10"),consent=g,now=now)
    def test_request_id_version_strict(self):
        for version in (False,-1,9_007_199_254_740_990,1.0):
            with self.assertRaises(InvalidAggregate):check(wire(expectedVersion=version))
        for rid in ("other",ID.upper(),"../path"):
            if rid==ID:continue
            with self.assertRaises(InvalidAggregate):check(wire(requestId=rid))
    def test_schema_bool_not_integer(self):
        with self.assertRaises(InvalidAggregate):check(wire(schemaVersion=True))

if __name__=="__main__":unittest.main()
