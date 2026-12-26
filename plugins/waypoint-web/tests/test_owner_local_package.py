"""Offline native Connect-only packaging; fixtures cannot be real installers."""
import datetime as dt,hashlib,io,json,os,pathlib,struct,subprocess,sys,tempfile,unittest,zipfile,zlib
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import owner_local_package as p

MARKER='OFFLINE_NONINSTALLABLE'
def icon(extra=b'',edge=48):
 def chunk(t,b):return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b)&0xffffffff)
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',edge,edge,8,6,0,0,0))+extra+chunk(b'IDAT',zlib.compress((b'\0'+b'\0\xff\0\xff'*edge)*edge))+chunk(b'IEND',b'')
def review(**changes):
 base={'app_id':MARKER,'endpoint':'https://fixture.invalid/mcp','resource':'https://fixture.invalid/mcp',
 'slug':'waypoint','version':'0.0.1','repository':p.REPOSITORY,'reviewed_at_utc':dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
 'package_format':p.FORMAT,'profile_state':'configured','distribution_scope':'authorized-recipients','recipient_authentication_state':'pending','user_oauth_consent_verified':False,
 'sidebar_resource_uri':'ui://fixture/diagnostic.html','sidebar_tool_name':p.GLOBAL_OPENER,'sidebar_entrypoint':'global','scopes':[p.CANONICAL_READ_SCOPE],'icon_sha256':p.sha(icon()),**dict.fromkeys(p.FLAGS,True)}
 return {**base,**changes}
def fictional_id_only(x):
 if x!=MARKER:raise ValueError('Only impossible fixture marker')
 return x
def fictional_endpoint_only(x):return x=='https://fixture.invalid/mcp'

