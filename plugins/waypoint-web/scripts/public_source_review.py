"""Source-only review packaging for the public Waypoint client.

No installable plugin manifests, account references, receipt handling, private
configuration, provider, credential or deployment logic. Only exact committed
public-source paths are accepted; public CI cannot create a registered wrapper.
"""
from __future__ import annotations
import argparse, hashlib, io, json, os, re, stat, subprocess, sys, zipfile
from pathlib import Path

PREFIX = "plugins/waypoint-web/"
# Explicit inventory is part of the review; changing it requires source review.
FILES = (
    'AGENTS.md',
    'NOTICE',
    'README.md',
    'SOURCE-PROVENANCE.md',
    'docs/HEALTH_CLIENT_CONTRACT.md',
    'docs/LEARNING_STUDY_CONTRACT.md',
    'docs/OWNER_LOCAL_PACKAGING.md',
    'docs/REMINDERS_PROVIDER_CONTRACT.md',
    'manifest.example.json',
    'scripts/owner_local_package.py',
    'scripts/direct_remote_package.py',
    'scripts/public_source_review.py',
    'scripts/test_client_offline.sh',
    'skills/waypoint-calendar/SKILL.md',
    'skills/waypoint-goals/SKILL.md',
    'skills/waypoint-habits/SKILL.md',
    'skills/waypoint-health/SKILL.md',
    'skills/waypoint-learning/SKILL.md',
    'skills/waypoint-memory/SKILL.md',
    'skills/waypoint-reminders/SKILL.md',
    'tests/test_owner_local_package.py',
    'tests/test_direct_remote_package.py',
    'tests/test_public_source_review.py',
    'ui/index.html',
    'ui/inline_bundle.py',
    'ui/package-lock.json',
    'ui/package.json',
    'ui/src/App.tsx',
    'ui/src/Calendar.tsx',
    'ui/src/Goals.tsx',
    'ui/src/Habits.tsx',
    'ui/src/HealthTab.tsx',
    'ui/src/Learning.tsx',
    'ui/src/LearningStudyPlan.tsx',
    'ui/src/Memory.tsx',
    'ui/src/Reminders.tsx',
    'ui/src/calcom-contract.ts',
    'ui/src/calendar-contract.ts',
    'ui/src/calendar-sample.ts',
    'ui/src/calendar.css',
    'ui/src/contracts.ts',
    'ui/src/goals-contract.ts',
    'ui/src/goals.css',
    'ui/src/habitHistoryProjection.ts',
    'ui/src/habitsProjection.ts',
    'ui/src/health-contract.ts',
    'ui/src/health-example.ts',
    'ui/src/health.css',
    'ui/src/host.ts',
    'ui/src/learning-contract.ts',
    'ui/src/learning-study-contract.ts',
    'ui/src/learning.css',
    'ui/src/main.css',
    'ui/src/main.tsx',
    'ui/src/memory-contract.ts',
    'ui/src/memory.css',
    'ui/src/reminders-presentation.ts',
    'ui/src/reminders-tree.ts',
    'ui/src/reminders.css',
    'ui/src/shell.css',
    'ui/tests/calendar-contract.test.ts',
    'ui/tests/health-contract.test.cjs',
    'ui/tests/host-resource-id.test.ts',
    'ui/tests/learning-study.test.ts',
    'ui/tests/memory.test.ts',
    'ui/tests/reminders-contract.test.tsx',
    'ui/tsconfig.json',
    'ui/vite.config.mjs',
)
REVIEW_ONLY = "NOT_INSTALLABLE.txt"
RECEIPT = "SOURCE_REVIEW.json"
PUBLIC_REPO = "wtf403/waypoint"
MAX_FILE = 1_048_576
MAX_TOTAL = 8_388_608

def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git","-C",str(root),*args])

