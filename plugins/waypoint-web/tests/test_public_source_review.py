import hashlib,io, json,sys,tempfile, unittest,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import public_source_review as p
class SourceReview(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        self.files={n:(root/n).read_bytes() for n in p.FILES}
    def test_exact_and_reproducible_noninstallable_source(self):
        p.check_files(self.files)
        commit='0'*39+'1'
        one=p.archive(self.files,commit);self.assertEqual(one,p.archive(self.files,commit))
        with zipfile.ZipFile(io.BytesIO(one)) as z:
            receipt=json.loads(z.read(p.RECEIPT))
            self.assertIs(receipt['installable_chatgpt_plugin'],False)
            self.assertEqual(set(receipt['files']),set(p.FILES))
            self.assertIn(p.REVIEW_ONLY,z.namelist())
            self.assertNotIn('.app.json',z.namelist())
            for n,b in self.files.items():
                self.assertEqual(hashlib.sha256(z.read('waypoint-public-source-review/'+n)).hexdigest(),receipt['files'][n])
    def test_unsafe_extra_paths_never_archived(self):
        for name in ('registration.json','.app.json','mcp.json','plugin.json','runtime/server.py','private.env','node_modules/x','dist/index.html'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                p.archive({**self.files,name:b'fictional'},'0'*39+'1')
    def test_recipient_identity_and_credentials_are_rejected(self):
        for value in ('asdk_app_'+'a'*32,'ghp_'+'b'*36,'-----BEGIN '+'PRIVATE KEY-----','alice'+'@fiction.invalid','/opt'+'/private'):
            with self.subTest(),self.assertRaises(ValueError):
                p.check_files({**self.files,'README.md':value.encode()})
    def test_example_cannot_claim_installable(self):
        descriptor=json.loads(self.files['manifest.example.json'])
        descriptor['installableChatGPTPlugin']=True
        with self.assertRaises(ValueError):p.check_files({**self.files,'manifest.example.json':json.dumps(descriptor).encode()})
    def test_actual_ci_owner_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            event=Path(tmp)/'event.json';base={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':p.PUBLIC_REPO,'GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'push','GITHUB_EVENT_PATH':str(event),'GITHUB_WORKSPACE':tmp}
            repo={'full_name':p.PUBLIC_REPO,'private':False,'visibility':'public'}
            event.write_text(json.dumps({'repository':repo,'ref':'refs/heads/main'}))
            self.assertEqual(p.verify_public_ci(base),Path(tmp))
            for change in ({'GITHUB_REPOSITORY':'fictional/other'},{'GITHUB_REF':'refs/heads/other'},{'GITHUB_EVENT_NAME':'workflow_dispatch'},{'GITHUB_ACTIONS':'false'}):
                with self.subTest(change=change),self.assertRaises(ValueError):p.verify_public_ci({**base,**change})
            event.write_text(json.dumps({'repository':{**repo,'private':True,'visibility':'private'},'ref':'refs/heads/main'}))
            with self.assertRaises(ValueError):p.verify_public_ci(base)
if __name__=='__main__':unittest.main()
