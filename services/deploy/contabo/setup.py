#!/usr/bin/env python3
"""Prepare a host-neutral Contabo/Coolify rollout handoff; never deploy or enroll."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
PROFILE = "deploy/contabo/profile.json"

def fail(message):
    raise ValueError(message)

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], stderr=subprocess.DEVNULL)

def tracked_blob(revision, path):
    parts = PurePosixPath(path).parts
    if (not parts or path != "/".join(parts) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,180}", path)
            or any(part in (".", "..", ".git") for part in parts)):
        fail("Invalid source member path.")
    row = git("ls-tree", revision, "--", path).decode().split("\t", 1)
    if len(row) != 2 or not row[0].startswith(("100644 blob ", "100755 blob ")) or row[1].rstrip("\n") != path:
        fail("Expected an ordinary tracked file: " + path)
    return git("cat-file", "blob", revision + ":" + path)

def parse_profile(head):
    raw = tracked_blob(head, PROFILE)
    p = json.loads(raw)
    if not isinstance(p, dict) or set(p) != {"schema","repository","image_repository","compose_image_variable","compose","mcp_use_package","mcp_use_entry","desktop_manifest","web_manifest","resource","issuer","read_scope"}:
        fail("Unexpected deployment profile.")
    if p["schema"] != 1 or not re.fullmatch(r"[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9._-]*",p["repository"]):
        fail("Invalid repository identity.")
    origin = git("remote","get-url","origin").decode().strip()
    repo = p["repository"]
    if origin not in {f"https://github.com/{repo}", f"https://github.com/{repo}.git",f"git@github.com:{repo}.git",f"ssh://git@github.com/{repo}.git"}:
        fail("Current origin does not match the reviewed GitHub repository.")
    expected_image = {"review-required/waypoint-services":"ghcr.io/review-required/waypoint-canonical-mcp",
                      "review-required/source-repository":"ghcr.io/review-required/source-repository"}.get(repo, "ghcr.io/" + repo)
    img = p["image_repository"]
    varname = p["compose_image_variable"]
    compose = tracked_blob(head,p["compose"]).decode()
    if img is None:
        if varname is not None:
            fail("A source-only Compose profile has no image or override variable.")
        p["image_binding"] = "source-only; no immutable workload reference selected"
    elif img != expected_image:
        fail("Image differs from the reviewed exact repository-to-image mapping.")
    elif varname is None:
        # A reviewed, literal-pinned Compose must not gain an environment override.
        exact = re.compile(r"""\s*image:\s*["']?(""" + re.escape(img) + r"""@sha256:[0-9a-f]{64})["']?\s*(?:#.*)?""")
        pins = {m.group(1) for line in compose.splitlines() if (m := exact.fullmatch(line))}
        if len(pins) != 1:
            fail("Expected one exact committed image digest for this workload.")
        p["image_binding"] = "literal; change only through reviewed Compose source"
        p["committed_image"] = pins.pop()
    else:
        if not isinstance(varname,str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,62}",varname):
            fail("Invalid Compose image variable.")
        if not any(re.fullmatch(r"""\s*image:\s*["']?\$\{""" + varname + r"""(?::\?[^}\n]+)?\}["']?\s*(?:#.*)?""",line) for line in compose.splitlines()):
            fail("Selected Compose file must reference the exact image variable.")
        p["image_binding"] = "compose-variable"
    for k in ("compose","mcp_use_entry"):
        tracked_blob(head,p[k])
    pkg = json.loads(tracked_blob(head,p["mcp_use_package"]))
    version = pkg.get("dependencies",{}).get("mcp-use","")
    if not isinstance(version,str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",version):
        fail("Expected an exact mcp-use runtime dependency in the selected manifest.")
    lockpath = str(PurePosixPath(p["mcp_use_package"]).with_name("package-lock.json"))
    lock = json.loads(tracked_blob(head,lockpath)).get("packages",{}).get("node_modules/mcp-use",{})
    if lock.get("version") != version or not str(lock.get("integrity","")).startswith("sha512-"):
        fail("mcp-use does not match exact lockfile identity.")
    p["mcp_use_version"] = version
    for k in ("desktop_manifest","web_manifest"):
        if p[k] is not None:
            manifest = json.loads(tracked_blob(head,p[k]))
            if not manifest.get("name") or not manifest.get("version"):
                fail("Incomplete shell identity: " + k)
    supplied = [p[k] is not None for k in ("resource","issuer","read_scope")]
    if any(supplied):
        if not all(supplied):
            fail("A service profile must bind resource, issuer and scope together.")
        for k in ("resource","issuer"):
            u = urlsplit(p[k])
            if (u.scheme != "https" or not u.hostname or u.netloc != u.hostname
                    or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+",u.hostname) or u.query or u.fragment or not u.path
                    or not re.fullmatch(r"/[A-Za-z0-9/._-]+",u.path) or any(x in (".","..","") for x in u.path.split("/")[1:])):
                fail("Canonical HTTPS resource/issuer required without credentials, query or fragment.")
        if not re.fullmatch(r"(?:[a-z0-9][a-z0-9_.:-]*[.:]read|read:[a-z0-9][a-z0-9_.:-]*)",p["read_scope"]):
            fail("Only a named read-only base scope is supported.")
    return p

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="already-qualified immutable GHCR workload image")
    parser.add_argument("--rollback", help="independently reviewed previous image digest")
    parser.add_argument("--format", choices=("plan","candidate-env","rollback-env"), default="plan",
                        help="emit review JSON, or the single nonsecret digest variable for the selected Compose file")
    args = parser.parse_args()
    head = git("rev-parse","--verify","HEAD^{commit}").decode().strip()
    p = parse_profile(head)
    if bool(args.image) != bool(args.rollback):
        fail("Supply both candidate and rollback, or neither for source review.")
    if args.image:
        if p["image_binding"] != "compose-variable":
            fail("No override is permitted by this source-only or literal-pinned Compose profile.")
        if p["resource"] is None:
            fail("Template profile is not a configured application.")
        pattern = re.escape(p["image_repository"]) + r"@sha256:[0-9a-f]{64}"
        if not all(re.fullmatch(pattern,x) for x in (args.image,args.rollback)) or args.image == args.rollback:
            fail("Two different immutable digests for this exact image repository are required.")
    if args.format != "plan":
        if not args.image:
            fail("A candidate and rollback digest are both required for a Compose environment fragment.")
        print(p["compose_image_variable"] + "=" + (args.image if args.format == "candidate-env" else args.rollback))
        return
    result = {"schema":"contabo-workload-handoff/v1","mode":"PREPARE_ONLY","source_revision":head,
              "source":p,"target_machine":"reviewed target; not accessed","workload_resource":"unselected",
              "candidate_image":args.image,"rollback_image":args.rollback,"observed_live_checks":[],
              "gates":["Verify actual target/server, resource, registry privacy, digest signatures/provenance and compatibility.",
                       "Preserve old resource, route, persistent data and issuer; do not replace a shared controller or native dashboard.",
                       "Verify TLS, unauthenticated MCP challenge, protected discovery, exact redirect and read-only scope.",
                       "Use the supported ChatGPT import and per-user Connect flow; verify the homepage on Web and a physical iPhone separately.",
                       "Use reviewed deployment process only after approval; roll back the exact workload digest and ingress if acceptance fails."]}
    print(json.dumps(result,indent=2,ensure_ascii=True))
if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError) as exc:
        print("Preflight could not verify the committed local source: " + (str(exc) if isinstance(exc,ValueError) else type(exc).__name__),file=sys.stderr)
        raise SystemExit(2) from None
