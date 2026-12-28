from pathlib import Path
import hashlib
import importlib.util
import json
import shutil
import tempfile
import unittest
import zipfile

from package_review import pack

ROOT=Path(__file__).resolve().parents[1]
def sha(b): return hashlib.sha256(b).hexdigest()

class ReviewArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.outer=Path(self.temp.name)
        self.root=self.outer/'source'
        self.root.mkdir()
        script=ROOT/'sync/layout.py'
        target=self.root/'sync/layout.py';target.parent.mkdir()
        shutil.copyfile(script,target)
        spec=importlib.util.spec_from_file_location('fixture_layout',target);layout=importlib.util.module_from_spec(spec);spec.loader.exec_module(layout)
        self.layout=layout
        mapping=layout.mapping(sorted(layout.REQUIRED|{"runtime/progress_store.py","runtime/memory_preview.py","auth/notebook-activation.mjs"}))
        optional=sorted(layout.OPTIONAL_LEARNING|layout.OPTIONAL_HEALTH)
        for name in sorted(set(mapping.values())|set(optional)):
            self.write(name,b'fictional source fixture')
        html=b'<html><body>old fictional release</body></html>'
        desc=dict(layout.IDENTITY,resource_uri='ui://life-os-preview/today-v0.2.7',html_sha256=sha(html))
        self.write('plugin/app/index.html',html)
        self.write('plugin/app/icon.svg',b'<svg/>')
        self.write('plugin/app.json',json.dumps(desc).encode())
        self.write('plugin/SHA256SUMS',''.join(f'{sha((self.root/"plugin"/name).read_bytes())}  {name}\n' for name in layout.ASSETS[:-1]).encode())
        self.write('sync/source-provenance.json',b'{}')
        self.write(layout.META,json.dumps({'schemaVersion':3,'legacyToSource':mapping,'sourceOnly':optional}).encode())
        self.write('plugin/web/apps-sdk-ui/Waypoint-Apps-SDK-UI.html',b'<html><body>new fictional preview</body></html>')
        self.write('sync/auth/.env',b'fictional forbidden path not indexed')
        self.commit='a'*40
    def write(self,path,data):
        p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    def archive(self,module,label):
        p=self.outer/(label+'-REVIEW-ONLY.zip');r=pack(self.root,module,self.commit,p)
        self.assertEqual(r['archiveSha256'],sha(p.read_bytes()))
        return p
    def test_plugin_exact_entries_and_determinism(self):
        a=self.archive('plugin','a');b=self.archive('plugin','b')
        self.assertEqual(a.read_bytes(),b.read_bytes())
        with zipfile.ZipFile(a) as z:
            self.assertEqual(set(z.namelist()),{'preview/index.html','source-layout.json','REVIEW-MANIFEST.json'})
            m=json.loads(z.read('REVIEW-MANIFEST.json'))
            self.assertEqual(m['disposition'],'review-only-not-deployable')
            self.assertEqual(m['commit'],self.commit)
            self.assertEqual(m['files']['preview/index.html'],sha(z.read('preview/index.html')))
            self.assertNotIn('app.json',z.namelist())
    def test_sync_only_mapped_source_optional_list_included(self):
        p=self.archive('sync','a')
        with zipfile.ZipFile(p) as z:
            m=json.loads(z.read('REVIEW-MANIFEST.json'))
            self.assertEqual(m['sourceOnly'],[])
            self.assertEqual(set(z.namelist()),set(m['files'])|{'REVIEW-MANIFEST.json'})
            self.assertTrue(all(name.startswith('sync/') for name in m['files']))
            self.assertNotIn('sync/auth/.env',z.namelist())
            for n,h in m['files'].items():self.assertEqual(sha(z.read(n)),h)
    def test_independent_service_owner_package_and_parked_source(self):
        cases={'habits':'habits/runtime/progress_store.py','memory':'memory/runtime/memory_preview.py',
               'notebook':'notebook/auth/notebook-activation.mjs','learning':'learning/snapshot/snapshot.py',
               'health':'health/binding.py'}
        for service,path in cases.items():
            result=self.archive(service,service)
            with zipfile.ZipFile(result) as z:
                m=json.loads(z.read('REVIEW-MANIFEST.json'))
                self.assertEqual(m['privateRepositoryId'],0)
                self.assertIn(path,z.namelist())
                self.assertTrue(all(n.startswith(service+'/') for n in m['files']))
                self.assertTrue(all(n.startswith(service+'/') for n in m['sourceOnly']))
                self.assertNotIn('sync/auth/service.mjs',z.namelist())
        with self.assertRaises(ValueError):self.archive('goals','no-fake-goal-service')

    def test_goals_complete_optional_slice_is_independent(self):
        path=self.root/self.layout.META
        inventory=json.loads(path.read_text())
        group=self.layout.OPTIONAL_GOALS
        inventory["sourceOnly"]=sorted(set(inventory["sourceOnly"])|group)
        for name in group:self.write(name,b"fictional goal source")
        path.write_text(json.dumps(inventory))
        result=self.archive("goals","optional-goals")
        with zipfile.ZipFile(result) as z:
            m=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertEqual(set(m["sourceOnly"]),group)
            self.assertEqual(set(m["files"]),group)
            self.assertEqual(m["legacyPaths"],{})
            self.assertEqual(m["disposition"],"review-only-not-deployable")
        inventory["sourceOnly"].remove(next(iter(group)))
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("goals","incomplete-goals")

    def test_native_current_projection_complete_parked_slice(self):
        path=self.root/self.layout.META
        inventory=json.loads(path.read_text())
        group=self.layout.OPTIONAL_NATIVE_CURRENT_PROJECTION
        inventory["sourceOnly"]=sorted(set(inventory["sourceOnly"])|group)
        for name in group:self.write(name,b"fictional native current observation source")
        path.write_text(json.dumps(inventory))
        result=self.archive("habits","native-current-review")
        with zipfile.ZipFile(result) as z:
            m=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertEqual(set(m["sourceOnly"]),group)
            self.assertTrue(group<=set(m["files"]))
            self.assertEqual(set(m["files"])-group,{"habits/runtime/progress_store.py"})
            self.assertEqual(m["legacyPaths"],{"runtime/progress_store.py":"habits/runtime/progress_store.py"})
            self.assertEqual(m["disposition"],"review-only-not-deployable")
        legacy=self.outer/"legacy-native-current"
        assembled=self.layout.assemble(self.root,legacy)
        self.assertEqual(assembled.keys(),inventory["legacyToSource"].keys())
        self.assertFalse(any(Path(n).name in {"native_current_projection.py","test_native_current_projection.py"} for n in assembled))
        inventory["sourceOnly"].remove(next(iter(group)))
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("habits","incomplete-native-current")
        with self.assertRaises(ValueError):self.layout.assemble(self.root,self.outer/"incomplete-native-current")

    def test_calcom_today_requires_complete_board_and_review_only(self):
        path=self.root/self.layout.META
        inventory=json.loads(path.read_text())
        group=self.layout.OPTIONAL_CALCOM_TODAY
        base=self.layout.OPTIONAL_CALCOM
        for name in group|base:self.write(name,b"fictional Cal.com source")
        original=set(inventory["sourceOnly"])
        inventory["sourceOnly"]=sorted(original|group)
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("calendar","missing-base")
        inventory["sourceOnly"]=sorted(original|group|base)
        path.write_text(json.dumps(inventory))
        result=self.archive("calendar","complete-calcom-today")
        with zipfile.ZipFile(result) as z:
            m=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertEqual(set(m["sourceOnly"]),group|base)
            self.assertEqual(set(m["files"]),group|base)
            self.assertEqual(m["legacyPaths"],{})
            self.assertEqual(m["disposition"],"review-only-not-deployable")
        inventory["sourceOnly"].remove(next(iter(group)))
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("calendar","incomplete-today")

    def test_memory_rollout_requires_all_parked_dependencies_not_legacy(self):
        path=self.root/self.layout.META
        inventory=json.loads(path.read_text())
        recent=self.layout.OPTIONAL_MEMORY_RECENT
        activation=self.layout.OPTIONAL_MEMORY_ACTIVATION
        transport=self.layout.OPTIONAL_MEMORY_TRANSPORT
        rollout=self.layout.OPTIONAL_MEMORY_PROVIDER_ROLLOUT
        group=recent|activation|transport|rollout
        for name in group:self.write(name,b"fictional review-only code")
        original=set(inventory["sourceOnly"])
        inventory["sourceOnly"]=sorted(original|rollout)
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("memory","missing-dependency")
        inventory["sourceOnly"]=sorted(original|recent|transport)
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("memory","missing-activation")
        inventory["sourceOnly"]=sorted(original|group)
        path.write_text(json.dumps(inventory))
        result=self.archive("memory","complete-parked-chain")
        with zipfile.ZipFile(result) as z:
            m=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertTrue(group<=set(m["sourceOnly"]))
            self.assertTrue(group<=set(m["files"]))
            self.assertFalse(group&set(m["legacyPaths"].values()))
            self.assertTrue(all(n.startswith("memory/") for n in m["files"]))
        legacy=self.layout.assemble(self.root,self.outer/"legacy")
        self.assertFalse(group&set(legacy))

    def test_notebook_projection_requires_exact_legacy_selected_adapter(self):
        path=self.root/self.layout.META
        inventory=json.loads(path.read_text())
        group=self.layout.OPTIONAL_NOTEBOOK_PROJECTION
        for name in group:self.write(name,b"fictional projection only")
        inventory["sourceOnly"]=sorted(set(inventory["sourceOnly"])|group)
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("notebook","missing-existing-adapter")
        inventory["legacyToSource"]["integrations/notebook/adapter.mjs"]="notebook/integration/adapter.mjs"
        self.write("notebook/integration/adapter.mjs",b"fictional existing adapter")
        path.write_text(json.dumps(inventory))
        result=self.archive("notebook","complete-projection")
        with zipfile.ZipFile(result) as z:
            m=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertTrue(group<=set(m["sourceOnly"]))
            self.assertNotIn("sync/auth/service.mjs",m["files"])
            self.assertFalse(group&set(m["legacyPaths"].values()))
        inventory["sourceOnly"].remove(next(iter(group)))
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("notebook","incomplete-projection")

    def test_account_reminders_v3_review_slice_complete_private_ui_dependency(self):
        path=self.root/self.layout.META
        inventory=json.loads(path.read_text())
        group=self.layout.OPTIONAL_ACCOUNT_REMINDERS_V3
        for name in group:self.write(name,b"fictional parked V3 source")
        inventory["sourceOnly"]=sorted(set(inventory["sourceOnly"])|group)
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("reminders","missing-app-decoder")
        decoder="web/apps-sdk-ui/src/reminders-account-contract.ts"
        inventory["legacyToSource"][decoder]="plugin/"+decoder
        self.write("plugin/"+decoder,b"fictional private decoder")
        path.write_text(json.dumps(inventory))
        result=self.archive("reminders","complete-private-v3")
        with zipfile.ZipFile(result) as z:
            manifest=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertEqual(set(manifest["sourceOnly"]),group)
            self.assertEqual(set(manifest["files"]),group)
            self.assertEqual(manifest["legacyPaths"],{})
            self.assertEqual(manifest["disposition"],"review-only-not-deployable")
        assembled=self.layout.assemble(self.root,self.outer/"v3-legacy")
        self.assertFalse(group&set(assembled))
        self.assertFalse(group&set(inventory["legacyToSource"].values()))
        inventory["sourceOnly"].remove(next(iter(group)))
        path.write_text(json.dumps(inventory))
        with self.assertRaises(ValueError):self.archive("reminders","incomplete-v3")

    def test_memory_owner_write_and_standalone_groups_remain_complete_parked(self):
        p=self.root/self.layout.META
        inv=json.loads(p.read_text())
        owner=self.layout.OPTIONAL_MEMORY_OWNER_WRITE
        dependencies=self.layout.OPTIONAL_MEMORY_CAPTURE|self.layout.OPTIONAL_MEMORY_RECENT|self.layout.OPTIONAL_MEMORY_ACTIVATION|self.layout.OPTIONAL_MEMORY_TRANSPORT
        standalone=self.layout.OPTIONAL_STANDALONE_HOST
        for name in owner|dependencies|standalone:self.write(name,b"fictional source-only review")
        original=set(inv["sourceOnly"])
        inv["sourceOnly"]=sorted(original|owner|standalone)
        p.write_text(json.dumps(inv))
        with self.assertRaises(ValueError):self.archive("memory","missing-owner-write-dependencies")
        inv["sourceOnly"]=sorted(original|owner|dependencies|standalone)
        p.write_text(json.dumps(inv))
        with zipfile.ZipFile(self.archive("memory","review-memory-owner-write")) as z:
            m=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertTrue(owner|dependencies <= set(m["sourceOnly"]))
            self.assertFalse((owner|dependencies)&set(m["legacyPaths"].values()))
        with zipfile.ZipFile(self.archive("plugin","review-standalone-source")) as z:
            m=json.loads(z.read("REVIEW-MANIFEST.json"))
            self.assertTrue(standalone <= set(m["sourceOnly"]))
            self.assertEqual(set(z.namelist()),{"preview/index.html","source-layout.json","REVIEW-MANIFEST.json"})
        inv["sourceOnly"].remove(next(iter(standalone)))
        p.write_text(json.dumps(inv))
        with self.assertRaises(ValueError):self.archive("plugin","incomplete-standalone")

    def test_untrusted_source_mapping_and_bad_app_manifest_rejected(self):
        p=self.root/self.layout.META;s=json.loads(p.read_text());s['legacyToSource']['auth/.env']='sync/auth/.env';p.write_text(json.dumps(s))
        with self.assertRaises(ValueError):self.archive('sync','a')
        del s['legacyToSource']['auth/.env'];p.write_text(json.dumps(s))
        self.write('plugin/app/index.html',b'tampered')
        with self.assertRaises(ValueError):self.archive('plugin','b')
    def test_external_script_and_bad_commit_rejected(self):
        self.write('plugin/web/apps-sdk-ui/Waypoint-Apps-SDK-UI.html',b'<script src="https://example.com/script.js"></script>')
        with self.assertRaises(ValueError):self.archive('plugin','a')
        self.commit='not-a-sha'
        with self.assertRaises(ValueError):self.archive('sync','b')
    def test_symlink_rejected_and_no_clobber(self):
        p=self.root/'sync/auth/service.mjs';p.unlink();p.symlink_to(self.root/'sync/auth/.env')
        with self.assertRaises(ValueError):self.archive('sync','a')
        p.unlink();p.write_text('fictional')
        result=self.archive('sync','b')
        with self.assertRaises(FileExistsError):pack(self.root,'sync',self.commit,result)
        with self.assertRaises(ValueError):pack(self.root,'sync',self.commit,self.outer/'potential-release.zip')

if __name__=='__main__': unittest.main()
