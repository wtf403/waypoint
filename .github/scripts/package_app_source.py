#!/usr/bin/env python3
"""Proposed offline private app source packager; no app execution."""
import hashlib,json,re,stat,subprocess,sys,zipfile
from pathlib import Path

APPS={"wtf403/waypoint":("life-os","life-os-preview","Waypoint","life_os.open",r"ui://life-os-preview/today-v(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})")}
TAG=re.compile(r"v(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})")
SHA=re.compile(r"[0-9a-f]{40}")
FILES=("app.json","app/index.html","app/icon.svg")
MANIFEST="SHA256SUMS"
RUNTIME_FILES=('Dockerfile', 'compose.yaml', 'runtime/server.py', 'runtime/widget_stats.py', 'runtime/widget_stats.README.md', 'runtime/requirements-linux-cp312.sha256.lock', 'runtime/DEPENDENCY-PROVENANCE.md', 'runtime/README.md')
RUNTIME_MANIFEST="RUNTIME-SHA256SUMS"
FIELDS={"route","server_name","title","tool_name","resource_uri","html_sha256"}
MAX_SIZE=262144

def require(ok,message):
 if not ok:raise ValueError(message)
def sha(data):return hashlib.sha256(data).hexdigest()
def git(*args):
 return subprocess.run(["git",*args],check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=20).stdout
def blob(commit,path):
 require(path in (*FILES,MANIFEST,*RUNTIME_FILES,RUNTIME_MANIFEST),"unexpected member")
 rows=git("ls-tree","-z",commit,"--",path)
 require(rows.count(b"\0")==1 and rows.endswith(b"\0"),"missing or duplicate member")
 header,actual=rows[:-1].split(b"\t",1);mode,kind,oid=header.split(b" ")
 require(actual.decode("utf-8")==path and mode in (b"100644",b"100755") and kind==b"blob" and SHA.fullmatch(oid.decode("ascii")),"nonregular member")
 size=int(git("cat-file","-s",oid.decode("ascii")));require(0<size<=MAX_SIZE,"size outside bound")
 data=git("cat-file","blob",oid.decode("ascii"));require(len(data)==size,"size mismatch");return data
def strict_json(raw):
 def pairs(items):
  result={}
  for key,value in items:
   require(key not in result,"duplicate field");result[key]=value
  return result
 def constant(_):raise ValueError("invalid JSON constant")
 return json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=constant)
def package(repo,tag,commit,target):
 require(repo in APPS and TAG.fullmatch(tag) and SHA.fullmatch(commit),"invalid identity")
 require(git("rev-parse","--verify",f"refs/tags/{tag}^{{commit}}").decode().strip()==commit,"tag/commit mismatch")
 blobs={p:blob(commit,p) for p in (*FILES,MANIFEST,*RUNTIME_FILES,RUNTIME_MANIFEST)}
 entries={}
 for line in blobs[MANIFEST].decode("ascii").splitlines():
  match=re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_./-]+)",line);require(match is not None,"bad manifest")
  digest,p=match.groups();require(p in FILES and p not in entries,"bad/duplicate path");entries[p]=digest
 require(set(entries)==set(FILES) and all(sha(blobs[p])==entries[p] for p in FILES),"bad source manifest")
 runtime_entries={}
 for line in blobs[RUNTIME_MANIFEST].decode("ascii").splitlines():
  match=re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_./-]+)",line);require(match is not None,"bad runtime manifest")
  digest,p=match.groups();require(p in RUNTIME_FILES and p not in runtime_entries,"unexpected runtime path");runtime_entries[p]=digest
 require(set(runtime_entries)==set(RUNTIME_FILES) and all(sha(blobs[p])==runtime_entries[p] for p in RUNTIME_FILES),"bad runtime source manifest")

 descriptor=strict_json(blobs["app.json"]);route,server,title,tool,uri_pattern=APPS[repo]
 require(type(descriptor) is dict and set(descriptor)==FIELDS and all(type(v) is str and 0<len(v)<=256 for v in descriptor.values()),"bad descriptor")
 require((descriptor["route"],descriptor["server_name"],descriptor["title"],descriptor["tool_name"])==(route,server,title,tool) and re.fullmatch(uri_pattern,descriptor["resource_uri"]) and sha(blobs["app/index.html"])==descriptor["html_sha256"],"wrong app identity, URI or digest")
 # Owner must review exact HTML, SVG and host contract; hashes are not content security.
 target=Path(target);require(target.name==repo.split("/",1)[1]+"-source-"+tag+".zip" and target.parent.is_dir(),"unexpected output path")
 receipt=target.with_name(target.stem+".receipt.json")
 require(not target.exists() and not target.is_symlink() and not receipt.exists() and not receipt.is_symlink(),"output exists")
 with zipfile.ZipFile(target,"x",compression=zipfile.ZIP_STORED) as archive:
  for p,b in sorted(blobs.items()):
   info=zipfile.ZipInfo(p,(1980,1,1,0,0,0));info.create_system=3;info.external_attr=(stat.S_IFREG|0o644)<<16;archive.writestr(info,b)
 with zipfile.ZipFile(target) as archive:
  require(archive.namelist()==sorted(blobs) and archive.testzip() is None and all(archive.read(p)==b for p,b in blobs.items()),"archive readback failed")
 record={"schemaVersion":1,"repository":repo,"tag":tag,"commit":commit,"app":descriptor,
         "archive":{"name":target.name,"bytes":target.stat().st_size,"sha256":sha(target.read_bytes())},
         "files":[{"path":p,"bytes":len(blobs[p]),"sha256":sha(blobs[p])} for p in sorted(blobs)]}
 with receipt.open("x",encoding="utf-8") as out:
  json.dump(record,out,sort_keys=True,separators=(",",":"));out.write("\n")
 print(record["archive"]["sha256"],target.name)
if __name__=="__main__":
 try:
  require(len(sys.argv)==5,"usage: package-app-source.py REPO TAG COMMIT NEW_ZIP")
  package(*sys.argv[1:])
 except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError,zipfile.BadZipFile):
  sys.exit("Blocked: source package not verified; inspect partial output before retry.")
