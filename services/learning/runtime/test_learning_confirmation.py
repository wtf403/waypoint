"""Fictional users, no network or owner data, private disposable SQLite only."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
from unittest.mock import patch
import os
import learning_store as ls
import learning_confirmation as lc

APP=lc.VerifiedAppProposalGrant("fixture-owner","fixture-app-session","fixture-chatgpt-client",
    frozenset((ls.READ,ls.WRITE)),1766678700,True)
BROWSER=lc.VerifiedBrowserOwner(APP.owner_ref,"fixture-browser-session",True)
OTHER=replace(BROWSER,owner_ref="fixture-other")
READ=ls.VerifiedOwnerContext(APP.owner_ref,APP.app_session_ref,frozenset((ls.READ,)),True,True,transport="mcp-bearer")
OWNER=replace(READ,scopes=frozenset((ls.READ,ls.WRITE)),explicit_user_submit=True,destructive_confirmed=True)

class ConfirmationTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name).resolve()/"learning.sqlite"
        os.chmod(path.parent,0o700)
        self.now=1766678400;self.allowed=True
        self.store=ls.LearningStore(path,clock=lambda:self.now)
        self.broker=self.new_broker()
    def new_broker(self):
        return lc.bind_confirmation(self.store,expected_client_ref=APP.client_ref,
             verify_current_write_consent=lambda owner,client,sid,browser:
                 self.allowed and (owner,client,sid)==(APP.owner_ref,APP.client_ref,APP.app_session_ref),
             clock=lambda:self.now)
    def prepare(self,title="Coursework",request="fixture-request",action="create_folder",payload=None,grant=APP):
        return self.broker.prepare_create(grant,action,{"title":title} if payload is None else payload,request)
    def selector(self,result):return result["confirmationUrl"].split("/")[-1]
    def view(self,prepared,owner=BROWSER):return self.broker.view(self.selector(prepared),owner)
    def submit(self,prepared,view,owner=BROWSER,**overrides):
        args={"origin":lc.ORIGIN,"content_type":"application/x-www-form-urlencoded",
              "fields":{"decision":"confirm","csrf":view["csrf"]}}
        args.update(overrides)
        return self.broker.confirm(self.selector(prepared),owner,**args)
    def error(self,code,fn):
        with self.assertRaises(ls.LearningError) as result:fn()
        self.assertEqual(result.exception.code,code)
    def existing_folder(self):
        p=self.prepare("Library","folder-request");return self.submit(p,self.view(p))["receipt"]["resourceId"]
    def test_default_off_and_prepare_is_not_a_mutation(self):
        self.assertIsNone(lc.bind_confirmation())
        p=self.prepare();self.assertEqual(p["status"],"confirmation_required")
        self.assertEqual(p,self.prepare())
        self.assertEqual(self.store.list(READ)["folders"],[])
        self.assertNotIn("Coursework",p["confirmationUrl"])
        self.error("request_conflict",lambda:self.prepare("Different"))
        f=self.view(p);self.assertEqual(f["preview"],{"title":"Coursework"})
        self.assertEqual(self.store.list(READ)["folders"],[])
    def test_exact_owner_app_write_consent_and_create_only(self):
        for grant in (replace(APP,scopes=frozenset((ls.READ,))),replace(APP,client_ref="wrong"),
                      replace(APP,expires_at=self.now),replace(APP,verified_app_bearer=False),
                      {"owner_ref":APP.owner_ref,"verified_app_bearer":True}):
            self.error("unauthorized",lambda:self.prepare(grant=grant))
        for action in ("delete_folder","rename_folder","update_item","bulk"):
            self.error("invalid",lambda:self.prepare(action=action))
        p=self.prepare()
        for owner in (OTHER,replace(BROWSER,verified_github_owner=False),{"owner_ref":APP.owner_ref}):
            with self.assertRaises(ls.LearningError):self.view(p,owner)
        v=self.view(p)
        self.allowed=False
        self.error("unauthorized",lambda:self.submit(p,v))
        self.assertEqual(self.store.list(READ)["folders"],[])
    def test_csrf_origin_session_and_exact_form(self):
        p=self.prepare();old=self.view(p);v=self.view(p)
        self.error("unauthorized",lambda:self.submit(p,old))
        self.error("unauthorized",lambda:self.submit(p,v,replace(BROWSER,browser_session_ref="different")))
        self.error("unauthorized",lambda:self.submit(p,v,origin="https://example.com"))
        self.error("unauthorized",lambda:self.submit(p,v,content_type="application/json"))
        self.error("invalid",lambda:self.submit(p,v,fields={"csrf":v["csrf"],"decision":"confirm","title":"forged"}))
        self.assertEqual(self.store.list(READ)["folders"],[])
    def test_confirm_exact_once_and_recover_same_receipt(self):
        p=self.prepare();v=self.view(p);result=self.submit(p,v)
        self.assertEqual(result["status"],"created")
        self.assertEqual(self.store.list(READ)["folders"][0]["title"],"Coursework")
        self.assertEqual(self.submit(p,v),{"status":"already_committed","receipt":result["receipt"]})
        self.assertEqual(self.prepare(),{"status":"already_committed","receipt":result["receipt"]})
        self.assertNotIn("Coursework",repr(self.broker._proposals))
        # A fresh proposal after a worker restart still cannot repeat the write.
        self.broker=self.new_broker()
        p2=self.prepare();v2=self.view(p2);r2=self.submit(p2,v2)
        self.assertEqual(result["receipt"],r2["receipt"])
        self.assertEqual(len(self.store.list(READ)["folders"]),1)
    def test_expiry_cancel_and_current_grant_failure(self):
        p=self.prepare();v=self.view(p)
        self.now+=lc.TTL
        self.error("unavailable",lambda:self.submit(p,v))
        self.now-=lc.TTL
        self.assertEqual(self.submit(p,v,fields={"decision":"cancel","csrf":v["csrf"]}),{"status":"cancelled"})
        self.error("unavailable",lambda:self.submit(p,v))
        p=self.prepare();v=self.view(p)
        with patch.object(self.broker,"_verify",side_effect=RuntimeError()):
            self.error("unauthorized",lambda:self.submit(p,v))
        self.assertEqual(self.store.list(READ)["folders"],[])
    def test_course_and_link_selected_folder_only(self):
        folder=self.existing_folder()
        for kind in ("course","link"):
            payload={"folderId":folder,"kind":kind,"title":"Fictional "+kind,"url":"https://example.com/study"}
            p=self.prepare(request=kind,action="create_item",payload=payload);v=self.view(p)
            self.assertEqual(v["folderTitle"],"Library")
            self.assertEqual(self.submit(p,v)["status"],"created")
        self.assertEqual({r["kind"] for r in self.store.list(READ)["items"]},{"course","link"})
        other=replace(OWNER,owner_ref="fixture-other")
        p0=self.store.prepare(other,"create_folder",{"title":"Other"},"foreign")
        foreign=self.store.commit(other,"create_folder",{"title":"Other"},"foreign",p0["confirmation"])["folder"]["id"]
        self.error("not_found",lambda:self.prepare(action="create_item",payload={"folderId":foreign,"kind":"link","title":"Foreign","url":"https://example.com"}))
    def test_folder_version_change_requires_new_confirmation(self):
        folder=self.existing_folder()
        p=self.prepare(action="create_item",payload={"folderId":folder,"kind":"course","title":"Course","url":"https://example.com"})
        v=self.view(p)
        changed={"folderId":folder,"title":"Different","expectedVersion":0}
        q=self.store.prepare(OWNER,"rename_folder",changed,"rename")
        self.store.commit(OWNER,"rename_folder",changed,"rename",q["confirmation"])
        self.error("conflict",lambda:self.submit(p,v))
        self.assertEqual(self.store.list(READ)["items"],[])
    def test_page_is_script_free_and_escapes_inert_metadata(self):
        folder=self.existing_folder()
        p=self.prepare(action="create_item",payload={"folderId":folder,"kind":"course","title":"<script>fake</script>","url":"https://example.com/?a=1&b=2"})
        html=lc.render_confirmation(self.view(p))
        self.assertNotIn("<script>",html);self.assertIn("&lt;script&gt;",html)
        self.assertIn("a=1&amp;b=2",html);self.assertNotIn("href=",html)
        self.assertIn('method="post"',html);self.assertIn("frame-ancestors 'none'",lc.HEADERS["content-security-policy"])
    def test_uncertain_storage_retry_consumes_form_and_reproposal_is_bound(self):
        p=self.prepare();v=self.view(p)
        with patch.object(self.store,"commit",side_effect=RuntimeError("fictional")):
            with self.assertRaises(RuntimeError):self.submit(p,v)
        self.error("unavailable",lambda:self.submit(p,v))
        self.error("request_conflict",lambda:self.prepare("Different"))
        self.assertEqual(self.store.list(READ)["folders"],[])
        p2=self.prepare();self.assertNotEqual(self.selector(p),self.selector(p2))
        self.assertEqual(self.submit(p2,self.view(p2))["status"],"created")
    def test_direct_cookie_or_confirmation_context_cannot_read_or_rename(self):
        for transport in ("cookie","owner-confirmation"):
            context=replace(OWNER,transport=transport)
            self.error("unauthorized",lambda:self.store.list(context))
            self.error("unauthorized",lambda:self.store.prepare(context,"rename_folder",{"folderId":"fixture","title":"x","expectedVersion":0},"rename"))
if __name__=="__main__":main()
