"""Tests for exact app-only deployment promotion & isolated staging. Fictional only."""
import io,json,os,stat,tempfile,unittest,zipfile,time,shutil
from pathlib import Path
from unittest.mock import patch
import plugin_release as release
import plugin_stage_receiver as receiver

HERE=Path(__file__).resolve().parent
COMMIT='a'*40
VERSION='0.2.8'
FILENAME='waypoint-fixture-v028-APP-ONLY-PROPOSAL.zip'
ICON=b'<svg xmlns="http://www.w3.org/2000/svg"/>'
HTML=b'<html><body>fictional reviewed UI</body></html>'
PRIOR='b'*64
OPERATOR='c'*64

def pieces(html=HTML,icon=ICON,version=VERSION):
    data={'app/index.html':html,'app/icon.svg':icon,'app.json':json.dumps(dict(route='life-os',server_name='life-os-preview',title='Waypoint',tool_name='life_os.open',resource_uri='ui://life-os-preview/today-v'+version,html_sha256=release.sha(html)),indent=2).encode()}
    data['SHA256SUMS']=''.join(release.sha(data[n])+'  '+n+'\n' for n in ('app.json','app/index.html','app/icon.svg')).encode()
    return data
def raw_zip(data,symlink=None,compression=zipfile.ZIP_STORED):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for n,v in sorted(data.items()):
            i=zipfile.ZipInfo(n,(1980,1,1,0,0,0));i.create_system=3
            i.external_attr=((stat.S_IFLNK if n==symlink else stat.S_IFREG)|0o644)<<16
            i.compress_type=compression
            z.writestr(i,v)
    return out.getvalue()
def intent(raw,html=HTML,version=VERSION,filename=FILENAME):
    return release.approved_intent(COMMIT,version,filename,release.sha(raw),release.sha(html),PRIOR,OPERATOR)
def pin(doc,now=100):
    return release.canonical(dict(intent=doc,approvedAt=now-10,expiresAt=now+90,ownerStageApprovalRef='fixture-approved'))

class ReleaseTests(unittest.TestCase):
    def test_exact_abi(self):
        raw=raw_zip(pieces());d=intent(raw)
        self.assertEqual(set(release.validate_archive(raw,d,release.sha(ICON))),release.ASSETS)
        self.assertRaises(ValueError,release.validate_archive,raw+b'x',d,release.sha(ICON))
    def test_forbidden_repository_and_component(self):
        raw=raw_zip(pieces());d=intent(raw)
        for edits in ({'repositoryId':1510627253},{'repository':'wtf403/waypoint'},{'component':'sync'},
                      {'repositoryId':'0'},{'version':'0.2.7'},{'sourceCommit':'main'},
                      {'packageFilename':'../../x.zip'},{'disposition':'active'}):
            with self.assertRaises(ValueError):release.validate_archive(raw,{**d,**edits},release.sha(ICON))
    def test_forbidden_entries_and_external_script(self):
        for data,symlink,compression in (
          ({**pieces(),'runtime/server.py':b'forbidden'},None,zipfile.ZIP_STORED),
          ({**pieces(),'../evil':b'forbidden'},None,zipfile.ZIP_STORED),
          (pieces(),'app/icon.svg',zipfile.ZIP_STORED),
          (pieces(),None,zipfile.ZIP_DEFLATED)):
            raw=raw_zip(data,symlink,compression)
            with self.assertRaises(ValueError):release.validate_archive(raw,intent(raw),release.sha(ICON))
        external=b'<html><script src="https://example.invalid/x.js"></script></html>'
        raw=raw_zip(pieces(external))
        with self.assertRaisesRegex(ValueError,'external'):release.validate_archive(raw,intent(raw,external),release.sha(ICON))
    def test_asset_version_manifest_mismatch(self):
        raw=raw_zip(pieces(icon=b'<svg>wrong</svg>'))
        with self.assertRaises(ValueError):release.validate_archive(raw,intent(raw),release.sha(ICON))
        raw=raw_zip(pieces(version='0.2.9'))
        with self.assertRaises(ValueError):release.validate_archive(raw,intent(raw),release.sha(ICON))
        p=pieces();p['SHA256SUMS']+=b'a'*64+b'  app.json\n'
        raw=raw_zip(p)
        with self.assertRaises(ValueError):release.validate_archive(raw,intent(raw),release.sha(ICON))
    def test_pinned_source_and_determinism(self):
        with tempfile.TemporaryDirectory() as td:
            outer=Path(td).resolve();root=outer/'repo';root.mkdir()
            (root/'sync').mkdir();shutil.copyfile(HERE.parent/'sync/layout.py',root/'sync/layout.py')
            for n,v in pieces().items():
                path=root/'plugin'/n;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(v)
            rebuilt=root/'plugin/web/apps-sdk-ui/Waypoint-Apps-SDK-UI.html';rebuilt.parent.mkdir(parents=True);rebuilt.write_bytes(HTML)
            outputs=[outer/'out1',outer/'out2'];raw=raw_zip(pieces());d=intent(raw)
            with patch.object(release,'ICON_SHA',release.sha(ICON)):
                # Default arg bound at import: explicit fixture-only icon validation.
                validate=release.validate_archive
                with patch.object(release,'validate_archive',lambda a,b:validate(a,b,release.sha(ICON))):
                    for out in outputs:out.mkdir();self.assertEqual(release.pack_source(root,out,d),d)
                    self.assertEqual((outputs[0]/FILENAME).read_bytes(),(outputs[1]/FILENAME).read_bytes())
                    self.assertEqual(raw,(outputs[0]/FILENAME).read_bytes())
                    with self.assertRaisesRegex(ValueError,'fresh'):release.pack_source(root,outputs[0],d)
                    rebuilt.write_bytes(b'wrong rebuilt UI')
                    other=outer/'other';other.mkdir()
                    with self.assertRaisesRegex(ValueError,'rebuilt UI'):release.pack_source(root,other,d)
                    self.assertEqual(list(other.iterdir()),[])
    def test_strict_json_duplicate(self):
        with self.assertRaises(ValueError):release.parse(b'{"x":1,"x":2}')

