"""Public tests use only invalid/noninstallable in-memory fixtures."""
import datetime,io,json,re,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import owner_local_package as p
class OwnerLocalTests(unittest.TestCase):
    def test_ci_guard(self):
        for k in ('CI','GITHUB_ACTIONS','GITHUB_WORKSPACE','GITHUB_EVENT_PATH','GITHUB_RUN_ID','GITHUB_REPOSITORY','GITHUB_REF','RUNNER_TEMP'):
            for marker in ('fixture','',None):
                with self.subTest(k=k,marker=marker),self.assertRaises(ValueError):p.forbid_ci({k:marker})
        p.forbid_ci({})
    def test_canonical_https_mcp_is_syntax_only(self):
        self.assertTrue(p.canonical_https_mcp('https://fixture.example.invalid/mcp'))
        self.assertTrue(p.canonical_https_mcp('https://example.invalid/mcp'))
        for bad in (None,'','http://example.invalid/mcp','https://example.invalid','https://example.invalid/mcp/',
                    'https://example.invalid/nested/mcp','https://example.invalid/mcp?test=fixture',
                    'https://example.invalid/mcp#fragment','https://u:p'+'@example.invalid/mcp',
                    'https://example.invalid:443/mcp','https://example.invalid:bad/mcp',
                    'https://-bad.example/mcp','https://localhost/mcp','https://machine.local/mcp',
                    'https://'+'127.'+'0.0.1/mcp','https://[::1]/mcp','https://example.invalid./mcp',
                    'https://example.invalid/mcp?',' https://example.invalid/mcp','https://example.invalid\\mcp',
                    'https://Example.invalid/mcp','https://%65xample.invalid/mcp'):
            with self.subTest(url=bad):self.assertFalse(p.canonical_https_mcp(bad))
    def test_private_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            b=Path(temporary).resolve();repo=b/'public';repo.mkdir();out=b/'private';out.mkdir(mode=0o700)
            receipt=out/'receipt.json';receipt.write_text('{}');receipt.chmod(0o600)
            self.assertEqual(p.private_regular(repo,receipt),receipt)
            self.assertEqual(p.private_directory(repo,out),out)
            with self.assertRaises(ValueError):p.outside_repo(repo,repo/'anything')
            other=b/'other-worktree';other.mkdir();(other/'.git').mkdir()
            with self.assertRaises(ValueError):p.outside_repo(repo,other/'receipt.json')
            receipt.chmod(0o644)
            with self.assertRaises(ValueError):p.private_regular(repo,receipt)
            link=b/'link';link.symlink_to(out,target_is_directory=True)
            with self.assertRaises(ValueError):p.private_directory(repo,link)
    def test_deliberate_noninstallable_fixture_rejected(self):
        fake={k:True for k in p.FIELDS};fake.update({"registered_app_technical_id":"fixture-not-installable","registered_mcp_url":"https://fixture.example.invalid/mcp",
            "verified_at_utc":"2026-01-01T00:00:00Z","existing_package_slug":"fixture","package_version":"0.0.0",
            "description":"NONINSTALLABLE synthetic fixture","reviewed_text_sha256":{n:'0'*64 for n in p.TEXT}})
        with self.assertRaises(ValueError):p.validate_receipt(fake)
        with self.assertRaises(ValueError):p.unique([('field',1),('field',2)])
    def test_primitive_uses_only_exact_in_memory_members(self):
        docs={"existing_package_slug":"fixture","package_version":"0.0.0","description":"NONINSTALLABLE synthetic fixture"}
        files={n:b"NONINSTALLABLE synthetic test" for n in p.TEXT}
        a=p.wrapper_bytes(docs,"fixture-not-installable",files)
        self.assertEqual(a,p.wrapper_bytes(docs,"fixture-not-installable",files))
        with self.assertRaises(ValueError):p.wrapper_bytes(docs,"fixture-not-installable",{**files,'runtime/server.py':b'fixture'})
        # Deliberate invalid fixture only; never write this ZIP or register a plugin.

    def pending_fixture(self):
        return {**dict.fromkeys(p.WEB_PENDING_FLAGS,True), "same_account_verified":True,
            "package_metadata_approved":True,"skills_approved":True,
            "registered_app_technical_id":"fixture-not-installable","registered_mcp_url":"https://fixture.example.invalid/mcp",
            "verified_at_utc":(datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "existing_package_slug":"fixture","package_version":"0.0.0",
            "description":"NONINSTALLABLE synthetic fixture","reviewed_text_sha256":{n:'0'*64 for n in p.TEXT},
            "review_stage":p.WEB_PENDING}

    def test_registered_pending_requires_actual_reference_and_sidebar_profile_not_recipient_oauth(self):
        receipt=self.pending_fixture()
        self.assertNotIn("oauth_connection_verified",receipt)
        self.assertNotIn("read_only_scope_verified",receipt)
        with self.assertRaises(ValueError):p.validate_receipt(receipt,install_candidate=True,with_digest=False)
        self.assertFalse(p.pending_endpoint(receipt["registered_mcp_url"]))
        # Only impossible fixture ID/domain stubs; never create a syntactically
        # valid account app reference or test an actual registration.
        with patch.object(p,"APP_ID",re.compile(r"fixture-not-installable\Z")),patch.object(p,"pending_endpoint",return_value=True):
            self.assertEqual(p.validate_receipt(receipt,install_candidate=True,with_digest=False),"fixture-not-installable")
            with self.assertRaises(ValueError):p.validate_receipt(receipt)
            for key in p.WEB_PENDING_FLAGS:
                with self.subTest(key=key),self.assertRaises(ValueError):
                    p.validate_receipt({**receipt,key:False},install_candidate=True,with_digest=False)
            for change in ({"review_stage":"setup-pending"},{"same_account_verified":False},
                           {"oauth_connection_verified":True},{"read_only_scope_verified":True},
                           {"oauth_secret":"forbidden"},{"verified_at_utc":"2020-01-01T00:00:00Z"},
                           {"description":"x"*240}):
                with self.subTest(),self.assertRaises(ValueError):
                    p.validate_receipt({**receipt,**change},install_candidate=True,with_digest=False)

    def test_registered_pending_in_memory_mapping_and_digest_no_direct_mcp(self):
        receipt=self.pending_fixture();files={n:b"NONINSTALLABLE synthetic text" for n in p.TEXT}
        data=p.wrapper_bytes(receipt,"fixture-not-installable",files,install_candidate=True)
        self.assertEqual(data,p.wrapper_bytes(receipt,"fixture-not-installable",files,install_candidate=True))
        self.assertNotEqual(data,p.wrapper_bytes(receipt,"fixture-not-installable",files))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertEqual(set(z.namelist()),p.TEXT|{"plugin.json",".app.json"})
            self.assertIsNone(z.testzip())
            self.assertIn("OAuth",json.loads(z.read("plugin.json"))["description"])
            self.assertIn("pending",json.loads(z.read("plugin.json"))["description"])
            self.assertEqual(json.loads(z.read(".app.json")),{"apps":{"waypoint":{"id":"fixture-not-installable","required":True}}})
        digest=p.pending_review_digest(receipt,data)
        self.assertNotEqual(digest,p.pending_review_digest({**receipt,"description":"other synthetic"},data))
        self.assertNotEqual(digest,p.pending_review_digest(receipt,data+b"synthetic byte drift"))

    def test_registered_pending_ci_and_drift_refuse_before_output(self):
        plugin=Path(__file__).resolve().parents[1]
        with patch.dict(p.os.environ,{"GITHUB_RUN_ID":""},clear=True),patch.object(p,"read_pending_receipt") as read:
            with self.assertRaises(ValueError):p.build(plugin,Path("fictional"),None,install_candidate=True,review_hash=True)
            read.assert_not_called()
        receipt=self.pending_fixture();files={n:b"NONINSTALLABLE synthetic text" for n in p.TEXT}
        data=p.wrapper_bytes(receipt,"fixture-not-installable",files,install_candidate=True)
        receipt["reviewed_fields_sha256"]=p.pending_review_digest(receipt,data)
        with tempfile.TemporaryDirectory() as td,patch.dict(p.os.environ,{},clear=True), \
                patch.object(p,"APP_ID",re.compile(r"fixture-not-installable\Z")),patch.object(p,"pending_endpoint",return_value=True), \
                patch.object(p,"read_pending_receipt",return_value=receipt),patch.object(p,"text_files",return_value=files), \
                patch.object(p,"wrapper_bytes",side_effect=[data,data+b"fictional drift"]):
            with self.assertRaises(ValueError):p.build(plugin,Path("fictional"),Path(td),install_candidate=True)
            self.assertEqual(list(Path(td).iterdir()),[])
if __name__=='__main__':unittest.main()
