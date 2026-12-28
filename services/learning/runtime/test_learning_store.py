"""Only fictional data in private disposable SQLite; no auth/account/network."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
from unittest.mock import patch
import os,sqlite3
import learning_store as ls

A=ls.VerifiedOwnerContext("fictional-owner-a","fictional-session-a",frozenset((ls.READ,ls.WRITE)),True,True,True,True,transport="mcp-bearer")
B=replace(A,owner_ref="fictional-owner-b",session_ref="fictional-session-b")
class StoreTest(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/"learning.sqlite"
        os.chmod(self.path.parent,0o700)
        self.now=1766678400
        self.store=ls.configured_learning(self.path,trusted_owner_context_available=True)
        self.store._clock=lambda:self.now
        self.next=0
    def request(self,grant,action,payload,request=None):
        self.next+=1;req=request or "fictional-request-"+str(self.next)
        p=self.store.prepare(grant,action,payload,req)
        return self.store.commit(grant,action,payload,req,p["confirmation"])
    def folder(self,title="Example folder",grant=A):
        return self.request(grant,"create_folder",{"title":title})["folder"]
    def item(self,folder,grant=A):
        return self.request(grant,"create_item",{"folderId":folder["id"],"kind":"course","title":"Example course","url":"https://example.com/course"})["item"]
    def error(self,code,fn):
        with self.assertRaises(ls.LearningError) as result:fn()
        self.assertEqual(result.exception.code,code)
    def test_default_off_and_private_database(self):
        self.assertIsNone(ls.configured_learning())
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        self.error("unauthorized",lambda:ls.configured_learning(self.path))
    def test_prepare_no_mutation_then_commit_and_owner_isolation(self):
        payload={"title":"Example folder"};prepared=self.store.prepare(A,"create_folder",payload,"request-1")
        self.assertEqual(prepared["status"],"prepared")
        self.assertEqual(self.store.list(A)["folders"],[])
        result=self.store.commit(A,"create_folder",payload,"request-1",prepared["confirmation"])
        self.assertEqual(result["status"],"created");self.assertEqual(self.store.list(A)["folders"],[result["folder"]])
        self.assertEqual(self.store.list(B)["folders"],[])
        read=self.store.list(A);self.assertEqual(set(read),{"schemaVersion","status","observedAt","expiresInMs","folders","items"})
    def test_scope_or_unbound_request_denied(self):
        for grant in (replace(A,authenticated=False),replace(A,request_bound=False),replace(A,transport="cookie"),replace(A,scopes=frozenset())):
            self.error("unauthorized",lambda:self.store.list(grant))
        for grant in (replace(A,scopes=frozenset((ls.READ,))),replace(A,explicit_user_submit=False)):
            self.error("unauthorized",lambda:self.store.prepare(grant,"create_folder",{"title":"Example"},"req"))
        f=self.folder()
        self.error("confirmation_required",lambda:self.store.prepare(replace(A,destructive_confirmed=False),"delete_folder",{"folderId":f["id"],"expectedVersion":0},"req-del"))
    def test_replay_exact_bound_session_and_payload(self):
        p={"title":"Example folder"};x=self.store.prepare(A,"create_folder",p,"req")
        r=self.store.commit(A,"create_folder",p,"req",x["confirmation"])
        again=self.store.commit(A,"create_folder",p,"req",x["confirmation"])
        self.assertEqual(again,{"status":"already_committed","receipt":{"status":"created","resourceType":"folder","resourceId":r["folder"]["id"],"version":0}})
        self.assertEqual(len(self.store.list(A)["folders"]),1)
        self.error("request_conflict",lambda:self.store.commit(A,"create_folder",{"title":"Other title"},"req",x["confirmation"]))
        self.error("request_conflict",lambda:self.store.commit(replace(A,session_ref="other-session"),"create_folder",p,"req",x["confirmation"]))
        self.error("invalid_intent",lambda:self.store.commit(B,"create_folder",p,"req",x["confirmation"]))
    def test_reprepare_retires_old_nonce_and_expiry(self):
        p={"title":"Example"};old=self.store.prepare(A,"create_folder",p,"req");new=self.store.prepare(A,"create_folder",p,"req")
        self.assertNotEqual(old["confirmation"],new["confirmation"])
        self.error("invalid_intent",lambda:self.store.commit(A,"create_folder",p,"req",old["confirmation"]))
        self.now+=121
        self.error("invalid_intent",lambda:self.store.commit(A,"create_folder",p,"req",new["confirmation"]))
        self.assertEqual(self.store.list(A)["folders"],[])
    def test_cross_owner_folder_cannot_attach(self):
        f=self.folder(grant=B)
        self.error("not_found",lambda:self.item(f,A))
        self.assertEqual(self.store.list(A)["items"],[]);self.assertEqual(self.store.list(B)["items"],[])
    def test_url_safety_and_exact_fields(self):
        f=self.folder()
        p={"folderId":f["id"],"kind":"link","title":"Example","url":"https://example.com"}
        for url in ["http://example.com","file:///etc/passwd","javascript:alert(1)","https://u:p@example.com","https:example.com","https://example.com/?access_token=fictional","https://example.com/\nscript"]:
            self.assertRaises(ls.LearningError, self.store.prepare,A,"create_item",{**p,"url":url},"invalid")
        self.error("invalid",lambda:self.store.prepare(A,"create_item",{**p,"ownerRef":"outside"},"req"))
        self.assertEqual(self.store.list(A)["items"],[])
    def test_optimistic_update_and_destructive_nonempty_denial(self):
        f=self.folder();i=self.item(f)
        new=self.request(A,"rename_folder",{"folderId":f["id"],"title":"Renamed","expectedVersion":0})["folder"];self.assertEqual(new["version"],1)
        update=self.request(A,"update_item",{"itemId":i["id"],"kind":"link","title":"Updated","url":"https://example.com/link","expectedVersion":0})["item"]
        self.assertEqual(update["version"],1)
        self.error("conflict",lambda:self.request(A,"update_item",{"itemId":i["id"],"kind":"link","title":"Stale","url":"https://example.com","expectedVersion":0}))
        self.error("folder_not_empty",lambda:self.request(A,"delete_folder",{"folderId":f["id"],"expectedVersion":1}))
        self.error("confirmation_required",lambda:self.request(replace(A,destructive_confirmed=False),"delete_item",{"itemId":i["id"],"expectedVersion":1}))
        self.request(A,"delete_item",{"itemId":i["id"],"expectedVersion":1})
        self.request(A,"delete_folder",{"folderId":f["id"],"expectedVersion":1})
        r=self.store.list(A);self.assertEqual(r["folders"],[]);self.assertEqual(r["items"],[])
        with sqlite3.connect(self.path) as db:
            receipts=[x[0] for x in db.execute("SELECT result_json FROM learning_receipts")]
        self.assertTrue(receipts);self.assertTrue(all("https:" not in x and "Example" not in x and "Updated" not in x for x in receipts))
    def test_limit_and_duplicate_title(self):
        self.folder("Example")
        self.error("conflict",lambda:self.folder("example"))
        with patch.object(ls,"MAX_FOLDERS",1):
            self.error("limit",lambda:self.folder("Another"))
        f=self.store.list(A)["folders"][0]
        self.item(f)
        with patch.object(ls,"MAX_ITEMS",1):
            self.error("limit",lambda:self.item(f))
    def test_private_storage_symlink_or_permissions_fail_closed(self):
        symlink=self.path.parent/"alias.sqlite";symlink.symlink_to(self.path)
        self.error("invalid_storage",lambda:ls.LearningStore(symlink))
        self.path.chmod(0o644)
        self.error("invalid_storage",lambda:self.store.list(A))
    def test_default_off_binding_and_trusted_request_context(self):
        from learning_binding import bind_learning
        self.assertIsNone(bind_learning())
        self.error("unauthorized",lambda:bind_learning(self.path))
        current=[replace(A,transport="cookie")]
        bound=bind_learning(self.path,verified_context_supplier=lambda:current[0])
        self.assertEqual(bound.list()["reason"],"unauthorized")
        self.assertEqual(bound.prepare("create_folder",{"title":"No ambient cookies"},"req")["reason"],"unauthorized")
        current[0]=A
        prepared=bound.prepare("create_folder",{"title":"Confirmed example"},"request-bound")
        self.assertEqual(bound.list()["folders"],[])
        receipt=bound.commit("create_folder",{"title":"Confirmed example"},"request-bound",prepared["confirmation"])
        self.assertEqual(receipt["status"],"created")
        self.assertEqual(bound.list()["folders"][0]["title"],"Confirmed example")
    def test_concurrent_same_confirmation_creates_exactly_one(self):
        p={"title":"Concurrent example"};req="same";x=self.store.prepare(A,"create_folder",p,req)
        def call(_):return self.store.commit(A,"create_folder",p,req,x["confirmation"])
        with ThreadPoolExecutor(max_workers=2) as e:outputs=list(e.map(call,(1,2)))
        self.assertEqual(sorted(o["status"] for o in outputs),["already_committed","created"])
        self.assertEqual(len(self.store.list(A)["folders"]),1)
if __name__=="__main__":main()
