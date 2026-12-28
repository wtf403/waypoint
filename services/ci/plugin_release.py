"""Owner-private app-only ZIP promotion and staging admission; no activation."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import re
import sys
import zipfile
import importlib.util

REPO='review-required/waypoint-services'
REPOSITORY_ID=0
ICON_SHA='73c8e44f9c722bf913ecb63e7ebbafb5f5273c5c6926c98d2665bded284f50a7'
ASSETS={'app.json','app/index.html','app/icon.svg','SHA256SUMS'}
MAX_ARCHIVE=524288
MODE='plugin-app-only-staging-v1'
ROOT=Path(__file__).resolve().parent.parent

def require(value,message):
    if not value:raise ValueError(message)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(doc):return (json.dumps(doc,sort_keys=True,separators=(',',':'))+'\n').encode()
def unique(items):
    out={}
    for k,v in items:
        require(k not in out,'duplicate JSON property');out[k]=v
    return out
def parse(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
def exact_hash(value,length=64):
    return type(value) is str and re.fullmatch('[0-9a-f]{'+str(length)+'}',value) is not None
def approved_intent(commit,version,filename,package_sha,ui_sha,prior,operator):
    require(exact_hash(commit,40),'immutable source commit required')
    require(type(version) is str and re.fullmatch(r'0\.2\.(?:[89]|[1-9][0-9]+)',version),'strict newer app version required')
    require(type(filename) is str and re.fullmatch(r'waypoint-[A-Za-z0-9._-]{1,120}-APP-ONLY(?:-PROPOSAL)?\.zip',filename),'exact app-only ZIP basename required')
    require(all(exact_hash(x) for x in (package_sha,ui_sha,prior,operator)),'exact release/operator hashes required')
    return dict(schemaVersion=1,mode=MODE,component='plugin',repository=REPO,repositoryId=REPOSITORY_ID,
                sourceCommit=commit,version=version,packageFilename=filename,packageSha256=package_sha,
                uiSha256=ui_sha,previousReceiptSha256=prior,operatorBundleSha256=operator,
                disposition='staging-only-not-activated')
def validate_intent(doc):
    require(type(doc) is dict,'invalid intent')
    exp=approved_intent(*[doc.get(k) for k in ('sourceCommit','version','packageFilename','packageSha256','uiSha256','previousReceiptSha256','operatorBundleSha256')])
    require(set(doc)==set(exp) and all(type(doc[k]) is type(v) and doc[k]==v for k,v in exp.items()),'invalid repository/component intent')
    return exp
def validate_archive(raw,intent,icon_sha=ICON_SHA):
    validate_intent(intent)
    require(type(raw) is bytes and 0<len(raw)<=MAX_ARCHIVE and sha(raw)==intent['packageSha256'],'archive size or approved hash mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        require(set(names)==ASSETS and len(names)==4,'app-only ABI: wrong inventory')
        require(all(0<i.file_size<=MAX_ARCHIVE and not i.is_dir() and not i.flag_bits&1 and
                    i.compress_type==zipfile.ZIP_STORED and stat.S_IFMT(i.external_attr>>16)==stat.S_IFREG
                    for i in z.infolist()),'app-only ABI: unexpected entry')
        require(sum(i.file_size for i in z.infolist())<=MAX_ARCHIVE,'app-only ABI: too large')
        files={n:z.read(n) for n in names}
    hashes={}
    for line in files['SHA256SUMS'].decode('ascii').splitlines():
        m=re.fullmatch(r'([0-9a-f]{64})  ([a-zA-Z0-9./_-]+)',line)
        require(m and m[2] in ASSETS-{'SHA256SUMS'} and m[2] not in hashes,'invalid manifest')
        hashes[m[2]]=m[1]
    require(hashes=={n:sha(files[n]) for n in ASSETS-{'SHA256SUMS'}},'app-only manifest mismatch')
    desc=parse(files['app.json'])
    exp={'route':'life-os','server_name':'life-os-preview','title':'Waypoint','tool_name':'life_os.open',
         'resource_uri':'ui://life-os-preview/today-v'+intent['version'],'html_sha256':intent['uiSha256']}
    require(desc==exp and sha(files['app/index.html'])==intent['uiSha256'] and sha(files['app/icon.svg'])==icon_sha,
            'app identity or approved asset changed')
    require(not re.search(rb'<(?:script|link)[^>]+(?:src|href)=',files['app/index.html'],re.I),
            'external script/style forbidden')
    files['app/index.html'].decode('utf-8')
    return files
def read_regular(path,limit):
    require(path==path.resolve() and path.is_file(),'noncanonical source file')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        s=os.fstat(f.fileno());require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=limit,'unexpected file')
        data=f.read(limit+1);after=os.fstat(f.fileno())
        require(len(data)==s.st_size and (s.st_dev,s.st_ino,s.st_mtime_ns,s.st_ctime_ns,s.st_size)==
                 (after.st_dev,after.st_ino,after.st_mtime_ns,after.st_ctime_ns,after.st_size),'file changed while reading')
    return data
def pack_source(root,out,intent):
    require(REPOSITORY_ID > 0, "Public source snapshot has no reviewed private publication binding")
    validate_intent(intent)
    root=root.resolve(strict=True)
    # Exact known source build; never turn unrelated review-only ZIP into a release.
    built=read_regular(root/'plugin/web/apps-sdk-ui/Waypoint-Apps-SDK-UI.html',MAX_ARCHIVE)
    approved=read_regular(root/'plugin/app/index.html',MAX_ARCHIVE)
    require(built==approved and sha(built)==intent['uiSha256'],'rebuilt UI differs from exact tracked approved asset')
    require(out.resolve()==out and out.is_dir() and not out.is_relative_to(root),'output must be external directory')
    require(not list(out.iterdir()),'output directory must be fresh')
    # Reuse reviewed package ABI and deterministic bytes, not an alternate packer.
    spec=importlib.util.spec_from_file_location('waypoint_layout',root/'sync/layout.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    require(mod.REPOSITORY==REPO and mod.REPOSITORY_ID==REPOSITORY_ID,'incorrect private layout repository')
    package=out/intent['packageFilename']
    mod.pack_app(root,package)
    data=read_regular(package,MAX_ARCHIVE)
    validate_archive(data,intent)
    with (out/'DEPLOYMENT-INTENT.json').open('xb') as f:f.write(canonical(intent))
    return intent
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--commit',required=True);p.add_argument('--version',required=True);p.add_argument('--filename',required=True)
    p.add_argument('--package-sha',required=True);p.add_argument('--ui-sha',required=True);p.add_argument('--prior',required=True);p.add_argument('--operator',required=True)
    a=p.parse_args();intent=approved_intent(a.commit,a.version,a.filename,a.package_sha,a.ui_sha,a.prior,a.operator)
    require(os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_REPOSITORY_ID')==str(REPOSITORY_ID)
            and os.environ.get('GITHUB_REF')=='refs/heads/main' and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
            and os.environ.get('GITHUB_SHA')==a.commit,'unexpected private repo/branch/commit trigger')
    pack_source(a.root,a.out,intent)
    print(canonical(intent).decode().strip())
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,zipfile.BadZipFile):print('Plugin promotion denied (exact approved shape/hash required)',file=sys.stderr);raise SystemExit(1) from None