class StageTests(unittest.TestCase):
    def test_cli_root_or_wrong_command_cannot_open_pin(self):
        for uid,cmd in ((0,receiver.COMMAND),(123,"anything else")):
            with patch.object(receiver.os,"geteuid",return_value=uid),patch.dict(receiver.os.environ,{"SSH_ORIGINAL_COMMAND":cmd}),patch.object(receiver.sys,"argv",["receiver"]),patch.object(receiver,"protected_pin",side_effect=AssertionError("must not open pin")):
                with self.assertRaisesRegex(ValueError,"fixed stage command"):receiver.main()
    def test_oversized_stage_never_writes(self):
        raw=b"x"*(release.MAX_ARCHIVE+1);d=intent(raw)
        with tempfile.TemporaryDirectory() as td:
            incoming=Path(td).resolve()
            with self.assertRaises(ValueError):receiver.stage(raw,pin(d),incoming,now=100,icon_sha=release.sha(ICON))
            self.assertEqual(list(incoming.iterdir()),[])
    def test_exact_pin_and_no_clobber(self):
        raw=raw_zip(pieces());d=intent(raw)
        with tempfile.TemporaryDirectory() as td:
            incoming=Path(td).resolve();receipt=receiver.stage(raw,pin(d),incoming,now=100,icon_sha=release.sha(ICON))
            self.assertEqual(receipt['status'],'staged-not-activated')
            self.assertEqual(receipt['repositoryId'],release.REPOSITORY_ID)
            self.assertEqual(receipt['intentSha256'],release.sha(release.canonical(d)))
            stage=next(incoming.iterdir())
            self.assertEqual({p.name for p in stage.iterdir()},{FILENAME,'DEPLOYMENT-INTENT.json','STAGED-RECEIPT.json'})
            self.assertEqual((stage/FILENAME).read_bytes(),raw)
            self.assertEqual(release.parse((stage/'STAGED-RECEIPT.json').read_bytes()),receipt)
            with self.assertRaises(FileExistsError):receiver.stage(raw,pin(d),incoming,now=100,icon_sha=release.sha(ICON))
    def test_expired_and_wrong_pin_no_write(self):
        raw=raw_zip(pieces());d=intent(raw)
        with tempfile.TemporaryDirectory() as td:
            incoming=Path(td).resolve()
            for bad,now,blob in ((pin(d),191,raw),(pin(d),100,raw+b'x'),
                (pin({**d,'repositoryId':1510627253}),100,raw),
                (release.canonical({'intent':d}),100,raw)):
                with self.assertRaises(ValueError):receiver.stage(blob,bad,incoming,now=now,icon_sha=release.sha(ICON))
                self.assertEqual(list(incoming.iterdir()),[])
    def test_pin_changed_confirmation_no_write(self):
        raw=raw_zip(pieces());d=intent(raw)
        with tempfile.TemporaryDirectory() as td:
            incoming=Path(td).resolve()
            def changed():raise ValueError('staging pin changed')
            with self.assertRaises(ValueError):receiver.stage(raw,pin(d),incoming,now=100,icon_sha=release.sha(ICON),confirm=changed)
            self.assertEqual(list(incoming.iterdir()),[])
    def test_preexisting_symlink_transaction_denied(self):
        raw=raw_zip(pieces());d=intent(raw)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();incoming=root/'incoming';incoming.mkdir();outside=root/'outside';outside.mkdir()
            (incoming/('stage-'+VERSION+'-'+d['packageSha256'])).symlink_to(outside)
            with self.assertRaises(FileExistsError):receiver.stage(raw,pin(d),incoming,now=100,icon_sha=release.sha(ICON))
            self.assertEqual(list(outside.iterdir()),[])
if __name__=='__main__':unittest.main()
