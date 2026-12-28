"""A permitted filesystem group but wrong effective peer identity, fixture only."""
import os,socket,sys,time
from .protocol import frame,AUDIENCE
from ..ingestion import prepare_drop,SCOPE
assert os.geteuid()==65534 and len(sys.argv)==2
path=sys.argv[1]+'/write.sock'
assert path.startswith('/tmp/waypoint-owner-write-fixture.')
t=int(time.time());draft=prepare_drop('text','Fictional reviewed note π')
req={'version':1,'audience':AUDIENCE,'action':'save','nonce':'B'*43,'issuedAt':t,'expiresAt':t+30,
     'payload':{'accountRef':'fictional-owner','sessionRef':'fixture-session','consentRef':'fixture-consent','bindingRef':'fictional-store',
                'scope':SCOPE,'digest':draft.digest,'text':draft.text,'decisionAt':t}}
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
 s.settimeout(2);s.connect(path)
 try:
  s.sendall(frame(req,'request',bytes([7])*32));s.shutdown(socket.SHUT_WR)
  raw=s.recv(1024);assert raw==b''
 except (ConnectionResetError,BrokenPipeError):pass
print('wrong kernel peer denied even with fictional valid frame/key and filesystem group')
