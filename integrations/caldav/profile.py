"""Build a private Apple CalDAV account profile; never print its credentials."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import uuid


def build(account):
    username, password = account['username'], account['password']
    if not isinstance(username, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', username):
        raise ValueError('invalid account name')
    if not isinstance(password, str) or not password:
        raise ValueError('missing account password')
    payload = dict(PayloadType='com.apple.caldav.account', PayloadVersion=1,
                   PayloadIdentifier='wtf.403.waypoint.habits.account',
                   PayloadUUID=str(uuid.uuid4()).upper(),
                   PayloadDisplayName='Waypoint Habits',
                   CalDAVAccountDescription='Waypoint Habits',
                   CalDAVHostName='waypoint.403.wtf', CalDAVPort=443,
                   CalDAVUseSSL=True, CalDAVUsername=username,
                   CalDAVPassword=password,
                   CalDAVPrincipalURL='https://waypoint.403.wtf/caldav/' + username + '/')
    return plistlib.dumps(dict(PayloadType='Configuration', PayloadVersion=1,
                               PayloadIdentifier='wtf.403.waypoint.habits',
                               PayloadUUID=str(uuid.uuid4()).upper(),
                               PayloadDisplayName='Waypoint Habits',
                               PayloadDescription='Connect the Waypoint Habits list using an encrypted CalDAV connection.',
                               PayloadRemovalDisallowed=False, PayloadContent=[payload]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('account', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    data = build(json.loads(args.account.read_text()))
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as output:
        output.write(data)
    print('Private CalDAV account profile created')


if __name__ == '__main__':
    main()
