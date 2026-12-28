"""Fictional two-surface protocol over the existing real private SQLite type."""
from dataclasses import replace
from pathlib import Path
import json
import os
from tempfile import TemporaryDirectory
import unittest
from learning_store import LearningStore, VerifiedOwnerContext, READ, WRITE, LearningError
from snapshot import read_snapshot

A=VerifiedOwnerContext("fixture-owner-a","fixture-session-web",frozenset((READ,)),True,True,transport="mcp-bearer")
B=replace(A,session_ref="fixture-session-second-surface")
OTHER=replace(A,owner_ref="fixture-owner-b")
# Exact existing validated owner-confirmation context, not a native bearer.
FORM=VerifiedOwnerContext(A.owner_ref,"fixture-confirmation",frozenset((READ,WRITE)),True,True,True,False,transport="owner-confirmation")

class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.chmod(self.tmp.name,0o700)
        self.now=1766678400
        self.store=LearningStore(Path(self.tmp.name).resolve()/"fixture.sqlite",clock=lambda:self.now)
    def commit(self,ctx,action,payload,request):
        proposed=self.store.prepare(ctx,action,payload,request)
        return proposed,self.store.commit(ctx,action,payload,request,proposed["confirmation"])
    def read(self,ctx=A,cursor=None):
        return read_snapshot(self.store,ctx,cursor)
    def test_empty_and_conditional_result(self):
        first=self.read()
        self.assertEqual((first["status"],first["folders"],first["items"]),("ready",[],[]))
        self.now+=10
        next=self.read(cursor=first["cursor"])
        self.assertEqual(next["status"],"unchanged")
        self.assertEqual(set(next),{"status","schemaVersion","kind","cursor","observedAt","expiresInMs"})
        self.assertNotEqual(next["observedAt"],first["observedAt"])
    def test_confirmed_create_seen_from_both_independent_sessions(self):
        oldA=self.read();oldB=self.read(B)
        proposed=self.store.prepare(FORM,"create_folder",{"title":"Fictional study"},"same-req")
        self.assertEqual(self.read(B,oldB["cursor"])["status"],"unchanged")
        result=self.store.commit(FORM,"create_folder",{"title":"Fictional study"},"same-req",proposed["confirmation"])
        first=self.read(A,oldA["cursor"]);second=self.read(B,oldB["cursor"])
        self.assertEqual(first["status"],"ready")
        self.assertEqual(first["folders"],second["folders"])
        self.assertEqual(first["folders"],[result["folder"]])
        self.assertNotEqual(first["cursor"],second["cursor"])
    def test_exact_request_replay_does_not_change_cursor_or_duplicate(self):
        p={"title":"Fictional"};prepared,result=self.commit(FORM,"create_folder",p,"stable-request")
        prior=self.read()
        again=self.store.commit(FORM,"create_folder",p,"stable-request",prepared["confirmation"])
        self.assertEqual(again["status"],"already_committed")
        self.assertEqual(self.read(cursor=prior["cursor"])["status"],"unchanged")
        self.assertEqual(len(self.read()["folders"]),1)
    def test_versioned_conflict_no_stale_overwrite(self):
        _,create=self.commit(FORM,"create_folder",{"title":"Fictional"},"create")
        # Store supports a distinct explicitly verified submit authority; the
        # deployed UI does not expose rename/write. Fictional test only.
        author=replace(A,scopes=frozenset((READ,WRITE)),explicit_user_submit=True)
        folder=create["folder"];payload={"folderId":folder["id"],"title":"Updated","expectedVersion":folder["version"]}
        prior=self.read(B)
        self.commit(author,"rename_folder",payload,"rename")
        updated=self.read(B,prior["cursor"])
        self.assertEqual(updated["folders"][0]["version"],1)
        with self.assertRaises(LearningError) as err:self.commit(author,"rename_folder",{**payload,"title":"Stale"},"rename-stale")
        self.assertEqual(err.exception.code,"conflict")
        self.assertEqual(self.read(B,updated["cursor"])["status"],"unchanged")
    def test_item_appears_and_owner_isolation(self):
        _,new=self.commit(FORM,"create_folder",{"title":"Fictional"},"folder")
        self.commit(FORM,"create_item",{"folderId":new["folder"]["id"],"kind":"link","title":"Fictional resource","url":"https://example.invalid/resource"},"item")
        a=self.read();b=self.read(OTHER,a["cursor"])
        self.assertEqual(len(a["items"]),1)
        self.assertEqual((b["status"],b["folders"],b["items"]),("ready",[],[]))
        self.assertNotEqual(b["cursor"],a["cursor"])
    def test_wrong_session_cursor_invalidated(self):
        a=self.read();b=self.read(B,a["cursor"])
        self.assertEqual(b["status"],"ready")
        self.assertNotEqual(a["cursor"],b["cursor"])
    def test_prefixed_native_widget_scope_not_authorized(self):
        a=self.read()
        for denied in (replace(A,scopes=frozenset({"widget.stats.read"})),replace(A,transport="native-apple"),replace(A,request_bound=False),replace(A,authenticated=False),FORM):
            denied_result=self.read(denied,a["cursor"])
            self.assertEqual(denied_result,{"schemaVersion":1,"kind":"waypoint.learning.snapshot","status":"unavailable"})
    def test_confirmed_delete_removes_rows_and_invalidates_prior_cache(self):
        author=replace(A,scopes=frozenset((READ,WRITE)),explicit_user_submit=True,destructive_confirmed=True)
        _,new=self.commit(FORM,"create_folder",{"title":"Fictional"},"create")
        initial=self.read(B)
        self.commit(author,"delete_folder",{"folderId":new["folder"]["id"],"expectedVersion":0},"delete")
        updated=self.read(B,initial["cursor"])
        self.assertEqual((updated["status"],updated["folders"],updated["items"]),("ready",[],[]))
    def test_invalid_cursor_generic_unavailable(self):
        for bad in ("",123,"F"*64,"0"*65):self.assertEqual(self.read(cursor=bad)["status"],"unavailable")
    def test_no_new_table_and_private_identifiers_not_returned(self):
        r=self.read()
        self.assertNotIn(A.owner_ref,json.dumps(r))
        self.assertNotIn(A.session_ref,json.dumps(r))
        # No auth or storage schema change for snapshot revalidation.
        import sqlite3
        with sqlite3.connect(Path(self.tmp.name)/"fixture.sqlite") as db:
            self.assertEqual({x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")},{"learning_folders","learning_items","learning_intents","learning_receipts"})

if __name__=="__main__":unittest.main()
