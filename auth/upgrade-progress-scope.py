"""Operator-only enrollment migration; does not grant consent or modify tokens."""
import json
import os
from pathlib import Path
import sqlite3
import time


def main():
    if os.geteuid() != 0:
        raise RuntimeError('root operator required')
    os.umask(0o077)
    clients = json.loads(Path('/var/lib/waypoint-auth/clients.json').read_text())
    if clients.get('phase') != 'complete':
        raise RuntimeError('enrollment incomplete')
    specs = (
        ('mcpClientId', {'waypoint.mcp.read', 'offline_access'}, 'none', clients['mcpRedirectURI']),
        ('introspectionClientId', {'widget.stats.read', 'waypoint.mcp.read', 'offline_access'},
         'client_secret_post', 'https://waypoint.403.wtf/auth/unused-introspection-client'),
    )
    source = sqlite3.connect('/var/lib/waypoint-auth/waypoint.sqlite', timeout=5)
    backup_root = Path('/var/backups/waypoint-auth')
    backup_root.mkdir(mode=0o700, exist_ok=True)
    backup = sqlite3.connect(backup_root / ('before-progress-scope-' + str(time.time_ns()) + '.sqlite'))
    try:
        source.backup(backup)
    finally:
        backup.close()
    try:
        with source:
            source.execute('BEGIN IMMEDIATE')
            for key, previous, method, redirect in specs:
                rows = source.execute('SELECT id,scopes,tokenEndpointAuthMethod,redirectUris,requirePKCE,skipConsent,disabled FROM oauthClient WHERE clientId=?', (clients[key],)).fetchall()
                if len(rows) != 1:
                    raise RuntimeError('expected one enrolled client')
                identifier, raw, actual_method, redirects, pkce, skip, disabled = rows[0]
                scopes = json.loads(raw)
                if (not isinstance(scopes, list) or set(scopes) not in (previous, previous | {'waypoint.progress.write'})
                        or len(scopes) != len(set(scopes)) or actual_method != method
                        or json.loads(redirects) != [redirect] or pkce != 1 or skip or disabled):
                    raise RuntimeError('client metadata differs from expected enrollment')
                updated = sorted(previous | {'waypoint.progress.write'})
                source.execute('UPDATE oauthClient SET scopes=? WHERE id=? AND scopes=?', (json.dumps(updated), identifier, raw))
        print('Enrolled client scopes updated; existing grants and consent unchanged')
    finally:
        source.close()


if __name__ == '__main__':
    main()
