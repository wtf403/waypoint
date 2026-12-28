"""Produce deterministic *review-only* artifacts. Never deploy these archives."""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import stat
import zipfile

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 8_000_000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_layout(root):
    p = root / 'sync/layout.py'
    spec = importlib.util.spec_from_file_location('waypoint_layout', p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mapped,optional=mod.load_inventory(root)
    return mod,mapped,optional

def pack(root, module, commit, out):
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('expected immutable Git commit SHA')
    mod,mapped,optional = load_layout(root)
    if module not in mod.SERVICES:raise ValueError("unknown service")
    names=sorted({p for p in mapped.values() if p.startswith(module+'/')}
                 | {p for p in optional if p.startswith(module+'/')})
    if module=='sync':names += ['sync/layout.py',mod.META,'sync/source-provenance.json']
    if not names:raise ValueError("service has no reviewed source")
    source = {n:mod.read(root,n) for n in names}
    files = dict(source) if module!='plugin' else {
        'preview/index.html':mod.read(root,'plugin/web/apps-sdk-ui/Waypoint-Apps-SDK-UI.html',524288),
        'source-layout.json':mod.read(root,mod.META,100000)
    }
    # Build artifact lives outside source, refuses empty/oversized or non-self-contained output.
    if module=='plugin':
        html=files['preview/index.html']
        if not html or re.search(rb'<(?:script|link)[^>]+(?:src|href)=',html,re.I):
            raise ValueError('not a self-contained preview')
    manifest = {'schemaVersion':1,'component':module,'commit':commit,'disposition':'review-only-not-deployable',
                'sourceHashes':{k:sha(v) for k,v in sorted(source.items())},
                'sourceOnly':[p for p in optional if p.startswith(module+'/')],
                'privateRepositoryId':mod.REPOSITORY_ID,
                'legacyPaths':{k:v for k,v in sorted(mapped.items()) if v.startswith(module+'/')},
                'files':{k:sha(v) for k,v in sorted(files.items())}}
    files['REVIEW-MANIFEST.json']=(json.dumps(manifest,sort_keys=True,separators=(',',':'))+'\n').encode()
    if sum(map(len,files.values()))>LIMIT:
        raise ValueError('review artifact exceeds source budget')
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_STORED) as z:
        for n,v in sorted(files.items()):
            info=zipfile.ZipInfo(n,(1980,1,1,0,0,0));info.create_system=3
            info.external_attr=(stat.S_IFREG|0o600)<<16; z.writestr(info,v)
    data=stream.getvalue()
    # No deployable name or outer signature; read back exact content inventory.
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.namelist()!=sorted(files) or any(z.read(n)!=v for n,v in files.items()):
            raise ValueError('ZIP readback mismatch')
    if not out.name.endswith('-REVIEW-ONLY.zip'):
        raise ValueError('review-only suffix required')
    with out.open('xb') as f:f.write(data)
    out.chmod(0o600)
    return {'archiveSha256':sha(data),'entries':len(files),'component':module,'disposition':manifest['disposition']}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('module',choices=['plugin','sync','reminders','memory','notebook','learning','calendar','health','habits','goals'])
    p.add_argument('commit')
    p.add_argument('output',type=Path)
    p.add_argument('--root',type=Path,default=ROOT)
    a=p.parse_args()
    print(json.dumps(pack(a.root.resolve(),a.module,a.commit,a.output),sort_keys=True))
