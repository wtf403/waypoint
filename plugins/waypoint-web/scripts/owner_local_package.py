"""Owner-local native-compatible Connect-only Waypoint archive builder.

Public source only. Real current registration/eligibility and approved icon are
external owner-private inputs; no auth, network, upload, deployment, or CI
candidate generation. A SHA binding is not proof of eligibility or authorization.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, io, json, os, re, stat, struct, subprocess, zipfile, zlib
from pathlib import Path
from urllib.parse import urlsplit

REPOSITORY='wtf403/waypoint'
ORIGINS={'https://github.com/wtf403/waypoint','https://github.com/wtf403/waypoint.git','@'.join(('git','github.com:wtf403/waypoint.git'))}
SCHEMA='https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
FORMAT='registered-web-connect-v1'
CANONICAL_READ_SCOPE='waypoint.canonical.read'
GLOBAL_OPENER='life_os.open'
OUTPUT='waypoint-owner-local-WEB-APP-INSTALL-CANDIDATE-CONNECT-PENDING.zip'
MEMBERS={'plugin.json','.app.json','.codex-plugin/plugin.json','assets/icon.png'}
APP_ID=re.compile(r'(?:plugin_)?asdk_app_[0-9a-f]{32}\Z')
HASH=re.compile(r'[0-9a-f]{64}\Z')
VERSION=re.compile(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z')
FLAGS=frozenset({'app_registration_current_verified','required_app_access_reviewed',
 'web_mobile_app_availability_reviewed','connect_action_available_reviewed',
 'provider_profile_reviewed','global_sidebar_contract_reviewed','responsive_resource_reviewed',
 'artifact_audience_reviewed','recipient_distribution_authorized','same_account_verified',
 'package_metadata_approved','icon_rights_confirmed','read_only_scope_reviewed','owner_approved_private_archive'})
FIELDS=FLAGS|frozenset({'app_id','endpoint','resource','slug','version','repository','reviewed_at_utc','package_format',
 'profile_state','distribution_scope','recipient_authentication_state','user_oauth_consent_verified','sidebar_resource_uri','sidebar_tool_name','sidebar_entrypoint','scopes','icon_sha256'})
DIGEST='reviewed_fields_sha256'
DESCRIPTION='Open your authorized Waypoint dashboard. Connect after import to use read-only views.'

def sha(raw):return hashlib.sha256(raw).hexdigest()
def json_bytes(value):return (json.dumps(value,sort_keys=True,indent=2,ensure_ascii=True,allow_nan=False)+'\n').encode('ascii')
def unique(pairs):
 out={}
 for k,v in pairs:
    if k in out:raise ValueError('Duplicate review field')
    out[k]=v
 return out
def invalid_constant(_):raise ValueError('Invalid JSON constant')
def forbid_ci(env=None):
 env=os.environ if env is None else env
 if any(k in env for k in ('CI','GITHUB_ACTIONS','GITHUB_WORKSPACE','GITHUB_EVENT_PATH','GITHUB_RUN_ID','GITHUB_REPOSITORY','GITHUB_REF','RUNNER_TEMP')):raise ValueError('Owner-local registration packaging is forbidden in CI')
def outside_repo(root,path):
 root=root.resolve();path=path.absolute()
 if path.resolve()!=path or path.is_relative_to(root) or any((p/'.git').exists() for p in (path,*path.parents)):
    raise ValueError('Private inputs and output must be outside all Git worktrees, with no symlink')
 return path
def private_directory(root,path):
 p=outside_repo(root,path);s=p.lstat()
 if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode&0o077:raise ValueError('Owner-only private directory required')
 return p
def read_private(root,path,limit):
 p=outside_repo(root,path);private_directory(root,p.parent)
 fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
 with os.fdopen(fd,'rb') as f:
    s=os.fstat(f.fileno())
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_nlink!=1 or s.st_mode&0o077 or not 0<s.st_size<=limit:raise ValueError('Invalid owner-private regular input')
    raw=f.read(limit+1)
 if len(raw)!=s.st_size:raise ValueError('Invalid private input size')
 return raw
def canonical_https_mcp(value):
 if not isinstance(value,str) or len(value)>300 or re.search(r'[\x00-\x20\x7f\\%?#]',value):return False
 try:
    u=urlsplit(value);host=u.hostname
    if u.scheme!='https' or not host or u.netloc!=host or u.path!='/mcp' or u.query or u.fragment or u.username or u.password:return False
    labels=host.split('.')
    if len(host)>253 or len(labels)<2 or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',x) for x in labels):return False
    if not re.fullmatch(r'(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})',labels[-1]) or labels[-1] in {'local','localhost','home','internal','invalid','test','example'}:return False
    if host in {'example.com','example.net','example.org'} or any(host.endswith('.'+x) for x in ('example.com','example.net','example.org')):return False
    return value=='https://'+host+'/mcp'
 except (ValueError,UnicodeError):return False
def normalize_app_id(raw):
 if type(raw) is not str or not APP_ID.fullmatch(raw):raise ValueError('Verified registered technical app ID required')
 aid=raw.removeprefix('plugin_')
 if len(set(aid.removeprefix('asdk_app_')))<2:raise ValueError('Placeholder app reference rejected')
 return aid
def validate_receipt(value,*,with_digest=True):
 if type(value) is not dict or set(value)!=(FIELDS|({DIGEST} if with_digest else set())):raise ValueError('Exact current native Connect-only private review required')
 if any(value[k] is not True for k in FLAGS):raise ValueError('All independently reviewed eligibility, configured provider, audience and read-only contract gates required')
 if value['repository']!=REPOSITORY or value['package_format']!=FORMAT or value['profile_state']!='configured' or value['distribution_scope']!='authorized-recipients' or value['recipient_authentication_state']!='pending' or value['user_oauth_consent_verified'] is not False or value['sidebar_entrypoint']!='global' or value['sidebar_tool_name']!=GLOBAL_OPENER:raise ValueError('Wrong product, scope, configured profile or review stage')
 if value['slug']!='waypoint' or type(value['version']) is not str or not VERSION.fullmatch(value['version']):raise ValueError('Reviewed package identity/version required')
 if not canonical_https_mcp(value['endpoint']) or value['resource']!=value['endpoint']:raise ValueError('Current exact canonical HTTPS MCP resource required')
 uri=value['sidebar_resource_uri']
 if type(uri) is not str or not re.fullmatch(r'ui://[a-zA-Z0-9][a-zA-Z0-9._/-]{1,127}',uri) or '..' in uri or '//' in uri[5:]:raise ValueError('Reviewed hosted global UI resource required')
 scopes=value['scopes']
 if type(scopes) is not list or scopes!=[CANONICAL_READ_SCOPE]:raise ValueError('Exact canonical Waypoint read-only scope required; legacy and unrelated scopes forbidden')
 stamp=value['reviewed_at_utc']
 if type(stamp) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z',stamp):raise ValueError('Actual UTC review time required')
 age=dt.datetime.now(dt.timezone.utc)-dt.datetime.strptime(stamp,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
 if age<dt.timedelta() or age>dt.timedelta(days=90):raise ValueError('Actual registration review expired or not yet valid')
 if type(value['icon_sha256']) is not str or not HASH.fullmatch(value['icon_sha256']) or (with_digest and (type(value[DIGEST]) is not str or not HASH.fullmatch(value[DIGEST]))):raise ValueError('Exact reviewed icon/member digest required')
 result=dict(value);result['app_id']=normalize_app_id(value['app_id']);return result

def approved_icon(raw,expected):
 # Preserve exact owner-approved PNG, not native NOOP or third-party art.
 # Reject textual/private metadata chunks, external content, malformed images.
 if not isinstance(raw,bytes) or not 45<=len(raw)<=4*1024*1024 or sha(raw)!=expected or not raw.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Approved private icon PNG required')
 cursor=8;seen=[];allowed={b'IHDR',b'IDAT',b'IEND',b'sRGB',b'gAMA',b'cHRM',b'pHYs',b'sBIT'};dimensions=None;compressed=[]
 while cursor+12<=len(raw):
    size,kind=struct.unpack('>I4s',raw[cursor:cursor+8]);end=cursor+12+size
    if end>len(raw) or kind not in allowed:raise ValueError('Unexpected private PNG chunk')
    data=raw[cursor+8:cursor+8+size];crc=struct.unpack('>I',raw[end-4:end])[0]
    if zlib.crc32(kind+data)&0xffffffff!=crc:raise ValueError('Invalid PNG checksum')
    if not seen:
        if kind!=b'IHDR' or size!=13:raise ValueError('Invalid PNG header')
        w,h,depth,color,compression,filter_,interlace=struct.unpack('>IIBBBBB',data)
        if w!=h or not 48<=w<=1024 or compression or filter_ or interlace or depth!=8 or color not in (2,6):raise ValueError('Owner-approved square 8-bit noninterlaced RGB/RGBA PNG required')
        dimensions=(w,h,3 if color==2 else 4)
    elif kind==b'IDAT':
        if b'IDAT' in seen and seen[-1]!=b'IDAT':raise ValueError('Nonconsecutive PNG data')
        compressed.append(data)
    elif kind in seen or (b'IDAT' in seen and kind!=b'IEND'):raise ValueError('Unexpected repeated or trailing PNG chunk')
    seen.append(kind);cursor=end
    if kind==b'IEND':
        if size or cursor!=len(raw) or not compressed:raise ValueError('Invalid PNG end')
        w,h,channels=dimensions;stride=1+w*channels;bound=h*stride;decoder=zlib.decompressobj()
        try:pixels=decoder.decompress(b''.join(compressed),bound+1)
        except zlib.error:raise ValueError('Malformed PNG pixel data') from None
        if len(pixels)!=bound or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or any(pixels[i]>4 for i in range(0,bound,stride)):raise ValueError('Invalid bounded PNG pixel stream')
        return raw
 raise ValueError('Incomplete PNG icon')

def entries(review,icon):
 icon=approved_icon(icon,review['icon_sha256']);name=review['slug'];version=review['version'];interface={'displayName':'Waypoint','shortDescription':'View your read-only dashboard','logo':'./assets/icon.png','composerIcon':'./assets/icon.png'}
 manifest={'$schema':SCHEMA,'name':name,'version':version,'description':DESCRIPTION,'extensions':{'com.openai':{'apps':'./.app.json','interface':interface}}}
 overlay={'apps':'./.app.json','author':{'name':'Waypoint'},'name':name,'version':version,'description':DESCRIPTION,'keywords':[],
          'interface':{**interface,'longDescription':DESCRIPTION,'developerName':'Waypoint','category':'Other','capabilities':[],'defaultPrompt':None}}
 app={'apps':{name:{'id':review['app_id'],'required':True}}}
 return {'plugin.json':json_bytes(manifest),'.codex-plugin/plugin.json':json_bytes(overlay),'.app.json':json_bytes(app),'assets/icon.png':icon}
def reviewed_digest(review,files):
 if set(files)!=MEMBERS:raise ValueError('Unexpected native Connect-only members')
 return sha(json_bytes({'review':{k:review[k] for k in FIELDS},'members_sha256':{k:sha(v) for k,v in sorted(files.items())}}))
def zip_bytes(files):
 if set(files)!=MEMBERS:raise ValueError('Unexpected native Connect-only archive members')
 buf=io.BytesIO()
 with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_STORED) as z:
    for k,v in sorted(files.items()):
        i=zipfile.ZipInfo(k,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;z.writestr(i,v)
 raw=buf.getvalue()
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
    if z.namelist()!=sorted(files) or z.testzip() is not None or any(z.read(k)!=v for k,v in files.items()):raise ValueError('Archive readback mismatch')
 return raw
def write_pair(out,data):
 archive=out/OUTPUT;checksum=out/(OUTPUT+'.sha256')
 if os.path.lexists(archive) or os.path.lexists(checksum):raise ValueError('Refusing to overwrite private output')
 def write(path,raw):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:f.write(raw)
 write(archive,data)
 try:write(checksum,(sha(data)+'  '+OUTPUT+'\n').encode('ascii'))
 except BaseException:archive.unlink();raise

def build(plugin,receipt_path,icon_path,out,*,review_hash=False):
 forbid_ci()
 root=Path(subprocess.check_output(['git','-C',str(plugin),'rev-parse','--show-toplevel'],stderr=subprocess.DEVNULL).decode().strip()).resolve()
 origin=subprocess.check_output(['git','-C',str(root),'remote','get-url','origin'],stderr=subprocess.DEVNULL).decode().strip()
 if origin not in ORIGINS or plugin.resolve()!=root/'plugins/waypoint-web':raise ValueError('Exact existing Waypoint repository checkout required')
 raw=read_private(root,receipt_path,8192);review=validate_receipt(json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant),with_digest=not review_hash)
 icon=read_private(root,icon_path,4*1024*1024);files=entries(review,icon);bound=reviewed_digest(review,files)
 if review_hash:print(bound);return
 if review[DIGEST]!=bound:raise ValueError('Fresh exact four-member registered Connect-only review required')
 if out is None:raise ValueError('Owner-private output directory required')
 out=private_directory(root,out);data=zip_bytes(files)
 if reviewed_digest(review,entries(review,icon))!=bound or zip_bytes(files)!=data:raise ValueError('Native wrapper member drift')
 write_pair(out,data);print('Private eligible registered web/sidebar Connect-only candidate; recipient sign-in and physical iPhone acceptance pending. No upload.')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reviewed-receipt',required=True,type=Path);p.add_argument('--approved-icon',required=True,type=Path);p.add_argument('--private-output-dir',type=Path);p.add_argument('--review-hash',action='store_true');a=p.parse_args()
 try:build(Path(__file__).resolve().parents[1],a.reviewed_receipt,a.approved_icon,a.private_output_dir,review_hash=a.review_hash)
 except (ValueError,KeyError,TypeError,OSError,RecursionError,subprocess.CalledProcessError) as e:raise SystemExit('Owner-local packaging refused: '+type(e).__name__) from None
if __name__=='__main__':main()
