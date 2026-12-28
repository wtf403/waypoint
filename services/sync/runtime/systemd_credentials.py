"""Credential validation preserved from the running private service."""
import os,stat,re,struct
from pathlib import Path

# Linux POSIX ACL xattr format v2.  systemd DynamicUser credentials use
# a root-owned read-only ACL granting only the service UID access.
def exact_private_acl(fd, rights):
    raw=os.getxattr(fd,'system.posix_acl_access')
    expected=struct.pack('<I',2)+b''.join(struct.pack('<HHI',*entry) for entry in (
        (1,rights,0xffffffff),(2,rights,os.geteuid()),(4,0,0xffffffff),
        (16,rights,0xffffffff),(32,0,0xffffffff)))
    return os.geteuid()!=0 and raw==expected

_DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
_FILE_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
_SYSTEMD_DIRECTORY='/run/credentials/sidebar-apps.service'
# Exact private listener and credential-directory map. No configurable
# origin, generic routing, URL, or token field is accepted.
_APP_CONFIG={
    'life-os':(31121,'/run/credentials/sidebar-apps-waypoint.service'),
    'wtfactory':(31122,'/run/credentials/sidebar-apps-wtfactory.service'),
    'remote':(31123,'/run/credentials/sidebar-apps-remote.service'),
}


def trusted_parent(fd):
    st=os.fstat(fd)
    return stat.S_ISDIR(st.st_mode) and st.st_uid==st.st_gid==0 and not st.st_mode&0o022

def read_systemd_credential(directory, *, app_only=False):
    name='app-token' if app_only else 'owner-token'
    path=Path(directory)
    # The production caller accepts only the exact named service path. The
    # helper also permits an isolated transient unit for the ACL metadata proof.
    if path.parent!=Path('/run/credentials') or not path.name or str(path)!=directory or os.path.realpath(path)!=directory:
        raise RuntimeError('invalid systemd credential directory')
    run=os.open('/run',_DIR_FLAGS)
    try:
        if not trusted_parent(run):raise RuntimeError('invalid /run owner or mode')
        parent=os.open('credentials',_DIR_FLAGS,dir_fd=run)
        try:
            if not trusted_parent(parent):raise RuntimeError('invalid credentials parent')
            folder=os.open(path.name,_DIR_FLAGS,dir_fd=parent)
            try:
                st=os.fstat(folder)
                if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_gid!=0 or stat.S_IMODE(st.st_mode)!=0o550 or not exact_private_acl(folder,5):
                    raise RuntimeError('invalid systemd credential directory ACL')
                if app_only and set(os.listdir(folder))!={'app-token'}:
                    raise RuntimeError('app-only credential directory must contain exactly app-token')
                fd=os.open(name,_FILE_FLAGS,dir_fd=folder)
                try:
                    st=os.fstat(fd)
                    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_gid!=0 or st.st_nlink!=1 or stat.S_IMODE(st.st_mode)!=0o440 or not exact_private_acl(fd,4) or st.st_size>129:
                        raise RuntimeError('invalid systemd credential file ACL')
                    return os.read(fd,130)
                finally:os.close(fd)
            finally:os.close(folder)
        finally:os.close(parent)
    finally:os.close(run)

def read_synthetic_credential(directory):
    # Preserve the existing isolated nonroot probe: its local tempfile is
    # a separate owner-only directory and contains a fictional bearer only.
    path=Path(directory)
    if os.geteuid()==0 or path.parent!=Path('/tmp') or not path.name.startswith('tmp') or str(path)!=directory or os.path.realpath(path)!=directory:
        raise RuntimeError('invalid synthetic credential directory')
    folder=os.open(path,_DIR_FLAGS)
    try:
        st=os.fstat(folder)
        if st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)!=0o700:
            raise RuntimeError('invalid synthetic credential directory ownership')
        fd=os.open('owner-token',_FILE_FLAGS,dir_fd=folder)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1 or stat.S_IMODE(st.st_mode)!=0o400 or st.st_size>129:
                raise RuntimeError('invalid synthetic credential file')
            return os.read(fd,130)
        finally:os.close(fd)
    finally:os.close(folder)

def owner_token():
    directory=os.environ.get('CREDENTIALS_DIRECTORY')
    if not directory or not Path(directory).is_absolute():
        raise RuntimeError('systemd credential directory required')
    value=read_systemd_credential(directory) if directory==_SYSTEMD_DIRECTORY else read_synthetic_credential(directory)
    return decode_token(value)

def decode_token(value):
    if type(value) is not bytes:raise RuntimeError('invalid credential format')
    if value.endswith(b'\n'):value=value[:-1]
    if not re.fullmatch(rb'[A-Za-z0-9_-]{43,128}',value):
        raise RuntimeError('invalid credential format')
    return value.decode('ascii')

def app_token(route):
    if type(route) is not str or route not in _APP_CONFIG:raise RuntimeError('unknown app instance')
    expected=_APP_CONFIG[route][1]
    if os.environ.get('CREDENTIALS_DIRECTORY')!=expected:
        raise RuntimeError('app-only credential directory required')
    # No owner credential or synthetic path fallback in app-only mode.
    return decode_token(read_systemd_credential(expected,app_only=True))

