"""Fictional provider recent namespace/consent/metadata/point projection."""
from dataclasses import replace
from datetime import datetime,timezone,timedelta
import json,unittest
from memory.recent.provider_recent import (
    SCOPE,VerifiedNamespace,prepare_namespace_consent,RecentConsent,VerifiedRecentRequest,
    RecentMetadata,ProviderRecentPreview,RecentUnavailable,time_string,
)
from memory.recent.app_recent import OptionalRecentBinding,envelope

NOW=int(datetime(2026,1,10,12,tzinfo=timezone.utc).timestamp())
ACC="fictional-account";SESSION="fictional-session";CONSENT="fictional-consent"
OWNER="fictional-owner";STORE="fictional-store"
IDS=tuple(f"00000000-0000-4000-8000-{i:012d}" for i in range(1,8))

class TestRecent(unittest.TestCase):
    def setUp(self):
        self.now=NOW;self.mono=0
        self.request=VerifiedRecentRequest(ACC,SESSION,CONSENT,SCOPE,NOW-1,NOW+20)
        self.grant=RecentConsent(ACC,SESSION,CONSENT,OWNER,STORE,SCOPE,30,5,True,NOW-3,NOW+60)
        self.candidates=[RecentMetadata(mid,OWNER,time_string(datetime.fromtimestamp(NOW-(n+1)*86400,timezone.utc)),None)
                         for n,mid in enumerate(IDS[:5])]
        self.records={r.id:{"id":r.id,"user_id":r.owner,"created_at":r.created_at,
                            "memory":f"Fictional recent note {n+1}","expiration_date":None}
                      for n,r in enumerate(self.candidates)}
        self.metadata_calls=[];self.points=[];self.after_read=lambda:None
        self.provider=ProviderRecentPreview(lambda q:self.grant,self.meta,self.point,enabled=True,
                                          clock=lambda:self.now,monotonic=lambda:self.mono)
        self.app=OptionalRecentBinding(self.provider.recent,lambda:self.request,enabled=True,clock=lambda:self.now)
    def meta(self,grant,observed):
        self.metadata_calls.append((grant.mem0_owner,grant.window_days,grant.max_rows,observed))
        return self.candidates
    def point(self,mid):
        self.points.append(mid);self.after_read();return self.records.get(mid)
    def wire(self,out):return out.model_dump(mode="json",by_alias=True,exclude_none=True)
    def denied(self):
        out=self.wire(self.app.recent())
        self.assertEqual(out["content"],[])
        self.assertEqual(out["structuredContent"],{"status":"unavailable","count":0})
        self.assertNotIn("_meta",out)
    def test_review_offer_no_ids_or_grant(self):
        ns=VerifiedNamespace(ACC,SESSION,OWNER,STORE,True)
        offer=prepare_namespace_consent(ns,30)
        summary=offer.summary()
        self.assertEqual(summary["maxRows"],5);self.assertEqual(summary["windowDays"],30)
        self.assertTrue(summary["requiresExplicitApproval"])
        self.assertNotIn(OWNER,json.dumps(summary));self.assertNotIn(ACC,json.dumps(summary))
        self.assertNotIn("selected_ids",summary);self.assertEqual(self.metadata_calls,[])
        with self.assertRaises(RecentUnavailable):prepare_namespace_consent(replace(ns,verified=False),30)
        with self.assertRaises(RecentUnavailable):prepare_namespace_consent(ns,365)
    def test_default_off_separate_scope_and_recent_selection_consent(self):
        self.assertEqual(ProviderRecentPreview().recent(self.request),{"status":"unavailable"})
        self.assertEqual(OptionalRecentBinding().recent().structured_content,{"status":"unavailable","count":0})
        for bad in (None,replace(self.request,scope="memory.preview_selected"),
                    replace(self.request,account_ref="other"),
                    replace(self.request,session_ref="other"),
                    replace(self.request,expires_at=NOW)):
            self.request=bad;self.denied()
        self.request=VerifiedRecentRequest(ACC,SESSION,CONSENT,SCOPE,NOW-1,NOW+20)
        old=self.grant
        for bad in (None,replace(old,preview_approved=False),
                    replace(old,scope="memory.metadata_selected"),
                    replace(old,max_rows=6),replace(old,window_days=365),
                    replace(old,consent_ref="other"),replace(old,expires_at=NOW+1)):
            self.grant=bad;self.denied()
        self.assertEqual(self.metadata_calls,[]);self.assertEqual(self.points,[])
    def test_one_bounded_metadata_query_then_exact_selected_point_reads_app_only(self):
        out=self.wire(self.app.recent())
        self.assertEqual(out["structuredContent"],{"status":"ready","count":5})
        self.assertEqual(out["content"],[])
        private=out["_meta"]
        self.assertEqual(private["coverage"],"selected-owner-namespace-eligible-dated-window")
        self.assertEqual(private["windowDays"],30);self.assertEqual(len(private["memoryRecentRowsV1"]),5)
        self.assertEqual(self.metadata_calls,[(OWNER,30,5,NOW)])
        self.assertEqual(self.points,list(IDS[:5]))
        public=json.dumps({k:v for k,v in out.items() if k!="_meta"})
        self.assertNotIn("Fictional recent",public);self.assertNotIn(OWNER,public);self.assertNotIn(IDS[0],public)
        self.assertNotIn(self.candidates[0].created_at,public)
    def test_empty_eligible_window_not_empty_account(self):
        self.candidates=[]
        out=self.wire(self.app.recent())
        self.assertEqual(out["structuredContent"],{"status":"ready","count":0})
        self.assertEqual(out["_meta"]["coverage"],"selected-owner-namespace-eligible-dated-window")
        self.assertEqual(self.points,[])
    def test_bad_metadata_never_point_reads(self):
        original=self.candidates
        for rows in (original+original[:1],original[::-1],original[:1]+original[:1],
                     [replace(original[0],owner="foreign")],
                     [replace(original[0],created_at="bad")],
                     [replace(original[0],created_at="2020-01-01T00:00:00Z")],
                     [replace(original[0],expiration_date="2026-01-09")]):
            self.candidates=rows;self.denied()
        self.assertEqual(self.points,[])
    def test_cross_owner_or_changed_point_date_discard_everything(self):
        self.records[IDS[1]]["user_id"]="foreign"
        self.denied()
        self.assertEqual(self.points,list(IDS[:2]))
        self.setUp();self.records[IDS[0]]["created_at"]="2026-01-01T00:00:00Z"
        self.denied();self.assertEqual(self.points,[IDS[0]])
    def test_revoke_expire_or_timeout_discards_partial(self):
        self.after_read=lambda:setattr(self,"grant",None)
        self.denied();self.assertEqual(self.points,[IDS[0]])
        self.setUp();self.after_read=lambda:setattr(self,"mono",6)
        self.denied();self.assertEqual(self.points,[IDS[0]])
        self.setUp();self.after_read=lambda:setattr(self,"now",NOW+21)
        self.denied();self.assertEqual(self.points,[IDS[0]])
    def test_app_envelope_refuses_extra_fields_and_stale_provider(self):
        result=self.provider.recent(self.request)
        self.assertEqual(envelope(dict(result,raw="fictional")).structured_content,{"status":"unavailable","count":0})
        app=OptionalRecentBinding(lambda _:dict(result,observedAt="2026-01-01T00:00:00Z"),lambda:self.request,enabled=True,clock=lambda:self.now)
        self.assertEqual(app.recent().structured_content,{"status":"unavailable","count":0})

if __name__=="__main__":unittest.main()