def deny_sensitive(name: str, raw: bytes):
    text = raw.decode("utf-8",errors="strict")
    # Public source hygiene signal, not authorization or a comprehensive
    # secret scanner. A separate ownership/source review is always required.
    patterns = (
        r"(?:plugin_)?asdk_app_[0-9a-f]{32}\b",
        r"(?:connector_|templated_apps_)[A-Za-z0-9_-]{16,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"\b(?:gh[pousr]_|sk-)[A-Za-z0-9_-]{20,}",
        r"\beyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
        r"/(?:opt|root|Users|home|tmp)/[A-Za-z0-9._-]+",
        r"\b(?:127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)\b",
    )
    if any(re.search(p,text,re.IGNORECASE) for p in patterns):
        raise ValueError(f"Review required for sensitive-looking content in {name}")
    # Two fixed reserved-domain literals are credential-rejection test
    # cases, not real identities. This is not a broad exception.
    for address in re.findall(r"\b[A-Z0-9_.+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",text,re.I):
        if name!="ui/tests/learning-study.test.ts" or address not in {"b"+"@example.invalid","pass"+"@example.invalid"}:
            raise ValueError(f"Unexpected email-like content in {name}")
    for u in re.findall(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b",text,re.I):
        # Only the clearly fictional deterministic test UUIDs are allowed.
        if not (name.startswith("ui/tests/") and re.fullmatch(r"00000000-0000-4000-8000-00000000000[1-9]",u)):
            raise ValueError(f"Unexpected identifier-like content in {name}")

def check_files(values: dict[str, bytes]):
    if set(values)!=set(FILES):
        raise ValueError("Public source inventory changed; review exact paths")
    if len(values)!=len(FILES) or sum(map(len,values.values()))>MAX_TOTAL:
        raise ValueError("Invalid public source bounds")
    for n,data in values.items():
        if len(data)>MAX_FILE: raise ValueError("Source member exceeds size bound")
        deny_sensitive(n,data)
    descriptor=json.loads(values["manifest.example.json"])
    if descriptor!={
       "kind":"waypoint-public-source-review","schemaVersion":1,"installableChatGPTPlugin":False,
       "displayName":"Waypoint","registeredAppReference":None,"remoteMcpRegistration":None,
       "note":"This deliberately non-installable descriptor is for public source validation only.",
    }: raise ValueError("The public example must remain intentionally non-installable")
    for n in FILES:
        if n.endswith("/SKILL.md"):
            skill=Path(n).parent.name
            if not values[n].startswith(b"---\n") or f"\nname: {skill}\n".encode() not in values[n].split(b"\n---\n",1)[0]+b"\n":
                raise ValueError("Public skill title/path mismatch")
    return values

def from_commit(root:Path,commit:str):
    if not re.fullmatch(r"[0-9a-f]{40}",commit) or git(root,"cat-file","-t",commit).strip()!=b"commit":
        raise ValueError("Exact Git commit SHA required")
    records={}
    for row in git(root,"ls-tree","-r","-z","--full-tree",commit,"--",PREFIX).split(b"\0"):
        if not row:continue
        meta,path=row.split(b"\t",1)
        mode,kind,oid=meta.decode("ascii").split()
        n=path.decode("utf-8").removeprefix(PREFIX)
        if mode!="100644" or kind!="blob" or n in records or not re.fullmatch(r"[0-9a-f]{40}",oid):
            raise ValueError("Only exact regular tracked public source files")
        if n not in FILES:raise ValueError("Unexpected tracked public source file")
        size=int(git(root,"cat-file","-s",oid))
        if not 0<=size<=MAX_FILE:raise ValueError("Source member too large")
        data=git(root,"cat-file","blob",oid)
        if len(data)!=size:raise ValueError("Source object size mismatch")
        records[n]=data
    return check_files(records)

def from_working_tree(root:Path):
    plugin=root/PREFIX
    # Used only for pre-commit review/tests; reject unknown tracked paths and
    # symlink/missing expected entries. CI packages from committed object bytes.
    tracked={p.decode().removeprefix(PREFIX) for p in git(root,"ls-files","-z","--",PREFIX).split(b"\0") if p}
    if tracked!=set(FILES):raise ValueError("Unexpected or missing staged public source file")
    records={}
    for n in FILES:
        p=plugin/n
        if p.resolve()!=p.absolute() or not stat.S_ISREG(p.stat().st_mode) or p.is_symlink():
            raise ValueError("Only regular source files in reviewed directory")
        records[n]=p.read_bytes()
    return check_files(records)

def archive(values:dict[str,bytes],commit:str):
    check_files(values)
    if not re.fullmatch(r"[0-9a-f]{40}",commit):raise ValueError("Exact source reference required")
    entries={f"waypoint-public-source-review/{k}":v for k,v in values.items()}
    entries[REVIEW_ONLY]=b"NONINSTALLABLE PUBLIC SOURCE REVIEW. This contains no registered app, runtime or deployment.\n"
    entries[RECEIPT]=(json.dumps({
      "kind":"waypoint-public-source-review","installable_chatgpt_plugin":False,"source_commit":commit,
      "files":{k:hashlib.sha256(v).hexdigest() for k,v in sorted(values.items())}
    },sort_keys=True,indent=2)+"\n").encode()
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_STORED) as z:
        for n,v in sorted(entries.items()):
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_STORED
            z.writestr(i,v)
    raw=buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sorted(z.namelist())!=sorted(entries) or z.testzip() is not None:
            raise ValueError("Source archive readback failure")
        for n,v in entries.items():
            if z.read(n)!=v:raise ValueError("Source archive byte mismatch")
        if any(Path(n).name in ("plugin.json",".app.json","mcp.json","registration.json") for n in z.namelist()):
            raise ValueError("Installable or account-bound manifest forbidden")
    return raw

