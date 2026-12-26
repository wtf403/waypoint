"""Owner-local, offline registered-app wrapper helper.

This never registers an app or verifies the truth of an account ID. The owner
must first verify the actual supported registration and approve the mapping.
The public source-review workflow must not run this builder. All input
registration information and output remain outside the public checkout.
"""
from __future__ import annotations
import argparse, datetime, hashlib, io, json, os, re, stat, subprocess, zipfile
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
FIELDS = {"registered_app_technical_id","registered_mcp_url","verified_at_utc",
          "existing_package_slug","package_version","description",
          "same_account_verified","oauth_connection_verified","read_only_scope_verified",
          "package_metadata_approved","reviewed_text_sha256","skills_approved"}
WEB_PENDING = "registered-web-install-auth-pending"
WEB_PENDING_NAME = "waypoint-owner-local-WEB-INSTALL-CANDIDATE-AUTH-PENDING.zip"
WEB_PENDING_SUFFIX = " Recipient OAuth sign-in and authenticated access pending verification."
WEB_PENDING_FLAGS = {"current_registered_app_identity_verified","registered_remote_resource_metadata_reviewed",
    "eligible_web_ios_app_profile_reviewed","native_global_sidebar_entrypoint_reviewed",
    "responsive_mobile_resource_contract_reviewed","declared_read_scope_contract_reviewed",
    "private_artifact_audience_approved","recipient_oauth_pending"}
WEB_PENDING_FIELDS = (FIELDS-{"oauth_connection_verified","read_only_scope_verified"})|WEB_PENDING_FLAGS|{"review_stage"}
SKILLS = {f"skills/waypoint-{tab}/SKILL.md" for tab in ("habits","goals","reminders","calendar","memory","health","learning")}
TEXT = SKILLS | {"docs/REMINDERS_PROVIDER_CONTRACT.md"}
APP_ID = re.compile(r"(?:plugin_)?asdk_app_[0-9a-f]{32}\Z")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")

def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("Duplicate receipt field")
        result[k]=v
    return result

def forbid_ci(env=None):
    env=os.environ if env is None else env
    if any(k in env for k in ("CI","GITHUB_ACTIONS","GITHUB_WORKSPACE","GITHUB_EVENT_PATH",
                               "GITHUB_RUN_ID","GITHUB_REPOSITORY","GITHUB_REF","RUNNER_TEMP")):
        raise ValueError("Owner registration packaging is forbidden in CI")

def outside_repo(root:Path, path:Path):
    root=root.resolve();path=path.absolute()
    if path.resolve()!=path or path.is_relative_to(root):
        raise ValueError("Receipt and output must stay outside the public checkout, with no symlink")
    # Refuse other Git worktrees too, not just this public source checkout.
    # This helper cannot tell which unrelated repository might be public.
    if any((candidate/".git").exists() for candidate in (path,*path.parents)):
        raise ValueError("Receipt and output must stay outside all Git worktrees")
    return path

def private_regular(root:Path,path:Path):
    p=outside_repo(root,path);info=p.stat()
    if not stat.S_ISREG(info.st_mode) or p.is_symlink() or info.st_nlink!=1 or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077 or info.st_size>8192:
        raise ValueError("Receipt must be an owner-only regular file outside the repository")
    return p

def private_directory(root:Path,path:Path):
    p=outside_repo(root,path);info=p.stat()
    if not stat.S_ISDIR(info.st_mode) or p.is_symlink() or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077:
        raise ValueError("Output directory must be owner-only and outside the repository")
    return p

def canonical_https_mcp(value):
    # Syntax only. The specific endpoint remains in the owner-private receipt
    # and is independently verified there; this function does not connect.
    if not isinstance(value,str) or len(value)>300 or re.search(r"[\x00-\x20\x7f\\]",value):
        return False
    try:
        u=urlsplit(value)
        host=u.hostname
        if u.scheme!="https" or not host or u.netloc!=host or u.path!="/mcp" or u.query or u.fragment or u.username or u.password:
            return False
        # Use a canonical ASCII DNS host (not localhost, an IP, a port, or
        # a relative/private-locator syntax). No DNS/network operation here.
        labels=host.split(".")
        if len(host)>253 or len(labels)<2 or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",label) for label in labels):
            return False
        if not re.fullmatch(r"(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})",labels[-1]) or labels[-1] in {"localhost","local","internal","home"}:
            return False
        return value=="https://"+host+"/mcp"
    except (ValueError,UnicodeError):
        return False

