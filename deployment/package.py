"""Create a bounded source deployment archive, without credentials or native assets."""
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    'app.json', 'app/index.html', 'SHA256SUMS',
    'runtime/server.py', 'runtime/widget_stats.py', 'runtime/progress_store.py',
    'runtime/serve_systemd.py', 'runtime/systemd_credentials.py',
    'auth/issuer.mjs', 'auth/http-adapter.mjs', 'auth/service.mjs',
    'auth/mcp-gateway.mjs', 'auth/pages.mjs', 'auth/enrollment.mjs',
    'auth/widget-gateway.mjs', 'auth/widget-reader.mjs', 'auth/browser.bundle.js',
    'auth/package.json', 'auth/package-lock.json',
    'integrations/caldav/sync.py', 'integrations/caldav/dav.py',
    'integrations/caldav/worker.py',
)


def main():
    commit, output = sys.argv[1:]
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('exact commit required')
    blobs = {name: (ROOT / name).read_bytes() for name in FILES}
    if any(len(b) > 524288 for b in blobs.values()) or sum(map(len, blobs.values())) > 4194304:
        raise ValueError('source size limit exceeded')
    metadata = dict(commit=commit, files={name: hashlib.sha256(b).hexdigest() for name, b in blobs.items()})
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in blobs.items():
            archive.writestr(name, data)
        archive.writestr('release.json', json.dumps(metadata, sort_keys=True))
    print('Source deployment archive created for ' + commit)


if __name__ == '__main__':
    main()
