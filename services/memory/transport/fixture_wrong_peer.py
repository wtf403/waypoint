"""Fictional separate UID in permitted directory group; kernel peer denies."""
import os,socket
from pathlib import Path
from .provider_socket import NAMES
from .protocol import make_frame
from .test_protocol import request
root=Path(os.environ["FIXTURE_SOCKET_DIR"])
assert str(root).startswith("/tmp/waypoint-memory-recent-transport-fictional.")
assert os.geteuid()!=65534 and os.geteuid()!=0 and os.getegid()==65534
# Valid signed control approval with synthetic known key: exact provider
# peer credential is wrong. Should close without decoding/admitting it.
frame=make_frame(request("control"),"control","request",b"A"*32)
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
 conn.settimeout(3);conn.connect(str(root/NAMES["control"]))
 try:
  conn.sendall(frame);conn.shutdown(socket.SHUT_WR);result=conn.recv(1)
 except (BrokenPipeError,ConnectionResetError):result=b""
 assert result==b""
print("PASS real nonroot separate UID with same allowed directory group denied by SO_PEERCRED")
