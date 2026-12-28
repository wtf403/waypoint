"""Synthetic provider, in-memory/temp ledger only. No network or actual files."""
from dataclasses import replace
import hashlib,json,sqlite3,tempfile
from pathlib import Path
import unittest
from memory.capture import ingestion as cap
from memory.capture import dated_preview as dated

NOW=1767225600
IDS=tuple(f"00000000-0000-4000-8000-{i:012d}" for i in range(1,4))
OWNER="fictional-provider-owner"
ACCOUNT="fictional-account"
SESSION="fictional-session"
CONSENT="fictional-consent"
REQUEST="fictional-request"
POLICY="fictional-explicit-embedder"


class Fixture:
    def __init__(self,db=None):
        self.now=NOW
        self.draft=cap.prepare_drop("text","Fictional owner-selected note")
        self.proof=cap.VerifiedWriteRequest(ACCOUNT,SESSION,CONSENT,REQUEST,self.draft.digest,
            cap.SCOPE,NOW-1,NOW+20,True)
        self.grant=cap.WriteConsent(ACCOUNT,SESSION,CONSENT,REQUEST,self.draft.digest,OWNER,
            cap.SCOPE,cap.PROCESSING,POLICY,True,NOW-3,NOW+60)
        self.db=db if db is not None else sqlite3.connect(":memory:")
        self.ledger=cap.ReceiptLedger(self.db)
        self.adds=[];self.gets=[];self.records={}
        self.after_add=lambda:None
        self.add_result=None
        self.writer=cap.PinnedMem0DirectWriter(self.add,self.get,processing_ref=POLICY)
        self.route=cap.MemoryCapture(lambda proof:self.grant,self.ledger,self.writer,
                                    enabled=True,clock=lambda:self.now)
    def add(self,messages,**kw):
        self.adds.append((messages,kw))
        self.records[IDS[0]]={"id":IDS[0],"user_id":kw["user_id"],"memory":messages[0]["content"],"metadata":kw["metadata"]}
        self.after_add()
        if self.add_result is not None:return self.add_result
        return {"results":[{"id":IDS[0],"memory":messages[0]["content"],"event":"ADD"}]}
    def get(self,id):
        self.gets.append(id)
        return self.records.get(id)


