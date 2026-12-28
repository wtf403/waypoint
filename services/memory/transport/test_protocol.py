import unittest
import json,struct
from .protocol import *
from .provider_socket import create_recent_sockets
K=b'a'*32
NOW=1700000000
N='n'*43
COMMON={"accountRef":"demo-account","sessionRef":"demo-session","consentRef":"demo-consent",
        "bindingRef":"demo-store","scope":SCOPE}
def request(channel="read"):
    p=dict(COMMON)
    if channel=="control":p.update(windowDays=30,decisionAt=NOW,grantExpiresAt=NOW+300)
    return {"version":1,"audience":AUDIENCE,"channel":channel,"action":"recent" if channel=="read" else "approve",
          "nonce":N,"issuedAt":NOW,"expiresAt":NOW+30,"payload":p}

class TestFiniteProtocol(unittest.TestCase):
    def test_disabled_no_paths_keys_or_memory(self):
        d=create_recent_sockets(socket_policy=object(),memory=object(),gateway=object())
        self.assertFalse(d.enabled);self.assertFalse(d.start());self.assertTrue(d.close())
    def test_roundtrip_one_exact_request(self):
        req=request();frame=make_frame(req,"read","request",K)
        self.assertEqual(valid_request(open_frame(frame,"read","request",K),"read",NOW),req)
    def test_cross_channel_direction_key_denied(self):
        frame=make_frame(request(),"read","request",K)
        for c,d,k in [("control","request",K),("read","response",K),("read","request",b'b'*32)]:
            with self.assertRaises(ProtocolError):open_frame(frame,c,d,k)
    def test_frame_bounds_trailing_or_truncated(self):
        frame=make_frame(request(),"read","request",K)
        for f in (frame+b'garbage',frame[:-1],b'\0\0\0\0',struct.pack("!I",REQUEST_MAX+1)+b'x'*(REQUEST_MAX+1)):
            with self.assertRaises(ProtocolError):open_frame(f,"read","request",K)
    def test_json_duplicate_rejected(self):
        with self.assertRaises(ProtocolError):decode_json(b'{"scope":"bad","scope":"good"}')
    def test_expiry_wrong_action_and_extra_fields(self):
        for x in [request()|{"expiresAt":NOW},request()|{"issuedAt":NOW+1},request()|{"expiresAt":NOW+31},
          request()|{"action":"get"},request()|{"payload":COMMON|{"id":"foreign"}}]:
            with self.assertRaises(ProtocolError):valid_request(x,"read",NOW)
    def test_control_schema_fixed(self):
        x=request("control");self.assertEqual(valid_request(x,"control",NOW),x)
        for bad in (x|{"action":"search"},x|{"payload":x["payload"]|{"windowDays":1}},x|{"payload":x["payload"]|{"grantExpiresAt":NOW+301}}):
            with self.assertRaises(ProtocolError):valid_request(bad,"control",NOW)
    def test_no_raw_record_or_vectors_in_response(self):
        bad={"status":"ready","rows":[],"windowDays":30,"observedAt":"2023-11-14T22:13:20Z","record":{"memory":"fictional"}}
        self.assertEqual(response(bad,"read",N,NOW)["result"],{"status":"unavailable"})
        self.assertEqual(response({"status":"unavailable"},"read",N,NOW)["result"],{"status":"unavailable"})

if __name__=="__main__":unittest.main()
