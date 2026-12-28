from dataclasses import replace
import unittest
from .consent_lease import ProviderConsentLease,VerifiedControl
from .provider_binding import ProviderBindingPolicy
from ..recent.provider_recent import VerifiedRecentRequest,SCOPE

NOW=1700000000
CONTROL='a'*43;REVOKE='b'*43;READ='c'*43
class TestEphemeralProviderLease(unittest.TestCase):
    def setUp(self):
        self.current=NOW;self.control=object();self.read=object()
        self.policy=ProviderBindingPolicy('demo-account','fictional-owner','demo-store',SCOPE)
        self.approve=VerifiedControl('approve','demo-account','demo-session','demo-consent','demo-store',SCOPE,30,NOW,NOW+300,CONTROL,NOW,NOW+30)
        self.proof=VerifiedRecentRequest('demo-account','demo-session','demo-consent',SCOPE,NOW,NOW+30)
    def lease(self,**kw):
        return ProviderConsentLease(self.policy,**({'approved':True,'control_authority':self.control,'read_authority':self.read,'clock':lambda:self.current}|kw))
    def test_disabled_and_wrong_authority(self):
        for l in (self.lease(approved=False), self.lease(read_authority=self.control)):
            self.assertFalse(l.control(self.control,self.approve));self.assertIsNone(l.resolve_current(self.proof))
        l=self.lease();self.assertFalse(l.control(self.read,self.approve));self.assertFalse(l.admit_read(self.control,READ,self.proof))
    def test_explicit_short_grant_and_one_read_admission(self):
        l=self.lease();self.assertFalse(l.admit_read(self.read,READ,self.proof))
        self.assertTrue(l.control(self.control,self.approve))
        self.assertIsNone(l.resolve_current(self.proof))  # not admitted
        self.assertTrue(l.admit_read(self.read,READ,self.proof))
        self.assertFalse(l.admit_read(self.read,READ,self.proof))
        self.assertEqual(l.resolve_current(self.proof).mem0_owner,'fictional-owner')
        self.assertIsNotNone(l.resolve_current(self.proof)) # internal rechecks
        self.assertIsNone(l.resolve_current(replace(self.proof))) # exact admitted object
        l.finish_read(self.read,self.proof);self.assertIsNone(l.resolve_current(self.proof))
        self.assertFalse(l.admit_read(self.read,READ,self.proof))
    def test_wrong_binding_scope_or_owner(self):
        l=self.lease()
        for changed in ({'account_ref':'foreign'},{'store_ref':'foreign'},{'scope':'other'},{'window_days':1},{'expires_at':NOW+301}):
            self.assertFalse(l.control(self.control,replace(self.approve,**changed)))
    def test_exact_revoke_and_replay_denied(self):
        l=self.lease();self.assertTrue(l.control(self.control,self.approve))
        self.assertTrue(l.admit_read(self.read,READ,self.proof))
        rev=replace(self.approve,action='revoke',nonce=REVOKE,consent_ref='wrong')
        self.assertFalse(l.control(self.control,rev));self.assertIsNotNone(l.resolve_current(self.proof))
        rev=replace(rev,nonce='d'*43,consent_ref='demo-consent')
        self.assertTrue(l.control(self.control,rev));self.assertIsNone(l.resolve_current(self.proof))
        self.assertFalse(l.control(self.control,self.approve))
        self.assertFalse(l.control(self.control,replace(self.approve,nonce='e'*43)))
    def test_expiry_and_wrong_session(self):
        l=self.lease();self.assertTrue(l.control(self.control,self.approve))
        self.assertFalse(l.admit_read(self.read,READ,replace(self.proof,session_ref='foreign')))
        self.current=NOW+301
        self.assertIsNone(l.resolve_current(self.proof))
        self.assertFalse(l.admit_read(self.read,READ,self.proof))
    def test_close_clears_state(self):
        l=self.lease();self.assertTrue(l.control(self.control,self.approve));l.close()
        self.assertIsNone(l.resolve_current(self.proof));self.assertFalse(l.control(self.control,self.approve))

if __name__=='__main__':unittest.main()
