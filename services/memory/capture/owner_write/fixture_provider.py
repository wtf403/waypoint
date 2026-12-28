"""Synthetic real Unix socket server only; never actual provider."""
import os,sys,signal,threading,sqlite3,time
from types import SimpleNamespace
from ...transport.provider_socket import SocketPolicy
from ..provider_binding import CaptureBindingPolicy,processing_binding_ref,COLLECTION
from ..ingestion import ReceiptLedger,SCOPE
from .provider_socket import WriteSocket
class FakeMemory:
 def __init__(self,lock):self.lock=lock;self.vector_store=SimpleNamespace(collection_name=COLLECTION);self.adds=0;self.gets=0;self.row=None
 def add(self,messages,**kw):
  assert self.lock._is_owned() and kw['infer'] is False and kw['user_id']=='fictional-provider-owner'
  assert len(messages)==1 and messages[0]['role']=='user' and messages[0]['content']=='Fictional reviewed note π'
  assert set(kw['metadata'])=={'waypoint_source_kind','waypoint_ingest_digest'}
  self.adds+=1;mid='00000000-0000-4000-8000-000000000001'
  self.row={'id':mid,'user_id':kw['user_id'],'memory':messages[0]['content'],'metadata':kw['metadata']}
  return {'results':[{'id':mid,'event':'ADD'}]}
 def get(self,mid):
  assert self.lock._is_owned() and mid==self.row['id'];self.gets+=1;return self.row
 def search(self,*a,**kw):raise AssertionError('never search')
 def get_all(self,*a,**kw):raise AssertionError('never list')
 def delete(self,*a,**kw):raise AssertionError('never delete')
def main():
 assert len(sys.argv)==2 and os.geteuid()==1 and os.getegid()==1
 directory=sys.argv[1]
 assert directory.startswith('/tmp/waypoint-owner-write-fixture.') and directory.endswith('/socket')
 lock=threading.RLock();memory=FakeMemory(lock)
 gateway=SimpleNamespace(_memory=memory,_owners=frozenset(('fictional-provider-owner',)),_lock=lock)
 policy=CaptureBindingPolicy('fictional-owner','fictional-provider-owner','fictional-store',SCOPE,True)
 ref=processing_binding_ref(policy)
 db=sqlite3.connect(':memory:',check_same_thread=False)
 try:
  server=WriteSocket(SocketPolicy(directory,1,65534,33,33),policy,gateway,memory,ReceiptLedger(db),
       bytes([7])*32,lambda m,r:m is memory and r==ref,fixture_directory=directory)
  assert server.start();stop=threading.Event()
  signal.signal(signal.SIGTERM,lambda *_:stop.set())
  signal.signal(signal.SIGINT,lambda *_:stop.set())
  print('fixture write receiver ready',flush=True);stop.wait(25)
  assert server.close()
  assert memory.adds==1 and memory.gets==1,(memory.adds,memory.gets)
  print('actual fake provider calls: one add and one exact new ID get; no broad operation',flush=True)
 finally:db.close()
if __name__=='__main__':main()
