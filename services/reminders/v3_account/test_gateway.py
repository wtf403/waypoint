"""Synthetic signed gateway context from actual JS guard; no auth call or secrets."""
import json,pathlib,subprocess,unittest
from .transport import BoundAccountConsent
from .gateway_context import validate
from .wire import ref
class Tests(unittest.TestCase):
 def test_js_python_exact_context_and_body(self):
  f=json.loads(subprocess.check_output(['node',str(pathlib.Path(__file__).with_name('gateway_fixture.mjs'))]));key=bytes([7])*32;body=f['body'].encode();p=BoundAccountConsent('b'*32,f['ownerRef'],f['providerAccountRef'],f['revision'],active=True,all_private_read=True,shared_discovery_acknowledged=True)
  def run(header=None,key_=key,body_=body,now=None,client=None,policy=p):return validate(key_,header or [f['proof']],body_,policy,client or f['clientRef'],f['now'] if now is None else now)
  ctx=run();self.assertIsNotNone(ctx);self.assertEqual(ctx.owner_ref,f['ownerRef']);self.assertEqual(ctx.session_ref,f['sessionRef'])
  self.assertIsNone(run(body_=body+b' '));self.assertIsNone(run(key_=bytes([8])*32));self.assertIsNone(run(now=f['now']+30001));self.assertIsNone(run(client='x'*32));self.assertIsNone(run(header=[f['proof'],f['proof']]));self.assertIsNone(run(header=['bogus']));
  self.assertIsNone(run(policy=BoundAccountConsent(p.binding_ref,p.owner_ref,p.provider_account_ref,p.revision)))
if __name__=='__main__':unittest.main()
