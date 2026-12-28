import unittest,json,os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from recent_provider_release import prepare_recent,valid_policy,ENABLE,POLICY,CONTROL,READ,SCOPE
from waypoint_recent.transport.provider_socket import DisabledRecentSockets,PATH

P={"schemaVersion":1,"mode":"owner-recent-readonly-v1","scope":SCOPE,"dedicatedBindingApproved":True,
   "accountRef":"fictional-account","mem0Owner":"fictional-owner","storeRef":"fictional-store",
   "bridgeGid":65534,"peerUid":1,"peerGid":33}

class TestRelease(unittest.TestCase):
 def setup_fixture(self,policy=P,peer=(1,33),group=65534,owner="fictional-owner",keys=(b'A'*32,b'B'*32)):
  seen=[];gateway=SimpleNamespace(_owners=frozenset((owner,)));memory=object()
  def read(name):
   seen.append(name)
   if name==POLICY:return json.dumps(policy,separators=(",",":")).encode()
   return keys[0] if name==CONTROL else keys[1]
  def create(**kw):
   seen.append("create");self.assertIs(kw["gateway"],gateway);self.assertIs(kw["memory"],memory)
   self.assertEqual(kw["binding_policy"].mem0_owner,"fictional-owner")
   self.assertEqual(kw["binding_policy"].account_ref,"fictional-account")
   self.assertEqual(kw["socket_policy"].directory,PATH)
   self.assertEqual((kw["socket_policy"].peer_uid,kw["socket_policy"].peer_gid),peer)
   return SimpleNamespace(enabled=True)
  return seen,dict(memory=memory,gateway=gateway,environ={ENABLE:"1"},read=read,
       peer=lambda:peer,bridge_group=lambda:group,create=create)
 def test_disabled_zero_access(self):
  def fail(*a):raise AssertionError("disabled touched authority")
  d=prepare_recent(object(),object(),environ={},read=fail,peer=fail,bridge_group=fail,create=fail)
  self.assertIsInstance(d,DisabledRecentSockets)
  self.assertFalse(d.start());self.assertTrue(d.close())
 def test_invalid_scope_owner_binding_policy_no_key_reads(self):
  for policy in (P|{"scope":"other"},P|{"dedicatedBindingApproved":False},P|{"arbitraryPath":"/tmp"},P|{"schemaVersion":True}):
   seen,kw=self.setup_fixture(policy=policy)
   self.assertFalse(prepare_recent(**kw).enabled);self.assertEqual(seen,[POLICY])
 def test_duplicate_policy_fields_rejected(self):
  with self.assertRaises(ValueError):valid_policy(b'{"scope":"a","scope":"b"}')
 def test_wrong_verified_peer_group_no_key_reads(self):
  for opts in ({"peer":(12345,12345)},{"group":12345}):
   seen,kw=self.setup_fixture(**opts)
   self.assertFalse(prepare_recent(**kw).enabled);self.assertEqual(seen,[POLICY])
 def test_wrong_provider_owner_no_keys(self):
  seen,kw=self.setup_fixture(owner="foreign")
  self.assertFalse(prepare_recent(**kw).enabled);self.assertEqual(seen,[POLICY])
 def test_exact_policy_and_distinct_keys_bound_to_fixed_path(self):
  seen,kw=self.setup_fixture()
  with patch("recent_provider_release.os.getuid",return_value=65534),patch("recent_provider_release.os.geteuid",return_value=65534),patch("recent_provider_release.os.getgid",return_value=1):
   self.assertTrue(prepare_recent(**kw).enabled)
  self.assertEqual(seen,[POLICY,CONTROL,READ,"create"])
 def test_reused_key_denied(self):
  seen,kw=self.setup_fixture(keys=(b'A'*32,b'A'*32))
  with patch("recent_provider_release.os.getuid",return_value=65534),patch("recent_provider_release.os.geteuid",return_value=65534),patch("recent_provider_release.os.getgid",return_value=1):
   self.assertFalse(prepare_recent(**kw).enabled)
  self.assertEqual(seen,[POLICY,CONTROL,READ])
 def test_source_hook_default_off_and_close_before_shared_store(self):
  # Source-only exact service hook, never launch main or load actual credentials.
  src=(Path(__file__).resolve().parents[2]/"release/service.py").read_text()
  self.assertIn('if os.environ.get("MEM0_RECENT_ENABLED")=="1":',src)
  self.assertLess(src.index('listener.listen(32)'),src.index('from recent_provider_release import start_recent'))
  self.assertLess(src.index('not recent.close()'),src.index('close_components(m,g)\ndef open_components'))
  self.assertEqual(src.count('from recent_provider_release import start_recent'),1)

if __name__=="__main__":unittest.main()