def verify_public_ci(env=None):
    env=os.environ if env is None else env
    if env.get("GITHUB_ACTIONS")!="true" or env.get("GITHUB_REPOSITORY")!=PUBLIC_REPO or env.get("GITHUB_REF")!="refs/heads/main" or env.get("GITHUB_EVENT_NAME")!="push":
        raise ValueError("Public review archive is limited to owner main-push CI")
    event=json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    repo=event.get("repository",{})
    if repo.get("full_name")!=PUBLIC_REPO or repo.get("private") is not False or repo.get("visibility")!="public" or event.get("ref")!="refs/heads/main":
        raise ValueError("Public repository identity/visibility mismatch")
    return Path(env["GITHUB_WORKSPACE"]).resolve()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["check-index","ci-source"])
    p.add_argument("--root",type=Path,default=Path.cwd())
    p.add_argument("--output-dir",type=Path)
    a=p.parse_args()
    if a.mode=="check-index":
        vals=from_working_tree(a.root.resolve());print("Public source allowlist verified:",len(vals),"files");return
    root=verify_public_ci()
    commit=os.environ["GITHUB_SHA"]
    if git(root,"rev-parse","HEAD").decode().strip()!=commit:raise ValueError("Actual checked out source SHA mismatch")
    vals=from_commit(root,commit)
    raw=archive(vals,commit)
    if raw!=archive(vals,commit):raise ValueError("Archive not reproducible")
    if a.output_dir is None:raise ValueError("Explicit source-review output directory required")
    out=a.output_dir.resolve();out.mkdir(parents=True,exist_ok=True)
    name=f"waypoint-public-source-review-{commit}.zip"
    with (out/name).open("xb") as f:f.write(raw)
    with (out/(name+".sha256")).open("x",encoding="ascii") as f:f.write(hashlib.sha256(raw).hexdigest()+"  "+name+"\n")
    print("NONINSTALLABLE source-only artifact",name,len(raw),"bytes")
if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as e:
        print(f"Public source validation failed: {type(e).__name__}",file=sys.stderr);raise SystemExit(1)
