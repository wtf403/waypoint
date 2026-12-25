#!/usr/bin/python3
"""Root-owned, forced-command deployment receiver. Never execute uploaded code as root."""
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import zipfile

FILES = {
    'app.json', 'app/index.html', 'SHA256SUMS',
    'runtime/server.py', 'runtime/widget_stats.py', 'runtime/progress_store.py',
    'runtime/serve_systemd.py', 'runtime/systemd_credentials.py',
    'auth/issuer.mjs', 'auth/http-adapter.mjs', 'auth/service.mjs',
    'auth/mcp-gateway.mjs', 'auth/pages.mjs', 'auth/enrollment.mjs',
    'auth/widget-gateway.mjs', 'auth/widget-reader.mjs', 'auth/browser.bundle.js',
    'auth/package.json', 'auth/package-lock.json',
    'integrations/caldav/sync.py', 'integrations/caldav/dav.py',
    'integrations/caldav/worker.py',
}
RUNTIME = '/opt/sidebar-apps/waypoint-font-20261225/venv/bin/python'
CALDAV = '/opt/waypoint-caldav/venv/bin/python'
AUTH_DEPS = '/opt/waypoint-auth/progress-candidate/node_modules'
UNITS = ('sidebar-apps-waypoint.service', 'waypoint-auth.service', 'waypoint-habits-sync.service')


def command(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=150)


def validate(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != FILES | {'release.json'}:
            raise ValueError('unexpected source archive members')
        if any(i.file_size > 524288 or i.is_dir() or i.flag_bits & 1 for i in archive.infolist()):
            raise ValueError('invalid source archive member')
        if sum(i.file_size for i in archive.infolist()) > 4194304:
            raise ValueError('source archive too large')
        blobs = {name: archive.read(name) for name in names}
    metadata = json.loads(blobs.pop('release.json'))
    if set(metadata) != {'commit', 'files'} or not re.fullmatch('[0-9a-f]{40}', metadata['commit']):
        raise ValueError('invalid source revision')
    if metadata['files'] != {n: hashlib.sha256(b).hexdigest() for n, b in blobs.items()}:
        raise ValueError('source digest mismatch')
    descriptor = json.loads(blobs['app.json'])
    if descriptor.get('route') != 'life-os' or descriptor.get('tool_name') != 'life_os.open':
        raise ValueError('app identity mismatch')
    if descriptor.get('html_sha256') != hashlib.sha256(blobs['app/index.html']).hexdigest():
        raise ValueError('dashboard digest mismatch')
    deps = json.loads(blobs['auth/package.json'])['dependencies']
    if deps != {'better-auth': '1.7.32', '@better-auth/oauth-provider': '1.7.32'}:
        raise ValueError('production dependency update requires operator installation')
    return metadata['commit'], blobs


def ready():
    credential = Path('/etc/sidebar-apps/app-tokens-v016/waypoint.token').read_text().strip()
    for attempt in range(40):
        try:
            request = Request('http://127.0.0.1:31121/life-os/widget-stats',
                              headers={'Authorization': 'Bearer ' + credential})
            with urlopen(request, timeout=2) as response:
                stats = json.loads(response.read(4097))
                if stats.get('availability') != 'ready' or stats.get('synthetic') is not False:
                    raise ValueError('progress readiness failed')
            metadata = Request('http://127.0.0.1:31124/.well-known/oauth-authorization-server/api/auth',
                               headers={'Host': 'waypoint.403.wtf'})
            with urlopen(metadata, timeout=2) as response:
                if response.status != 200:
                    raise ValueError('issuer readiness failed')
            try:
                urlopen(Request('http://127.0.0.1:31124/life-os/widget-stats',
                                headers={'Host': 'waypoint.403.wtf'}), timeout=2)
            except HTTPError as error:
                if error.code == 401:
                    return
            raise ValueError('anonymous widget access was not denied')
        except (OSError, ValueError, URLError):
            if attempt == 39:
                raise RuntimeError('deployment readiness failed') from None
            time.sleep(.5)


def main():
    if os.geteuid() != 0 or os.environ.get('SSH_ORIGINAL_COMMAND', ''):
        raise RuntimeError('forced deployment receiver required')
    os.umask(0o077)
    with open('/run/lock/waypoint-source-deploy.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        data = sys.stdin.buffer.read(4194305)
        if len(data) > 4194304:
            raise ValueError('upload too large')
        commit, blobs = validate(data)
        base = Path('/opt/waypoint-releases')
        base.mkdir(mode=0o755, exist_ok=True)
        base.chmod(0o755)  # Source is public to service UIDs; credentials stay elsewhere.
        release = Path(tempfile.mkdtemp(prefix=commit[:12] + '-', dir=base))
        release.chmod(0o755)
        for name, content in blobs.items():
            path = release / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            path.chmod(0o644)
        for directory in release.rglob('*'):
            if directory.is_dir():
                directory.chmod(0o755)
        (release / 'auth/node_modules').symlink_to(AUTH_DEPS, target_is_directory=True)
        definitions = (
            f'[Service]\nWorkingDirectory={release}\nStateDirectory=waypoint-progress\nStateDirectoryMode=0700\nEnvironmentFile=-/etc/waypoint-progress/environment\nExecStart=\nExecStart={RUNTIME} -B {release}/runtime/serve_systemd.py\n',
            f'[Service]\nWorkingDirectory={release}/auth\nExecStart=\nExecStart=/usr/bin/node --no-warnings {release}/auth/service.mjs --serve\n',
            f'[Service]\nExecStart=\nExecStart={CALDAV} {release}/integrations/caldav/worker.py\n',
        )
        previous = {}
        for unit in UNITS:
            p = Path('/etc/systemd/system') / (unit + '.d/zzzz-source-deploy.conf')
            previous[p] = p.read_bytes() if p.exists() else None
        command('systemctl', 'stop', 'waypoint-habits-sync.timer')
        try:
            # A running oneshot finishes before this synchronous start returns.
            command('systemctl', 'start', 'waypoint-habits-sync.service')
            backup = Path('/var/backups/waypoint-progress')
            backup.mkdir(mode=0o700, exist_ok=True)
            original = sqlite3.connect('/var/lib/waypoint-progress/progress.sqlite')
            copy = sqlite3.connect(backup / (release.name + '.sqlite'))
            try:
                original.backup(copy)
            finally:
                copy.close()
                original.close()
        except Exception:
            command('systemctl', 'start', 'waypoint-habits-sync.timer')
            raise
        activated = False
        try:
            for (path, _), definition in zip(previous.items(), definitions):
                path.parent.mkdir(mode=0o755, exist_ok=True)
                path.write_text(definition)
                path.chmod(0o644)
            command('systemctl', 'daemon-reload')
            command('systemctl', 'restart', UNITS[0])
            command('systemctl', 'restart', UNITS[1])
            ready()
            command('systemctl', 'start', UNITS[2])
            receipt = dict(commit=commit, source=str(release), deployed_at=int(time.time()))
            (base / 'current.json').write_text(json.dumps(receipt))
            activated = True
            print('Deployed Waypoint source ' + commit + '; progress, OAuth and Habits worker verified')
        finally:
            if not activated:
                for path, content in previous.items():
                    if content is None:
                        path.unlink(missing_ok=True)
                    else:
                        path.write_bytes(content)
                command('systemctl', 'daemon-reload')
                command('systemctl', 'restart', UNITS[0])
                command('systemctl', 'restart', UNITS[1])
            command('systemctl', 'start', 'waypoint-habits-sync.timer')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('Waypoint deployment failed; inspect the private server state', file=sys.stderr)
        sys.exit(1)