def pending_endpoint(value):
    if not canonical_https_mcp(value):
        return False
    host=urlsplit(value).hostname
    return (host.split(".")[-1] not in {"invalid","test","example"} and
            host not in {"example.com","example.net","example.org"} and
            not any(host.endswith("."+x) for x in ("example.com","example.net","example.org")))


def validate_receipt(value, *, install_candidate=False, with_digest=True):
    if type(install_candidate) is not bool:raise ValueError("Explicit registered review stage required")
    fields=(WEB_PENDING_FIELDS|({"reviewed_fields_sha256"} if with_digest else set())
            if install_candidate else FIELDS)
    if type(value) is not dict or set(value)!=fields:raise ValueError("Exact owner-reviewed receipt required")
    flags={"same_account_verified","package_metadata_approved","skills_approved"}|(
        WEB_PENDING_FLAGS if install_candidate else {"oauth_connection_verified","read_only_scope_verified"})
    if any(value[k] is not True for k in flags):
        raise ValueError("All independent owner-review gates for the selected stage required")
    if install_candidate and value["review_stage"]!=WEB_PENDING:
        raise ValueError("Registered install receipt must explicitly mark pending recipient OAuth")
    raw=value["registered_app_technical_id"]
    if not isinstance(raw,str) or not APP_ID.fullmatch(raw):raise ValueError("Verified registered app reference required")
    id_=raw.removeprefix("plugin_")
    if len(set(id_.removeprefix("asdk_app_")))<2:raise ValueError("Placeholder reference rejected")
    if not (pending_endpoint(value["registered_mcp_url"]) if install_candidate else canonical_https_mcp(value["registered_mcp_url"])):
        raise ValueError("Canonical HTTPS /mcp endpoint must be independently verified")
    t=value["verified_at_utc"]
    if not isinstance(t,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",t):raise ValueError("Verified UTC time required")
    observed=datetime.datetime.strptime(t,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    age=datetime.datetime.now(datetime.timezone.utc)-observed
    if age<datetime.timedelta() or (install_candidate and age>datetime.timedelta(days=90)):
        raise ValueError("Verification expired or in the future")
    slug=value["existing_package_slug"]
    if not isinstance(slug,str) or len(slug)>64 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",slug):raise ValueError("Existing approved slug required")
    ver=value["package_version"]
    if not isinstance(ver,str) or not VERSION.fullmatch(ver):raise ValueError("Reviewed release version required")
    d=value["description"]
    if not isinstance(d,str) or not 1<=len(d.strip())<=240 or re.search(r"[\x00-\x1f\x7f]",d) or re.search(r"(?:asdk_app_[0-9a-f]{32}|\b(?:gh[pousr]_|sk-)[A-Za-z0-9_-]{20,})",d):
        raise ValueError("Approved public-facing description required")
    if install_candidate and len(d)+len(WEB_PENDING_SUFFIX)>240:
        raise ValueError("Pending package description and explicit status must fit")
    if install_candidate and with_digest and (type(value["reviewed_fields_sha256"]) is not str or
                                               not HASH.fullmatch(value["reviewed_fields_sha256"])):
        raise ValueError("Exact registered candidate review digest required")
    hashes=value["reviewed_text_sha256"]
    if type(hashes) is not dict or set(hashes)!=TEXT or any(not isinstance(h,str) or not HASH.fullmatch(h) for h in hashes.values()):
        raise ValueError("Exact reviewed text hashes required")
    return id_

def text_files(plugin:Path,hashes):
    result={}
    for name in sorted(TEXT):
        p=plugin/name
        if p.resolve()!=p.absolute() or p.is_symlink() or not p.is_file() or p.stat().st_size>32768:
            raise ValueError("Only reviewed regular text files")
        data=p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=hashes[name]:raise ValueError("Reviewed text hash mismatch")
        data.decode("utf-8",errors="strict")
        result[name]=data
    return result

def wrapper_bytes(receipt,app_id,files,*,install_candidate=False):
    if set(files)!=TEXT:raise ValueError("Exact eight reviewed skill/reference files required")
    description=receipt["description"]+(WEB_PENDING_SUFFIX if install_candidate else "")
    docs={
        "plugin.json":{"$schema":SCHEMA,"name":receipt["existing_package_slug"],"version":receipt["package_version"],
                       "description":description,"extensions":{"com.openai":{"apps":"./.app.json","interface":{"displayName":"Waypoint"}}}},
        ".app.json":{"apps":{"waypoint":{"id":app_id,"required":True}}},
    }
    entries={k:(json.dumps(v,sort_keys=True,indent=2)+"\n").encode() for k,v in docs.items()}
    entries.update(files);buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_STORED) as z:
        for n,v in sorted(entries.items()):
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;z.writestr(i,v)
    raw=buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.namelist()!=sorted(entries) or z.testzip() is not None:raise ValueError("Owner wrapper ZIP readback failed")
        if any(z.read(k)!=v for k,v in entries.items()):raise ValueError("Owner wrapper ZIP byte mismatch")
    return raw

def pending_review_digest(receipt,data):
    exact={k:receipt[k] for k in WEB_PENDING_FIELDS}
    payload={"stage":WEB_PENDING,"receipt":exact,"archive_sha256":hashlib.sha256(data).hexdigest()}
    return hashlib.sha256((json.dumps(payload,sort_keys=True,indent=2,ensure_ascii=False)+"\n").encode()).hexdigest()


def read_pending_receipt(root,path):
    path=private_regular(root,path)
    private_directory(root,path.parent)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_nlink!=1 or s.st_mode&0o077 or not 0<s.st_size<=8192:
            raise ValueError("Invalid owner-private registration receipt")
        raw=f.read(8193)
    if len(raw)>8192:raise ValueError("Invalid receipt bounds")
    def nonfinite(_):raise ValueError("Invalid JSON constant")
    return json.loads(raw,object_pairs_hook=unique,parse_constant=nonfinite)


def build(plugin:Path,receipt_path:Path,output_dir:Path|None,*,install_candidate=False,review_hash=False):
    forbid_ci()
    if review_hash and not install_candidate:raise ValueError("Review hash is only for the separate install candidate")
    root=Path(subprocess.check_output(["git","-C",str(plugin),"rev-parse","--show-toplevel"]).decode().strip()).resolve()
    if not plugin.resolve().is_relative_to(root):raise ValueError("Invalid client source checkout")
    if install_candidate:
        receipt=read_pending_receipt(root,receipt_path)
    else:
        receipt_path=private_regular(root,receipt_path)
        receipt=json.loads(receipt_path.read_text(encoding="utf-8"),object_pairs_hook=unique)
    app_id=validate_receipt(receipt,install_candidate=install_candidate,with_digest=not review_hash)
    files=text_files(plugin.resolve(),receipt["reviewed_text_sha256"])
    data=wrapper_bytes(receipt,app_id,files,install_candidate=install_candidate)
    if data!=wrapper_bytes(receipt,app_id,files,install_candidate=install_candidate):raise ValueError("Owner wrapper not deterministic")
    if install_candidate:
        bound=pending_review_digest(receipt,data)
        if review_hash:
            print(bound);return
        if receipt["reviewed_fields_sha256"]!=bound:raise ValueError("Exact reviewed registered candidate bytes changed")
    if output_dir is None:raise ValueError("Private output directory required")
    output_dir=private_directory(root,output_dir)
    os.umask(0o077)
    name=WEB_PENDING_NAME if install_candidate else "waypoint-owner-local.zip"
    archive=output_dir/name;digest=output_dir/(name+".sha256")
    # No replacement, printing private reference, network, upload or registration.
    if os.path.lexists(archive) or os.path.lexists(digest):raise ValueError("Fresh private output path required")
    with archive.open("xb") as f:f.write(data)
    try:
        with digest.open("x",encoding="ascii") as f:f.write(hashlib.sha256(data).hexdigest()+"  "+archive.name+"\n")
    except Exception:
        archive.unlink();raise
    if install_candidate:
        print("Private registered web install candidate; recipient OAuth and authenticated access pending. No upload or host availability verification performed.")
    else:
        print("Owner-local wrapper written to explicitly selected private directory; no upload performed.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reviewed-receipt",required=True,type=Path)
    p.add_argument("--private-output-dir",type=Path)
    p.add_argument("--install-candidate",action="store_true",help="Verified registered app identity/profile; recipient OAuth pending")
    p.add_argument("--review-hash",action="store_true",help="Bind exact registered candidate before private build")
    a=p.parse_args()
    try:build(Path(__file__).resolve().parents[1],a.reviewed_receipt,a.private_output_dir,
              install_candidate=a.install_candidate,review_hash=a.review_hash)
    except (ValueError,KeyError,TypeError,OSError,RecursionError,subprocess.CalledProcessError) as e:
        # Error details can contain paths/input; never echo a receipt or ID.
        raise SystemExit(f"Owner-local packaging refused: {type(e).__name__}")
if __name__=="__main__":main()
