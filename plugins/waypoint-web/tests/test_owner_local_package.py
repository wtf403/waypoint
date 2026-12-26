"""Public tests use only invalid/noninstallable in-memory fixtures."""
import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import owner_local_package as p
class OwnerLocalTests(unittest.TestCase):
    def test_ci_guard(self):
        for k in ('CI','GITHUB_ACTIONS','GITHUB_WORKSPACE','GITHUB_EVENT_PATH'):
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
if __name__=='__main__':unittest.main()
