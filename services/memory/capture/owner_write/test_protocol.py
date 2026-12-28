"""Fictional frames, no socket or provider access."""
import unittest
from .protocol import frame,open_frame,request,response,result,AUDIENCE
from .provider_socket import create_write_socket
from ..ingestion import prepare_drop,SCOPE
NOW=1767225600
KEY=bytes([7])*32
DRAFT=prepare_drop('text','Fictional π note')
def sample():
 return {'version':1,'audience':AUDIENCE,'action':'save','nonce':'A'*43,'issuedAt':NOW,'expiresAt':NOW+30,
         'payload':{'accountRef':'fictional-owner','sessionRef':'fictional-session','consentRef':'fictional-consent',
             'bindingRef':'fictional-store','scope':SCOPE,'digest':DRAFT.digest,'text':DRAFT.text,'decisionAt':NOW}}

class ProtocolTest(unittest.TestCase):
 def test_default_off_never_reads_objects(self):
  self.assertFalse(create_write_socket(gateway=object(),memory=object(),key=None).enabled)
 def test_frame_exact_scope_digest_audience_and_direction(self):
  req=sample();signed=frame(req,'request',KEY)
  value,draft=request(open_frame(signed,'request',KEY),NOW);self.assertEqual(value,req);self.assertEqual(draft,DRAFT)
  for raw,direction,key in ((signed,'response',KEY),(signed,'request',bytes([8])*32),(signed+b'x','request',KEY)):
   with self.assertRaises(ValueError):open_frame(raw,direction,key)
  for field,value in (('audience','waypoint-mem0-recent-v1'),('action','recent'),('expiresAt',NOW+31)):
   bad={**req,field:value}
   with self.assertRaises(ValueError):request(bad,NOW)
  for field,value in (('scope','memory.preview_recent_selected'),('digest','a'*64),('text','changed'),('decisionAt',NOW-6),('mem0Owner','foreign')):
   bad={**req,'payload':{**req['payload'],field:value}}
   with self.assertRaises(ValueError):request(bad,NOW)
 def test_only_status_count_receipt_and_no_raw_details(self):
  req=sample();body=response({'status':'saved','count':1},req,NOW)
  self.assertEqual(open_frame(frame(body,'response',KEY),'response',KEY),body)
  self.assertEqual(result({'status':'saved','count':1,'private':'forbidden'}),{'status':'uncertain','count':0})
  self.assertEqual(result({'status':'saved','count':True}),{'status':'uncertain','count':0})
if __name__=='__main__':unittest.main()