class CaptureTests(unittest.TestCase):
    def test_bounded_text_file_and_reference_preparation_only(self):
        d=cap.prepare_drop("file",b"Fictional document\n",filename="fixture.md",media_type="text/markdown")
        self.assertEqual(d.kind,"text_file");self.assertEqual(d.text,"Fictional document\n")
        self.assertTrue(cap.valid_draft(d))
        self.assertEqual(d.source_label,"fixture.md")
        link=cap.prepare_drop("link","https://example.org/reference")
        self.assertEqual(link.text,"Link reference (content not fetched): https://example.org/reference")
        self.assertTrue(cap.valid_draft(link))
        self.assertFalse(cap.valid_draft(replace(link,text="Fictional forged content")))
        for kind,payload,kwargs in [
            ("file",b"fiction",{"filename":"../fixture.txt","media_type":"text/plain"}),
            ("file",b"fiction",{"filename":"fixture.pdf","media_type":"application/pdf"}),
            ("file",b"fiction",{"filename":"fixture.txt","media_type":"application/octet-stream"}),
            ("file",b"\xff",{"filename":"fixture.txt","media_type":"text/plain"}),
            ("file",b"a"*2049,{"filename":"fixture.txt","media_type":"text/plain"}),
            ("file","/private/filename",{"filename":"fixture.txt","media_type":"text/plain"}),
            ("text","\u202e hidden",{}),("text","x"*2049,{}),("text","   ",{}),
            ("text","ghp_"+"X"*36,{}),
            ("link","file:///fictional.txt",{}),("link","https://127.0.0.1/a",{}),
            ("link","https://service.local/a",{}),("link","https://example.org/a?token=fixture",{}),
            ("link","https://fixture@example.org/a",{}),("link","https://example.org/a#secret",{}),
            ("link","https://example.org:443/a",{}),
        ]:
            with self.assertRaises(cap.CaptureDenied):cap.prepare_drop(kind,payload,**kwargs)

    def test_disabled_and_separate_explicit_owner_write_consent(self):
        f=Fixture()
        self.assertEqual(cap.MemoryCapture().capture(f.draft,f.proof),{"status":"unavailable","count":0})
        for proof in (None,replace(f.proof,scope="memory.preview_selected"),
                      replace(f.proof,explicit_submit_verified=False),
                      replace(f.proof,session_ref="foreign"),replace(f.proof,account_ref="foreign"),
                      replace(f.proof,digest="a"*64),replace(f.proof,expires_at=NOW)):
            self.assertEqual(f.route.capture(f.draft,proof),{"status":"denied","count":0})
        self.assertEqual(f.adds,[]);self.assertEqual(f.gets,[])
        for grant in (None,replace(f.grant,provider_processing_approved=False),
                      replace(f.grant,processing_ref="unverified-other-policy"),
                      replace(f.grant,scope="memory.metadata_selected"),
                      replace(f.grant,consent_ref="foreign")):
            f.grant=grant;self.assertEqual(f.route.capture(f.draft,f.proof),{"status":"denied","count":0})
        self.assertEqual(f.adds,[])

    def test_exact_direct_add_one_and_verify_no_text_in_result(self):
        f=Fixture()
        saved=f.route.capture(f.draft,f.proof)
        self.assertEqual(saved,{"status":"saved","count":1})
        self.assertEqual(f.adds,[([{"role":"user","content":f.draft.text}],
            {"user_id":OWNER,"metadata":{"waypoint_source_kind":"text","waypoint_ingest_digest":f.draft.digest},"infer":False})])
        self.assertEqual(f.gets,[IDS[0]])
        self.assertEqual(f.route.capture(f.draft,f.proof),saved)
        self.assertEqual(len(f.adds),1)
        self.assertNotIn(f.draft.text,json.dumps(saved))
        self.assertNotIn(IDS[0],json.dumps(saved))

    def test_file_label_not_retained_and_reference_not_fetched(self):
        for draft in (cap.prepare_drop("file",b"Fictional text file",filename="fixture.txt",media_type="text/plain"),
                      cap.prepare_drop("link","https://example.org/reference")):
            f=Fixture();f.draft=draft
            f.proof=replace(f.proof,digest=draft.digest);f.grant=replace(f.grant,digest=draft.digest)
            self.assertEqual(f.route.capture(draft,f.proof)["status"],"saved")
            args=f.adds[0][1]
            self.assertEqual(set(args["metadata"]),{"waypoint_source_kind","waypoint_ingest_digest"})
            self.assertNotIn("fixture.txt",json.dumps(args))
            self.assertEqual(len(f.adds),1)

    def test_durable_retry_no_duplicate_after_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"fictional-receipts.sqlite3"
            f=Fixture(sqlite3.connect(path));self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"saved")
            f.db.close()
            g=Fixture(sqlite3.connect(path));self.assertEqual(g.route.capture(g.draft,g.proof)["status"],"saved")
            self.assertEqual(g.adds,[]);self.assertEqual(g.gets,[])
            g.grant=replace(g.grant,mem0_owner="different-provider-owner")
            self.assertEqual(g.route.capture(g.draft,g.proof)["status"],"denied");self.assertEqual(g.adds,[])
            g.db.close()

    def test_dedicated_ledger_refuses_unrelated_or_malformed_schema(self):
        for ddl in ("CREATE TABLE unrelated (v TEXT)",
                    "CREATE TABLE waypoint_memory_capture_v1 (v TEXT)"):
            db=sqlite3.connect(":memory:");db.execute(ddl)
            before=db.execute("SELECT name,sql FROM sqlite_master").fetchall()
            with self.assertRaises(cap.CaptureDenied):cap.ReceiptLedger(db)
            self.assertEqual(db.execute("SELECT name,sql FROM sqlite_master").fetchall(),before)
            db.close()

    def test_pending_claim_conflict_and_uncertain_never_retry(self):
        f=Fixture();self.assertEqual(f.ledger.claim(f.proof,f.grant),"claimed")
        self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"uncertain")
        self.assertEqual(f.adds,[])
        other=cap.prepare_drop("text","Different fictional content")
        f.proof=replace(f.proof,digest=other.digest);f.grant=replace(f.grant,digest=other.digest)
        self.assertEqual(f.route.capture(other,f.proof)["status"],"denied")
        self.assertEqual(f.adds,[])

    def test_ambiguous_add_receipt_will_not_retry(self):
        for returned in ({"results":[]},{"results":[{"id":IDS[0],"event":"UPDATE"}]},
                         {"results":[{"id":"not-a-uuid","event":"ADD"}]}):
            f=Fixture();f.add_result=returned
            self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"uncertain")
            self.assertEqual(len(f.adds),1)
            self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"uncertain")
            self.assertEqual(len(f.adds),1)

    def test_revocation_after_add_blocks_confirmation_and_retry(self):
        f=Fixture();original=f.grant;f.after_add=lambda:setattr(f,"grant",None)
        self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"uncertain")
        self.assertEqual(f.gets,[])
        f.grant=original
        self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"uncertain")
        self.assertEqual(len(f.adds),1)

    def test_wrong_readback_owner_never_claims_saved(self):
        f=Fixture();f.after_add=lambda:f.records[IDS[0]].update(user_id="foreign")
        self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"uncertain")
        self.assertEqual(f.route.capture(f.draft,f.proof)["status"],"uncertain")
        self.assertEqual(len(f.adds),1)


