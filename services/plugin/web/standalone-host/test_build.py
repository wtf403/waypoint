"""Pure local fictional guards, with no dependencies, accounts, or provider calls."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

import build

class RecipeTests(unittest.TestCase):
    def test_exact_reviewed_ui(self):
        manifest=json.loads(build.safe_read(build.MODULE,"reviewed-inputs.json"))
        tree=build.reviewed_tree(build.ROOT/"plugin/web/apps-sdk-ui",manifest)
        self.assertEqual(len(tree),54)
        changed=copy.deepcopy(manifest)
        changed["files"]["src/App.tsx"]="0"*64
        with self.assertRaisesRegex(ValueError,"UI source drift"):
            build.reviewed_tree(build.ROOT/"plugin/web/apps-sdk-ui",changed)

    def test_source_read_rejects_escape_symlink_hardlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            (root/"normal").write_text("fixture")
            self.assertEqual(build.safe_read(root,"normal"),b"fixture")
            for name in ("../normal",str(root/"normal"),".hidden"):
                with self.assertRaisesRegex(ValueError,"unsafe"):
                    build.safe_read(root,name)
            (root/"alias").symlink_to(root/"normal")
            with self.assertRaisesRegex(ValueError,"symlink"):
                build.safe_read(root,"alias")
            os.link(root/"normal",root/"hard")
            with self.assertRaisesRegex(ValueError,"single-link"):
                build.safe_read(root,"normal")

    def test_demo_template_and_escaped_inner(self):
        shell=build.safe_read(build.MODULE,"demo-shell.html").decode()
        inner=b'<script type="module">const value="&";</script>'
        output=build.render_demo(shell,inner)
        self.assertNotIn(build.TOKEN.encode(),output)
        self.assertIn(b"\\u003cscript",output)
        self.assertIn(b"\\u0026",output)
        with self.assertRaisesRegex(ValueError,"unexpected"):
            build.render_demo(shell+build.TOKEN,inner)
        with self.assertRaisesRegex(ValueError,"unsafe"):
            build.render_demo(shell.replace('sandbox="allow-scripts"','sandbox="allow-scripts allow-same-origin"'),inner)

    def test_valid_artifact_policy_never_authorizes_progress(self):
        owner=b"<html><body>disconnected</body></html>"
        inner=b"<script>fictional();</script>"
        demo=build.render_demo(build.safe_read(build.MODULE,"demo-shell.html").decode(),inner)
        script_sha=build.digest(b"fictional();")
        expected_policy={"schemaVersion":1,"mode":"owner-browser-readonly-v1",
              "ownerArtifactSha256":build.digest(owner),"demoArtifactSha256":build.digest(demo),
              "demoInnerScriptSha256":script_sha,"localProgressReadApproved":False}
        policy=(json.dumps(expected_policy,sort_keys=True,indent=2)+"\n").encode()
        manifest={"expected":{"owner.html":{"bytes":len(owner),"sha256":build.digest(owner)},
                      "demo.html":{"bytes":len(demo),"sha256":build.digest(demo)},
                      "demoInnerScriptSha256":script_sha,"policySha256":build.digest(policy)}}
        self.assertEqual(build.validate_artifacts(owner,demo,inner,manifest),policy)
        for marker in build.OWNER_FORBIDDEN:
            with self.assertRaisesRegex(ValueError,"parked"):
                build.validate_artifacts(owner+marker.encode(),demo,inner,manifest)
        with self.assertRaisesRegex(ValueError,"cap"):
            build.validate_artifacts(b"x"*(build.OWNER_LIMIT+1),demo,inner,manifest)
        with self.assertRaisesRegex(ValueError,"external"):
            build.validate_artifacts(owner+b'<script src="https://example.invalid"></script>',demo,inner,manifest)
        with self.assertRaisesRegex(ValueError,"reviewed build"):
            build.validate_artifacts(owner+b"change",demo,inner,manifest)
        manifest["expected"]["policySha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"policy"):
            build.validate_artifacts(owner,demo,inner,manifest)

    def test_no_existing_or_checkout_output(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"fresh path"):
                build.build(Path(d),Path(d))
        with self.assertRaisesRegex(ValueError,"fresh path"):
            build.build(build.ROOT/"must-not-exist-output",build.ROOT)

if __name__=="__main__":
    unittest.main()
