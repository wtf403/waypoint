"""One synchronization pass; invoked by an operator-configured systemd timer."""
import json
import os
import re
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from runtime.progress_store import ProgressStore
from dav import HabitsCollection
from sync import reconcile


def main():
    directory = os.environ.get('CREDENTIALS_DIRECTORY')
    if directory != '/run/credentials/waypoint-habits-sync.service':
        raise RuntimeError('systemd sync credentials required')
    fd = os.open(directory + '/account.json', os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 4096 or info.st_mode & 0o022:
            raise RuntimeError('invalid sync credential')
        config = json.loads(os.read(fd, 4097))
    finally:
        os.close(fd)
    if set(config) != {'username', 'password'}:
        raise RuntimeError('unexpected sync configuration')
    if not isinstance(config['username'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', config['username']):
        raise RuntimeError('invalid sync account name')
    if not isinstance(config['password'], str) or not config['password']:
        raise RuntimeError('invalid sync account password')
    store = ProgressStore('/var/lib/waypoint-progress/progress.sqlite')
    try:
        zone = os.environ.get('WAYPOINT_TIMEZONE', 'UTC')
        remote = HabitsCollection('http://127.0.0.1:31127/' + config['username'] + '/habits/', config['username'], config['password'], zone=zone)
        day = store.stats(zone)['date']
        counts = reconcile(store, remote, import_day=day)
        print(json.dumps(counts, sort_keys=True))
    finally:
        store.close()


if __name__ == '__main__':
    main()