class ConnectOnlyTests(unittest.TestCase):
 def verified_fixture(self,value):
    with patch.object(p,'normalize_app_id',side_effect=fictional_id_only),patch.object(p,'canonical_https_mcp',side_effect=fictional_endpoint_only):
        return p.validate_receipt(value,with_digest=False)
 def test_no_real_app_or_endpoint_fixture_may_pass_actual_gate(self):
    with self.assertRaises(ValueError):p.validate_receipt(review(),with_digest=False)
    self.assertFalse(p.canonical_https_mcp('https://fixture.invalid/mcp'))
    for value in ('https://example.com/mcp','https://test.local/mcp','http://service.invalid/mcp','https://service.invalid/mcp?token=x'):
        self.assertFalse(p.canonical_https_mcp(value))
 def test_exact_native_four_file_memory_shape_no_direct_or_skills(self):
    value=self.verified_fixture(review());files=p.entries(value,icon());self.assertEqual(set(files),p.MEMBERS)
    with zipfile.ZipFile(io.BytesIO(p.zip_bytes(files))) as z:
        self.assertEqual(z.namelist(),sorted(p.MEMBERS));root=json.loads(z.read('plugin.json'));overlay=json.loads(z.read('.codex-plugin/plugin.json'));app=json.loads(z.read('.app.json'))
        self.assertEqual(root['name'],overlay['name']);self.assertEqual(root['version'],overlay['version']);self.assertEqual(root['extensions']['com.openai']['interface']['logo'],'./assets/icon.png');self.assertEqual(root['extensions']['com.openai']['interface']['composerIcon'],'./assets/icon.png');self.assertEqual(overlay['interface']['logo'],'./assets/icon.png');self.assertEqual(overlay['interface']['composerIcon'],'./assets/icon.png');self.assertEqual(z.read('assets/icon.png'),icon());self.assertEqual(app['apps']['waypoint'],{'id':MARKER,'required':True})
        self.assertNotIn('mcp.json',z.namelist());self.assertNotIn('skills',root);self.assertNotIn('mcpServers',overlay)
        self.assertEqual(root['extensions']['com.openai']['apps'],overlay['apps']);self.assertEqual(root['description'],overlay['description']);self.assertEqual(overlay['interface']['category'],'Other');self.assertEqual(overlay['interface']['capabilities'],[]);self.assertEqual(overlay['keywords'],[]);self.assertIsNone(overlay['interface']['defaultPrompt'])
    self.assertEqual(p.zip_bytes(files),p.zip_bytes(p.entries(value,icon())))
 def test_every_actual_required_review_and_configured_scope_flag(self):
    for k in p.FLAGS:
        for bad in (False,'true',1):
            with self.subTest(k=k),self.assertRaises(ValueError):self.verified_fixture(review(**{k:bad}))
    for field,bad in [('profile_state','setup-pending'),('recipient_authentication_state','connected'),('user_oauth_consent_verified',True),('user_oauth_consent_verified',0),('user_oauth_consent_verified','false'),('repository','fictional/other'),('package_format','old-3-member'),('slug','firepoint'),('sidebar_entrypoint','thread'),('sidebar_tool_name','life_os.read'),('sidebar_tool_name','other.open'),('scopes',['offline_access']),('scopes',['waypoint.mcp.read']),('scopes',['fictional.read']),('scopes',['repo.read']),('scopes',['fictional.read','fictional.write']),('resource','https://different.invalid/mcp')]:
        with self.subTest(field=field),self.assertRaises(ValueError):self.verified_fixture(review(**{field:bad}))
 def test_old_receipt_extra_field_and_stale_reviews_refused(self):
    for v in ({k:x for k,x in review().items() if k!='connect_action_available_reviewed'},{k:x for k,x in review().items() if k!='user_oauth_consent_verified'},{k:x for k,x in review().items() if k!='sidebar_tool_name'},review(oauth_connection_verified=True),review(reviewed_at_utc=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=91)).strftime('%Y-%m-%dT%H:%M:%SZ'))):
        with self.assertRaises(ValueError):self.verified_fixture(v)
 def test_four_member_hash_binding_and_icon_rights(self):
    value=self.verified_fixture(review());files=p.entries(value,icon());h=p.reviewed_digest(value,files)
    for name in files:self.assertNotEqual(h,p.reviewed_digest(value,{**files,name:files[name]+b'fixture drift'}))
    for field in ('repository','app_id','icon_sha256','reviewed_at_utc','sidebar_tool_name','sidebar_resource_uri','sidebar_entrypoint'):
        self.assertNotEqual(h,p.reviewed_digest({**value,field:'fictional differ'},files))
    with self.assertRaises(ValueError):p.approved_icon(icon(),p.sha(b'wrong'))
 def test_icon_reject_text_metadata_or_invalid_pixel_stream(self):
    body=b'fictional metadata';kind=b'tEXt';extra=struct.pack('>I',len(body))+kind+body+struct.pack('>I',zlib.crc32(kind+body)&0xffffffff);raw=icon(extra)
    with self.assertRaises(ValueError):p.approved_icon(raw,p.sha(raw))
    raw=icon()[:-1]
    with self.assertRaises(ValueError):p.approved_icon(raw,p.sha(raw))
    self.assertEqual(p.approved_icon(icon(),p.sha(icon())),icon())
    undersized=icon(edge=32)
    with self.assertRaises(ValueError):p.approved_icon(undersized,p.sha(undersized))
 def test_owner_local_ci_and_private_boundary_before_receipt(self):
    for k in ('CI','GITHUB_ACTIONS','GITHUB_WORKSPACE','RUNNER_TEMP','GITHUB_REPOSITORY'):
        with self.subTest(k=k),self.assertRaises(ValueError):p.forbid_ci({k:''})
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d)/'checkout';root.mkdir()
        private=pathlib.Path(d)/'private';private.mkdir(mode=0o700);f=private/'receipt';f.write_text('{}');f.chmod(0o600)
        self.assertEqual(p.read_private(root,f,8192),b'{}');f.chmod(0o644)
        with self.assertRaises(ValueError):p.read_private(root,f,8192)
        f.chmod(0o600);(root/'receipt').write_text('{}')
        with self.assertRaises(ValueError):p.read_private(root,root/'receipt',8192)
        l=private/'link';l.symlink_to(f)
        with self.assertRaises(ValueError):p.read_private(root,l,8192)
        (private/'.git').mkdir()
        with self.assertRaises(ValueError):p.read_private(root,f,8192)
 def test_actual_owner_local_build_bad_receipt_or_digest_never_emits_fake_zip(self):
    with tempfile.TemporaryDirectory() as d:
        root=pathlib.Path(d)/'repo';root.mkdir();subprocess.run(['git','init','-q',str(root)],check=True)
        subprocess.run(['git','-C',str(root),'remote','add','origin','https://github.com/wtf403/waypoint.git'],check=True)
        plugin=root/'plugins/waypoint-web';plugin.mkdir(parents=True);private=pathlib.Path(d)/'private';private.mkdir(mode=0o700)
        receipt=private/'receipt';png=private/'icon.png';png.write_bytes(icon());png.chmod(0o600)
        receipt.write_text(json.dumps({**review(),p.DIGEST:'f'*64}));receipt.chmod(0o600);out=private/'out';out.mkdir(mode=0o700)
        with patch.dict(os.environ,{'PATH':os.environ.get('PATH','/usr/bin:/bin')},clear=True),patch.object(p,'write_pair',side_effect=AssertionError('must not emit fake archive')):
            with self.assertRaises(ValueError):p.build(plugin,receipt,png,out)
            with patch.object(p,'normalize_app_id',side_effect=fictional_id_only),patch.object(p,'canonical_https_mcp',side_effect=fictional_endpoint_only):
                with self.assertRaises(ValueError):p.build(plugin,receipt,png,out)
        self.assertEqual(list(out.iterdir()),[])
        # A pre-supersession receipt rehashed without the new explicit false
        # field is still structurally ineligible, even with patched markers.
        stale={k:v for k,v in review().items() if k!='user_oauth_consent_verified'}
        old_hash=p.sha(p.json_bytes({'review':stale,'members_sha256':{k:p.sha(v) for k,v in p.entries(self.verified_fixture(review()),icon()).items()}}))
        with patch.object(p,'normalize_app_id',side_effect=fictional_id_only),patch.object(p,'canonical_https_mcp',side_effect=fictional_endpoint_only):
            with self.assertRaises(ValueError):p.validate_receipt({**stale,p.DIGEST:old_hash})
        # Verify the actual digest-bound build reaches only an in-memory sink
        # when explicit validators are replaced with impossible test markers.
        value=review();bound=p.reviewed_digest(self.verified_fixture(value),p.entries(self.verified_fixture(value),icon()))
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)/'repo';root.mkdir();subprocess.run(['git','init','-q',str(root)],check=True)
            subprocess.run(['git','-C',str(root),'remote','add','origin','https://github.com/wtf403/waypoint.git'],check=True)
            plugin=root/'plugins/waypoint-web';plugin.mkdir(parents=True);private=pathlib.Path(d)/'private';private.mkdir(mode=0o700)
            receipt=private/'receipt';png=private/'icon.png';png.write_bytes(icon());png.chmod(0o600)
            receipt.write_text(json.dumps({**value,p.DIGEST:bound}));receipt.chmod(0o600);out=private/'out';out.mkdir(mode=0o700)
            with patch.dict(os.environ,{'PATH':os.environ.get('PATH','/usr/bin:/bin')},clear=True),patch.object(p,'normalize_app_id',side_effect=fictional_id_only),patch.object(p,'canonical_https_mcp',side_effect=fictional_endpoint_only),patch.object(p,'write_pair') as memory_sink,patch('builtins.print'):
                p.build(plugin,receipt,png,out)
                memory_sink.assert_called_once()
                self.assertEqual(memory_sink.call_args.args[0],out)
                with zipfile.ZipFile(io.BytesIO(memory_sink.call_args.args[1])) as z:self.assertEqual(z.namelist(),sorted(p.MEMBERS))
            self.assertEqual(list(out.iterdir()),[])
if __name__=='__main__':unittest.main()
