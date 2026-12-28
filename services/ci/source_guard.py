"""Review source inventory without reading or printing credential values."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parent.parent
def load_layout(root):
    spec=importlib.util.spec_from_file_location("waypoint_layout",root/"sync/layout.py")
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
INFRA=frozenset((".gitignore","README.md","CHANGELOG.md","SOURCE-HASHES.json",
                "sync/layout.py","sync/source-layout.json","sync/source-provenance.json",
                "ci/README.md","ci/runtime-fixture.lock","ci/calendar-fixture.lock",
                "ci/package_review.py","ci/test_package_review.py","ci/verify-service.sh","ci/source_guard.py",
                "ci/plugin_release.py","ci/plugin_stage_receiver.py","ci/test_plugin_release.py",
                "ci/PLUGIN-DEPLOYMENT.md",".github/workflows/plugin-deploy.yml",".github/workflows/plugin-desktop.yml",".github/workflows/waypoint-canonical-image.yml",".github/workflows/waypoint-web-review.yml"))
# High-confidence patterns only; never print matches or values. Pattern fragments
# intentionally avoid self-matching this scanner's own source text.
PATTERNS={
 # The native Apple client validates the PEM header as a regex. A header
 # alone is not key material; require following actual encoded PEM content.
 "private-key-material": re.compile(rb"-----"+"BEGIN ".encode()+rb"(?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"+rb"(?:[\r\n ]+|\\n)[A-Za-z0-9+/=]{32,}"),
 "github-token": re.compile(rb"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{28,}|github_pat_[A-Za-z0-9_]{36,})"),
 "google-client-secret": re.compile(rb"(?<![A-Za-z0-9])GOCSPX"+rb"-[A-Za-z0-9_-]{15,}"),
 "aws-access-key-id": re.compile(rb"(?<![A-Z0-9])[A]KIA[A-Z0-9]{16}(?![A-Z0-9])"),
 "google-oauth-client-id": re.compile(rb"(?<![A-Za-z0-9])\d{8,}-[a-z0-9]{15,}\.apps\.googleusercontent\.com"),
}
FORBIDDEN=re.compile(r"(^|/)(?:node_modules|\.venv|dist|__pycache__|DerivedData|ModuleCache|SourcePackages|\.env(?:\..*)?|\.npmrc|[^/]+\.xcarchive)(?:/|$)|\.(?:swift|p8|p12|pem|key|cer|crt|mobileprovision|provisionprofile|sqlite3?|db|ttf|otf|ipa|zip|pyc|log|entitlements)$",re.I)
def expected(root):
    mod=load_layout(root)
    mapping,optional=mod.load_inventory(root)
    infra=set(INFRA)|{f".github/workflows/{x}.yml" for x in mod.SERVICES}
    return set(mapping.values())|set(optional)|infra
def check(root,tree=False,initial=False):
    root=root.resolve(strict=True)
    if (root/"PUBLIC-SOURCE-HASHES.json").is_file():
        raise AssertionError("Public source-only integrity is not protected release qualification")
    want=expected(root)
    if tree:
        actual={str(f.relative_to(root)) for f in root.rglob("*")
                if (f.is_file() or f.is_symlink()) and ".git" not in f.relative_to(root).parts}
    else:
        actual={s.decode() for s in subprocess.check_output(
            ["git","-C",str(root),"ls-files","--cached","-z"]).split(b"\0") if s}
    assert want==actual,f"source inventory differs: missing {sorted(want-actual)}, unexpected {sorted(actual-want)}"
    hits=[]
    for name in sorted(actual):
        p=root/name
        assert not FORBIDDEN.search(name),f"blocked source path: {name}"
        assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root),f"invalid source file: {name}"
        assert all(not (root/q).is_symlink() for q in Path(name).parents),f"symlink ancestor: {name}"
        assert p.stat().st_size<=1_000_000,f"oversized source file: {name}"
        raw=p.read_bytes()
        for k,pattern in PATTERNS.items():
            if pattern.search(raw):hits.append((name,k))
    assert not hits,f"review potential credential marker(s), no values printed: {hits}"
    if initial:
        manifest=json.loads((root/"SOURCE-HASHES.json").read_text())
        assert manifest["repositoryId"]==0 and manifest["privateRequired"] is True
        assert manifest["repositoryId"] > 0 and not manifest.get("publicSourceOnly", False), "Public source snapshot has no reviewed private publication binding"
        hashes=manifest["sha256"]
        assert set(hashes)==actual-{"SOURCE-HASHES.json"}
        assert all(sha(root/name)==value for name,value in hashes.items()),"initial review hash mismatch"
    print(f"PASS exact {len(actual)} source files; forbidden paths and high-confidence credential markers absent.")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--tree",action="store_true",help="pre-stage exact filesystem inventory")
    p.add_argument("--initial-hashes",action="store_true",help="verify reviewed initial snapshot")
    p.add_argument("--root",type=Path,default=ROOT)
    a=p.parse_args();check(a.root,a.tree,a.initial_hashes)
