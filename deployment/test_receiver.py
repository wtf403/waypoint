"""Validate the privileged archive boundary without touching services or credentials."""
import hashlib
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile
from deployment.receiver import FILES, validate
from deployment.receiver import ready
from deployment.package import FILES as PACKAGE_FILES


def archive(change=None):
    blobs = {name: b'fixture source' for name in FILES}
    blobs['app.json'] = json.dumps(dict(route='life-os', tool_name='life_os.open',
                                       html_sha256=hashlib.sha256(blobs['app/index.html']).hexdigest())).encode()
    blobs['auth/package.json'] = json.dumps(dict(dependencies={
        'better-auth': '1.7.32', '@better-auth/oauth-provider': '1.7.32'})).encode()
    meta = dict(commit='a' * 40, files={n: hashlib.sha256(b).hexdigest() for n, b in blobs.items()})
    blobs['release.json'] = json.dumps(meta).encode()
    if change:
        change(blobs)
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as result:
        for name, content in blobs.items():
            result.writestr(name, content)
    return output.getvalue()


class ReceiverTests(unittest.TestCase):
    def test_valid_exact_source(self):
        self.assertEqual(set(PACKAGE_FILES), FILES)
        commit, blobs = validate(archive())
        self.assertEqual(commit, 'a' * 40)
        self.assertEqual(set(blobs), FILES)

    def test_tampered_source_is_rejected(self):
        with self.assertRaises(ValueError):
            validate(archive(lambda blobs: blobs.update({'runtime/server.py': b'changed'})))

    def test_unknown_and_missing_members_are_rejected(self):
        with self.assertRaises(ValueError):
            validate(archive(lambda blobs: blobs.update({'unexpected.txt': b'fixture'})))
        with self.assertRaises(ValueError):
            validate(archive(lambda blobs: blobs.pop('auth/service.mjs')))

    def test_oversized_member_is_rejected(self):
        with self.assertRaises(ValueError):
            validate(archive(lambda blobs: blobs.update({'app/index.html': b'x' * 524289})))

    def test_readiness_preserves_canonical_gateway_host(self):
        calls = []

        class Reply(io.BytesIO):
            status = 200

        def respond(request, timeout):
            calls.append(request.full_url)
            if ':31121/' in request.full_url:
                self.assertEqual(request.get_header('Authorization'), 'Bearer fixture-only')
                return Reply(b'{"availability":"ready","synthetic":false}')
            self.assertEqual(request.get_header('Host'), 'waypoint.403.wtf')
            if request.full_url.endswith('/life-os/widget-stats'):
                raise HTTPError(request.full_url, 401, 'Unauthorized', {}, None)
            return Reply(b'{}')

        with patch('deployment.receiver.Path.read_text', return_value='fixture-only'), patch('deployment.receiver.urlopen', side_effect=respond):
            ready()
        self.assertEqual(len(calls), 3)


if __name__ == '__main__':
    unittest.main()
