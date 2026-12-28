"""Fictional provider and in-memory ledger; stdlib only, no provider access."""
from dataclasses import replace
import sqlite3,threading,unittest
from types import SimpleNamespace
from . import ingestion as cap
from .provider_binding import (CaptureBindingPolicy,compose_capture,
                               processing_binding_ref,COLLECTION)
NOW=1767225600
MID='00000000-0000-4000-8000-000000000001'
OWNER='fictional-owner'
ACCOUNT='fictional-account'
STORE='fictional-binding'

class FakeMemory:
    def __init__(self,lock):
        self.lock=lock;self.vector_store=SimpleNamespace(collection_name=COLLECTION)
        self.adds=[];self.gets=[];self.rows={};self.after_add=lambda:None
    def add(self,messages,**kw):
        assert self.lock._is_owned()
        self.adds.append((messages,kw))
        self.rows[MID]={'id':MID,'user_id':kw['user_id'],'memory':messages[0]['content'],'metadata':kw['metadata']}
        self.after_add()
        return {'results':[{'id':MID,'event':'ADD'}]}
    def get(self,mid):
        assert self.lock._is_owned()
        self.gets.append(mid)
        return self.rows[mid]
    def search(self,*a,**kw):raise AssertionError('never search')
    def get_all(self,*a,**kw):raise AssertionError('never list')
    def delete(self,*a,**kw):raise AssertionError('never delete')
    def update(self,*a,**kw):raise AssertionError('never update')

