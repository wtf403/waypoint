"""Synthetic noninstallable in-memory fixtures only."""
import datetime,io,json,sys,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import direct_remote_package as p


def fictional():
    return {"existing_package_slug":"fixture","version":"0.1.1","previous_version":"0.1.0",
            "mcp_url":"https://fixture.example.invalid/mcp",
            "authorization_url":"https://fixture.example.invalid/oauth/authorize",
            "token_url":"https://fixture.example.invalid/oauth/token",
            "client_mode":"cimd","registration_url":None,"protected_dcr_registration_verified":None,
            "read_scope":"fixture:read","verified_at_utc":(datetime.datetime.now(datetime.timezone.utc)
                -datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "endpoint_read_oauth_verified":True,"pkce_s256_verified":True,"actual_client_mode_verified":True,
            "desktop_only_may_apply_acknowledged":True,
            "metadata_and_distribution_approved":True}


class DirectRemoteTests(unittest.TestCase):
    def test_actual_fixture_invalid_and_ci_denied_before_receipt(self):
        with self.assertRaises(ValueError):p.validate(fictional(),with_digest=False)
        with patch.dict(p.os.environ,{"CI":""},clear=True),patch.object(p,"read_receipt") as read:
            self.assertEqual(p.main(["--reviewed-receipt","fictional","--review-hash"]),2)
            read.assert_not_called()
        for url in (None,"https://fixture.example.invalid/mcp","http://fixture.example.invalid/mcp",
                    "https://example.com/mcp","https://fixture.example.invalid/mcp?x",
                    "https://fixture.example.invalid:443/mcp"):
            self.assertFalse(p.endpoint(url))

    def test_receipt_binds_reviewed_fields_and_refuses_broader_auth(self):
        r=fictional()
        # Mock ONLY reserved endpoint check: exercise remaining local
        # validation with impossible, noninstallable synthetic metadata.
        with patch.object(p,"endpoint",return_value=True):
            _,sha=p.validate(r,with_digest=False)
            valid={**r,"reviewed_fields_sha256":sha}
            self.assertEqual(p.validate(valid),(r,sha))
            for change in ({"version":"0.1.2"},{"client_mode":"dcr","registration_url":"https://fixture.example.invalid/oauth/register","protected_dcr_registration_verified":True},
                    {"authorization_url":"https://fixture.example.invalid/other/auth"},
                    {"read_scope":"fixture.other:read"},{"metadata_and_distribution_approved":False}):
                with self.subTest(),self.assertRaises(ValueError):p.validate({**valid,**change})
            for change in ({"authorization_url":"https://other.example.invalid/oauth/authorize"},
                    {"token_url":"https://fixture.example.invalid/oauth/token?fixture=1"},
                    {"read_scope":"fixture:write"},{"version":"0.1.0"},{"client_mode":"provided"},
                    {"pkce_s256_verified":False},{"actual_client_mode_verified":False},
                    {"client_mode":"dcr","registration_url":None},{"registration_url":"https://fixture.example.invalid/oauth/register"},
                    {"protected_dcr_registration_verified":True},
                    {"client_mode":"dcr","registration_url":"https://fixture.example.invalid/oauth/register","protected_dcr_registration_verified":False},
                    {"client_mode":"dcr","registration_url":"https://fixture.example.invalid/oauth/register","protected_dcr_registration_verified":None},
                    {"verified_at_utc":"2020-01-01T00:00:00Z"},{"oauth_secret":"DO-NOT-ALLOW"}):
                with self.subTest(),self.assertRaises(ValueError):p.validate({**r,**change},with_digest=False)

    def test_exact_two_in_memory_manifests_deterministic_no_app_reference(self):
        data=p.package_bytes(fictional())
        self.assertEqual(data,p.package_bytes(fictional()))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertEqual(set(z.namelist()),{"plugin.json","mcp.json"})
            manifest=json.loads(z.read("plugin.json"));mcp=json.loads(z.read("mcp.json"))
            self.assertEqual(manifest["name"],"fixture")
            self.assertNotIn("apps",manifest)
            s=mcp["mcpServers"]["waypoint"]
            self.assertEqual(s["type"],"streamable-http")
            auth=s["extensions"]["com.openai"]["auth"]
            self.assertEqual(auth["type"],"oauth")
            self.assertEqual(auth["client"],{"mode":"cimd"});self.assertNotIn("registrationUrl",auth)
            self.assertEqual(auth["baseScopes"],["fixture:read"]);self.assertEqual(auth["defaultScopes"],[])
            self.assertIsNone(z.testzip())
        fallback={**fictional(),"client_mode":"dcr","registration_url":"https://fixture.example.invalid/oauth/register","protected_dcr_registration_verified":True}
        with patch.object(p,"endpoint",return_value=True):
            fields,_=p.validate(fallback,with_digest=False)
        with zipfile.ZipFile(io.BytesIO(p.package_bytes(fields))) as z:
            dcr=json.loads(z.read("mcp.json"))["mcpServers"]["waypoint"]["extensions"]["com.openai"]["auth"]
            self.assertEqual(dcr["client"],{"mode":"dcr"})
            self.assertEqual(dcr["registrationUrl"],fallback["registration_url"])


if __name__=="__main__":unittest.main()