class DatedPreviewTests(unittest.TestCase):
    def setUp(self):
        self.proof=dated.VerifiedDatedRequest(ACCOUNT,SESSION,CONSENT,dated.SCOPE,NOW-1,NOW+20)
        self.grant=dated.DatedSelection(ACCOUNT,SESSION,CONSENT,OWNER,IDS[:2],dated.SCOPE,NOW-3,NOW+60)
        self.reads=[];self.now=NOW
        self.records={IDS[0]:{"id":IDS[0],"user_id":OWNER,"memory":"Fictional selected note one","created_at":"2025-12-31T23:00:00+02:00"},
                      IDS[1]:{"id":IDS[1],"user_id":OWNER,"memory":"Fictional selected note two","created_at":"unknown"}}
        self.on_read=lambda _:None
        self.route=dated.ProviderDatedPreviewRoute(lambda p:self.grant,self.get,enabled=True,clock=lambda:self.now)
    def get(self,id):
        self.reads.append(id);self.on_read(id);return self.records.get(id)
    def wire(self,result):
        return result.model_dump(mode="json",by_alias=True,exclude_none=False)
    def test_dates_from_provider_only_and_private_v2_envelope(self):
        result=self.wire(self.route.preview(self.proof,IDS[:2]))
        self.assertEqual(result["content"],[])
        self.assertEqual(result["structuredContent"],{"status":"ready","count":2})
        rows=result["_meta"]["memoryPreviewRowsV2"]
        self.assertEqual(rows[0],{"id":IDS[0],"text":"Fictional selected note one","createdAt":"2025-12-31T21:00:00Z"})
        self.assertIsNone(rows[1]["createdAt"])
        self.assertEqual(self.reads,list(IDS[:2]))
        public={k:v for k,v in result.items() if k!="_meta"}
        self.assertNotIn("Fictional selected",json.dumps(public));self.assertNotIn("2025-12-31",json.dumps(public))
    def test_unknown_future_malformed_and_naive_dates_not_invented(self):
        for v in (None,"2026-01-01","2026-01-01T00:00:00","2027-01-01T00:00:00Z","bad",42):
            self.assertIsNone(dated.recorded_created_at(v,NOW))
    def test_default_off_scope_foreign_owner_and_exact_selection(self):
        self.assertEqual(dated.ProviderDatedPreviewRoute().preview(self.proof,IDS[:2]).structured_content,{"status":"unavailable","count":0})
        for p in (None,replace(self.proof,scope="memory.preview_selected"),
                  replace(self.proof,session_ref="foreign"),replace(self.proof,expires_at=NOW)):
            self.assertEqual(self.route.preview(p,IDS[:2]).structured_content,{"status":"unavailable","count":0})
        for ids in (IDS[:1],IDS,IDS[:2][::-1],(IDS[0],IDS[0])):
            self.assertEqual(self.route.preview(self.proof,ids).structured_content,{"status":"unavailable","count":0})
        self.assertEqual(self.reads,[])
    def test_revocation_and_cross_owner_discard_everything(self):
        self.on_read=lambda _:setattr(self,"grant",None)
        out=self.wire(self.route.preview(self.proof,IDS[:2]))
        self.assertEqual(out["structuredContent"],{"status":"unavailable","count":0})
        self.assertFalse(out.get("_meta"))
        self.assertEqual(self.reads,[IDS[0]])
        self.setUp();self.records[IDS[0]]["user_id"]="foreign"
        out=self.wire(self.route.preview(self.proof,IDS[:2]))
        self.assertEqual(out["structuredContent"],{"status":"unavailable","count":0})
        self.assertFalse(out.get("_meta"))
if __name__=="__main__":unittest.main()