class BindingTests(unittest.TestCase):
    def setUp(self):
        self.lock=threading.RLock();self.m=FakeMemory(self.lock)
        self.gateway=SimpleNamespace(_memory=self.m,_owners=frozenset((OWNER,)),_lock=self.lock)
        self.policy=CaptureBindingPolicy(ACCOUNT,OWNER,STORE,cap.SCOPE,True)
        self.ref=processing_binding_ref(self.policy)
        self.draft=cap.prepare_drop('text','Fictional reviewed note')
        self.proof=cap.VerifiedWriteRequest(ACCOUNT,'fictional-session','fictional-consent','fictional-request',
            self.draft.digest,cap.SCOPE,NOW-1,NOW+20,True)
        self.grant=cap.WriteConsent(ACCOUNT,'fictional-session','fictional-consent','fictional-request',
            self.draft.digest,OWNER,cap.SCOPE,cap.PROCESSING,self.ref,True,NOW-3,NOW+60)
        self.db=sqlite3.connect(':memory:',check_same_thread=False);self.addCleanup(self.db.close)
        self.ledger=cap.ReceiptLedger(self.db)
        self.resolutions=0;self.attestations=0;self.local=True
    def resolve(self,proof):
        assert self.lock._is_owned()
        self.resolutions+=1
        return self.grant
    def verify(self,memory,ref):
        self.assertIs(memory,self.m);self.assertEqual(ref,self.ref)
        self.attestations+=1
        return self.local
    def bind(self,**kw):
        return compose_capture(**({'approved':True,'policy':self.policy,'gateway':self.gateway,'memory':self.m,
                'ledger':self.ledger,'resolve_current':self.resolve,'verify_processing':self.verify,
                'clock':lambda:NOW}|kw))
    def test_disabled_inert_no_memory_ledger_or_attestation(self):
        b=compose_capture(gateway=object(),memory=object(),ledger=object(),verify_processing=lambda *_:self.fail('never'))
        self.assertFalse(b.available);self.assertEqual(b.capture(self.draft,self.proof),{'status':'unavailable','count':0})
        self.assertEqual(self.attestations,0);self.assertEqual(self.resolutions,0);self.assertEqual(self.m.adds,[])
    def test_exact_policy_existing_gateway_and_local_processing(self):
        for kw in ({'policy':replace(self.policy,local_processing_approved=False)},
                   {'policy':replace(self.policy,scope='memory.preview_recent_selected')},
                   {'policy':replace(self.policy,mem0_owner='foreign')},
                   {'memory':object()},{'ledger':None},{'verify_processing':lambda *_:False}):
            b=self.bind(**kw);self.assertFalse(b.available);self.assertEqual(b.capture(self.draft,self.proof)['status'],'unavailable')
        self.m.vector_store.collection_name='foreign'
        self.assertFalse(self.bind().available)
        self.assertEqual(self.m.adds,[]);self.assertEqual(self.m.gets,[])
    def test_same_process_exact_once_saved_and_no_raw_receipt(self):
        b=self.bind();self.assertTrue(b.available);self.assertEqual(self.m.adds,[])
        receipt=b.capture(self.draft,self.proof);self.assertEqual(receipt,{'status':'saved','count':1})
        self.assertEqual(self.m.adds,[([{'role':'user','content':self.draft.text}],
            {'user_id':OWNER,'metadata':{'waypoint_source_kind':'text','waypoint_ingest_digest':self.draft.digest},'infer':False})])
        self.assertEqual(self.m.gets,[MID])
        self.assertEqual(b.capture(self.draft,self.proof),receipt)
        self.assertEqual(len(self.m.adds),1);self.assertEqual(self.m.gets,[MID])
    def test_missing_or_invalid_write_consent_never_adds_or_reads(self):
        b=self.bind()
        for proof in (None,replace(self.proof,scope='memory.preview_recent_selected'),
             replace(self.proof,explicit_submit_verified=False),replace(self.proof,expires_at=NOW),
             replace(self.proof,account_ref='foreign'),replace(self.proof,digest='a'*64)):
            self.assertEqual(b.capture(self.draft,proof)['status'],'denied')
        original=self.grant
        for grant in (None,replace(original,mem0_owner='foreign'),
                      replace(original,processing_ref='wrong-store'),replace(original,session_ref='foreign')):
            self.grant=grant;self.assertEqual(b.capture(self.draft,self.proof)['status'],'denied')
        self.assertEqual(self.m.adds,[]);self.assertEqual(self.m.gets,[])
    def test_binding_changes_store_processing_fails_closed(self):
        other=replace(self.policy,store_ref='another-verified-binding')
        self.assertNotEqual(processing_binding_ref(other),self.ref)
        b=self.bind(policy=other,verify_processing=lambda *_:True)
        self.assertTrue(b.available)
        self.assertEqual(b.capture(self.draft,self.proof)['status'],'denied')
        self.assertEqual(self.m.adds,[])
    def test_busy_existing_gateway_no_wait_or_queue(self):
        b=self.bind()
        acquired=threading.Event();release=threading.Event()
        def hold():
            with self.lock:acquired.set();release.wait(3)
        t=threading.Thread(target=hold)
        t.start();self.assertTrue(acquired.wait(1))
        try:self.assertEqual(b.capture(self.draft,self.proof)['status'],'unavailable')
        finally:release.set();t.join()
        self.assertEqual(self.m.adds,[]);self.assertEqual(self.resolutions,0)
    def test_revocation_or_processing_drift_after_add_no_confirm_no_retry(self):
        b=self.bind();self.m.after_add=lambda:setattr(self,'local',False)
        self.assertEqual(b.capture(self.draft,self.proof)['status'],'uncertain')
        self.assertEqual(len(self.m.adds),1);self.assertEqual(self.m.gets,[])
        self.local=True
        self.assertEqual(b.capture(self.draft,self.proof)['status'],'uncertain')
        self.assertEqual(len(self.m.adds),1)
    def test_new_request_cannot_repeat_same_unresolved_draft(self):
        b=self.bind();self.m.after_add=lambda:setattr(self,'local',False)
        self.assertEqual(b.capture(self.draft,self.proof)['status'],'uncertain')
        self.local=True
        proof=replace(self.proof,request_id='fresh-reviewed-request',consent_ref='fresh-reviewed-consent')
        self.grant=replace(self.grant,request_id=proof.request_id,consent_ref=proof.consent_ref)
        self.assertEqual(b.capture(self.draft,proof),{'status':'uncertain','count':0})
        self.assertEqual(len(self.m.adds),1);self.assertEqual(self.m.gets,[])
    def test_no_raw_provider_error(self):
        self.m.after_add=lambda:(_ for _ in ()).throw(RuntimeError('fictional private text'))
        self.assertEqual(self.bind().capture(self.draft,self.proof),{'status':'uncertain','count':0})

if __name__=='__main__':unittest.main()
