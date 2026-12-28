"""Exact installed Qdrant :memory: and pinned Gateway source, synthetic only.
Run as nonroot in isolated network namespace. No provider state or service.
"""
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
import os, socket, subprocess, time
from hashlib import sha256
from qdrant_client import QdrantClient,models as m
from importlib.metadata import version
from gateway import Gateway
from .provider_socket import create_recent_sockets,SocketPolicy,NAMES
from ..activation.provider_binding import ProviderBindingPolicy
from .protocol import make_frame,open_frame,AUDIENCE,SCOPE
from .test_protocol import request,NOW

directory=Path(os.environ["FIXTURE_SOCKET_DIR"])
assert str(directory).startswith("/tmp/waypoint-memory-recent-transport-fictional.") and os.geteuid()==65534 and os.getegid()==65534
assert not directory.exists()
directory.mkdir(mode=0o700)
directory.chmod(0o2750)
now=NOW
client=QdrantClient(location=":memory:");client.create_collection("private_memories",vectors_config=m.VectorParams(size=1,distance=m.Distance.COSINE))
def point(n,owner,ts):
    pid=f"00000000-0000-4000-8000-{n:012d}"
    date=datetime.fromtimestamp(ts,timezone.utc).isoformat()
    return m.PointStruct(id=pid,vector=[1.0],payload={"user_id":owner,"created_at":date,"memory":"not returned in discovery"})
points=[point(i,"fictional-owner",now-i*60) for i in range(1,7)]+[point(50,"fictional-foreign",now-1),point(51,"fictional-owner",now-40*86400)]
client.upsert("private_memories",points)
queries=[];reads=[]
records={str(p.id):{"id":str(p.id),"user_id":p.payload["user_id"],"created_at":p.payload["created_at"],
 "memory":f"Fictional memory {int(str(p.id).split('-')[-1])}","expiration_date":None} for p in points}
class Memory:
    def __init__(self):
        def scroll(**kwargs):
            assert gateway._lock._is_owned()
            queries.append(kwargs);return client.scroll(**kwargs)
        self.vector_store=SimpleNamespace(client=SimpleNamespace(scroll=scroll),collection_name="private_memories")
    def get(self,record):
        assert gateway._lock._is_owned()
        reads.append(record)
        if (directory/"fixture-slow").exists():
            (directory/"fixture-started").touch(mode=0o600);time.sleep(.7)
        return records[record]
memory=Memory();gateway=Gateway(memory,[(sha256(b"fictional-principal").digest(),"fictional-owner")],ledger_path=None)
control_key=b"A"*32;read_key=b"B"*32
server=create_recent_sockets(approved=True,socket_policy=SocketPolicy(str(directory),65534,65534,65534,65534),
 binding_policy=ProviderBindingPolicy("demo-account","fictional-owner","demo-store",SCOPE),gateway=gateway,memory=memory,
 control_key=control_key,read_key=read_key,clock=lambda:NOW)
def raw(channel,frame):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(3);conn.connect(str(directory/NAMES[channel]));conn.sendall(frame);conn.shutdown(socket.SHUT_WR)
        chunks=[]
        while True:
            data=conn.recv(8192)
            if not data:return b"".join(chunks)
            chunks.append(data)
try:
    assert server.enabled and server.start()
    # Mark fixture readiness for separately launched wrong-peer test.
    (directory/"fixture-ready").touch(mode=0o640)
    # Wait only for controlled cross-UID test ack written by root supervisor,
    # not a production service or an externally reachable listener.
    for _ in range(100):
        if (directory.parent/"wrong-peer-done").exists():break
        time.sleep(.05)
    assert (directory.parent/"wrong-peer-done").exists()
    # Same authorized UID: malformed/wrong key/wrong channel/extra frame denied
    # before provider operations. Valid read without explicit consent returns
    # unavailable, not a point or metadata query.
    req=request();frame=make_frame(req,"read","request",read_key)
    assert raw("read",make_frame(req,"read","request",b"C"*32))==b""
    assert raw("control",frame)==b""
    assert raw("read",frame+b"x")==b""
    assert raw("read",frame[:-1])==b""
    assert raw("read",make_frame(req|{"issuedAt":NOW-60,"expiresAt":NOW-30},"read","request",read_key))==b""
    assert raw("read",make_frame(req|{"payload":req["payload"]|{"accountRef":"foreign"}},"read","request",read_key))==b""
    assert open_frame(raw("read",frame),"read","response",read_key)["result"]=={"status":"unavailable"}
    assert not queries and not reads
    # A valid authenticated request is admitted once. Separate channel
    # nonces cannot be replayed to create/read a second grant or projection.
    control=request("control");cf=make_frame(control,"control","request",control_key)
    assert open_frame(raw("control",cf),"control","response",control_key)["result"]=={"status":"ok"}
    assert open_frame(raw("control",cf),"control","response",control_key)["result"]=={"status":"unavailable"}
    result=open_frame(raw("read",frame),"read","response",read_key)["result"]
    assert result["status"]=="ready" and len(result["rows"])==5
    assert open_frame(raw("read",frame),"read","response",read_key)["result"]=={"status":"unavailable"}
    revoke=control|{"action":"revoke","nonce":"r"*43}
    assert open_frame(raw("control",make_frame(revoke,"control","request",control_key)),"control","response",control_key)["result"]=={"status":"ok"}
    assert open_frame(raw("read",make_frame(req|{"nonce":"x"*43},"read","request",read_key)),"read","response",read_key)["result"]=={"status":"unavailable"}
    assert len(queries)==1 and len(reads)==5
    print("PASS exact signed IPC control/read replay refused, wrong channel/key/framing/expiry/foreign binding refused, no reads after revoke")
    subprocess.run(["node",str(Path(__file__).with_name("fixture_bridge.mjs"))],check=True,timeout=25)
    assert len(queries)==3 and len(reads)==11, (len(queries),len(reads))
    for q in queries:
        assert q["limit"]==5 and q["with_vectors"] is False
        assert q["with_payload"]==["user_id","created_at","expiration_date"]
    assert [int(r.split("-")[-1]) for r in reads]==[1,2,3,4,5,1,2,3,4,5,1]
    print(f"PASS qdrant-client {version('qdrant-client')} three exact selected metadata queries, 2 admitted reads x5 and revoked in-flight 1 point read; no foreign/raw data")
finally:
    assert server.close()
    gateway.close();client.close()
    assert not any((directory/name).exists() for name in NAMES.values())
