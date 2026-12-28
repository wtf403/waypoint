import unittest
import threading
from types import SimpleNamespace
from unittest.mock import patch
from datetime import datetime, timezone
from .provider_binding import compose_recent, ProviderBindingPolicy, COLLECTION
from ..recent.provider_recent import RecentConsent, VerifiedRecentRequest, SCOPE, RecentMetadata, time_string

class FixtureMemory:
    def __init__(self,lock):
        self.lock=lock;self.reads=[];self.vector_store=SimpleNamespace(collection_name=COLLECTION,
            client=SimpleNamespace(scroll=lambda **kw: (_ for _ in ()).throw(AssertionError("fixture not real scroll"))))
    def get(self,record_id):
        assert self.lock._is_owned()
        self.reads.append(record_id)
        return {'id':record_id,'user_id':'fictional-owner','created_at':CREATED,
                'memory':'Fictional sample', 'expiration_date':None}
NOW=1700000000
CREATED=time_string(datetime.fromtimestamp(NOW-30,timezone.utc))
ID='00000000-0000-4000-8000-000000000001'

class ProviderBindingTest(unittest.TestCase):
    def setUp(self):
        self.lock=threading.RLock()
        self.memory=FixtureMemory(self.lock)
        self.gateway=SimpleNamespace(_memory=self.memory,_owners=frozenset(('fictional-owner',)),_lock=self.lock)
        self.policy=ProviderBindingPolicy('demo-account','fictional-owner','demo-store',SCOPE)
        self.proof=VerifiedRecentRequest('demo-account','demo-session','demo-consent',SCOPE,NOW,NOW+30)
        self.grant=RecentConsent('demo-account','demo-session','demo-consent','fictional-owner','demo-store',
                    SCOPE,7,5,True,NOW,NOW+300)
        self.metadata=[]
        def fake_ordered(*args,**kwargs):
            self.assertEqual(kwargs['collection_name'],COLLECTION)
            self.assertEqual(kwargs['store_ref'],'demo-store')
            def read(grant,observed):
                self.assertTrue(self.lock._is_owned())
                self.metadata.append((grant,observed))
                return [RecentMetadata(ID,'fictional-owner',CREATED,None)]
            return SimpleNamespace(read=read)
        self.patch=patch('memory.activation.provider_binding.QdrantOrderedRecentMetadata',side_effect=fake_ordered)
        self.patch.start();self.addCleanup(self.patch.stop)
    def bind(self,**kw):
        return compose_recent(**({'approved':True,'policy':self.policy,'gateway':self.gateway,
            'memory':self.memory,'resolve_current':lambda _:self.grant,'clock':lambda:NOW}|kw))
    def test_disabled_before_any_object_access(self):
        self.assertEqual(compose_recent(gateway=object(),memory=object()).recent(self.proof),{'status':'unavailable'})
    def test_exact_projection_and_one_shared_reader(self):
        b=self.bind()
        self.assertEqual(b.recent(self.proof)['rows'],[{'id':ID,'createdAt':CREATED,'text':'Fictional sample'}])
        self.assertEqual(len(self.metadata),1);self.assertEqual(self.memory.reads,[ID])
    def test_foreign_policy_or_owner_proof_denied(self):
        bad=ProviderBindingPolicy('demo-account','fictional-foreign','demo-store',SCOPE)
        self.assertEqual(self.bind(policy=bad).recent(self.proof),{'status':'unavailable'})
        bad_proof=VerifiedRecentRequest('other-account','demo-session','demo-consent',SCOPE,NOW,NOW+30)
        self.assertEqual(self.bind().recent(bad_proof),{'status':'unavailable'})
        self.assertEqual(self.metadata,[]);self.assertEqual(self.memory.reads,[])
    def test_different_memory_object_or_collection_denied(self):
        self.assertEqual(self.bind(memory=object()).recent(self.proof),{'status':'unavailable'})
        self.memory.vector_store.collection_name='foreign-collection'
        self.assertEqual(self.bind().recent(self.proof),{'status':'unavailable'})
        self.assertEqual(self.metadata,[])
    def test_busy_general_gateway_denied_without_queue(self):
        acquired=threading.Event();release=threading.Event()
        def other():
            with self.lock:
                acquired.set();release.wait(3)
        t=threading.Thread(target=other);t.start();self.assertTrue(acquired.wait(1))
        try:self.assertEqual(self.bind().recent(self.proof),{'status':'unavailable'})
        finally:release.set();t.join()
        self.assertEqual(self.metadata,[]);self.assertEqual(self.memory.reads,[])
    def test_revocation_between_metadata_and_point_read(self):
        def resolve(_):return self.grant if not self.metadata else None
        self.assertEqual(self.bind(resolve_current=resolve).recent(self.proof),{'status':'unavailable'})
        self.assertEqual(len(self.metadata),1);self.assertEqual(self.memory.reads,[])
    def test_resolver_exception_sanitized(self):
        def fail(_):raise RuntimeError('fictional secret exception')
        self.assertEqual(self.bind(resolve_current=fail).recent(self.proof),{'status':'unavailable'})

if __name__=='__main__': unittest.main()
