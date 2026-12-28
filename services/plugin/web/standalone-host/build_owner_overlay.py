"""Explicit owner-only review candidate: no existing pin, demo, installer or route changes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import types

MODULE = Path(__file__).resolve().parent
ROOT = MODULE.parents[2]
# Historical strict helper and exact source overlay readbacks, not new output pins.
INPUT_SHA256 = {
    "build.py": "ac2120c33b5ce0a920529bd39742fdb9726d7c7861711bc550183f88368f3924",
    "reviewed-inputs.json": "0000000000000000000000000000000000000000000000000000000000000000",
    "saved-progress.patch": "4253c16b33f667e2396d58739ab95f4e7130123896f6c7a4ced4d32e05abbd38",
    "owner-disconnected-overlay.json": "0000000000000000000000000000000000000000000000000000000000000000",
    "owner-disconnected-overlay.patch": "7f325b0855dbdfae96593481ca95bc74ab883537c2dd857372240c9e748683fe",
    "browser-host.ts": "0d416847da58de75107059824db88e8cbcc7237f03d96277b1c8349ba3bec220",
    "vite.browser.config.mjs": "abd40c9ea1152c5a5edcbeec4e422a68dd503dfda4754c711fc9053d258e34d3",
    "inline_browser_bundle.py": "cb00a61e9cf05595b3954c10b7eac570dbbde35940600abf06366d945c2d89c3",
}
HABITS_AFTER_SAVED_PROGRESS = "bdcee63d77d56eaa7666dc3ded66d40b41001d25c6fdad341c585230b1f82cad"
MIN_FREE = 9 * 1024**3 // 2  # 4.5 GiB of newly checked TMP headroom
OWNER_FILE = "owner-overlay-REVIEW-ONLY.html"
OWNER_NOTICE = "Disconnected preview · Sign-in unavailable"
NO_EXAMPLES = ("Show fictional example", "Hide fictional example", "example-course-1",
               "2042-05-14", "Introduction to distributed systems",
               "Continue with GitHub", "/auth/sign-in")


def load_review_helper():
    # Execute only the previously reviewed helper bytes, never its CLI.
    p = MODULE / "build.py"
    if p.resolve(strict=True) != p or not p.is_file() or p.stat().st_size > 1_000_000:
        raise ValueError("reviewed build helper path required")
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != INPUT_SHA256["build.py"]:
        raise ValueError("historical strict helper changed")
    helper = types.ModuleType("reviewed_owner_source_helpers")
    helper.__file__ = str(p)
    exec(compile(raw, str(p), "exec"), helper.__dict__)
    return helper


def prepare(out, cache, reviewed_commit):
    if any(INPUT_SHA256[n] == "0"*64 for n in ("reviewed-inputs.json", "owner-disconnected-overlay.json")):
        raise ValueError("Public source has no independently reviewed private owner receipts")
    review = load_review_helper()
    require, digest, safe_read = review.require, review.digest, review.safe_read
    require(__debug__ and sys.platform == "darwin", "reviewed Mac and nonoptimized Python required")
    require(type(reviewed_commit) is str and re.fullmatch(r"[0-9a-f]{40}", reviewed_commit),
            "exact independently reviewed source commit required")
    out = out.absolute()
    tmp_root = Path(tempfile.gettempdir()).resolve(strict=True)
    require(out.resolve() == out and out.parent.is_dir() and out.is_relative_to(tmp_root)
            and not out.is_relative_to(ROOT) and not out.exists() and not out.is_symlink(),
            "fresh external system TMP output required")
    cache = cache.resolve(strict=True)
    require(cache.is_dir() and not cache.is_relative_to(ROOT), "external populated npm package cache required")
    require(shutil.disk_usage(tmp_root).free >= MIN_FREE, "insufficient fresh TMP build headroom")
    inp = {n: safe_read(MODULE, n) for n in INPUT_SHA256}
    require(all(digest(raw) == INPUT_SHA256[n] for n, raw in inp.items()), "reviewed owner input drift")
    manifest = json.loads(inp["reviewed-inputs.json"])
    overlay = json.loads(inp["owner-disconnected-overlay.json"])
    tree = review.reviewed_tree(ROOT/"plugin/web/apps-sdk-ui", manifest)
    require(len(tree) == 54 and len(overlay["files"]) == 6 and overlay["expectedUnchangedPinnedUiFiles"] == 48
            and overlay["baseReviewedInputManifestSha256"] == INPUT_SHA256["reviewed-inputs.json"]
            and overlay["overlaySha256"] == INPUT_SHA256["owner-disconnected-overlay.patch"]
            and overlay["baseCurrentOwnerArtifact"] == manifest["expected"]["owner.html"]
            and overlay["baseCurrentDemoArtifact"] == manifest["expected"]["demo.html"]
            and overlay["defaultBuildUsesOverlay"] is False and overlay["reviewOnly"] is True
            and overlay["freshReviewedArtifactPinsRequired"] is True, "invalid parked overlay boundary")
    prefix = "plugin/web/apps-sdk-ui/"
    post = {n: digest(raw) for n, raw in tree.items()}
    for full, guards in overlay["files"].items():
        require(full.startswith(prefix), "invalid overlay source path")
        n = full[len(prefix):]
        require(n in tree and digest(tree[n]) == guards["before"], "overlay source preimage drift")
        post[n] = guards["after"]
    require("src/Habits.tsx" not in {n[len(prefix):] for n in overlay["files"]}, "overlapping source overlay")
    post["src/Habits.tsx"] = HABITS_AFTER_SAVED_PROGRESS
    with tempfile.TemporaryDirectory(prefix="waypoint-owner-overlay-review-", dir=tmp_root) as tmp:
        scratch = Path(tmp).resolve()
        home = scratch/"home"; home.mkdir(mode=0o700)
        usercfg = scratch/"npm-user.config"; globalcfg = scratch/"npm-global.config"
        review.write_new(usercfg, b""); review.write_new(globalcfg, b"")
        env = {"PATH":os.environ["PATH"], "HOME":str(home), "TMPDIR":str(scratch),
               "NPM_CONFIG_USERCONFIG":str(usercfg), "NPM_CONFIG_GLOBALCONFIG":str(globalcfg),
               "NPM_CONFIG_UPDATE_NOTIFIER":"false", "NPM_CONFIG_LOGS_DIR":str(scratch/"npm-logs"),
               "NPM_CONFIG_OFFLINE":"true", "NPM_CONFIG_AUDIT":"false", "NPM_CONFIG_FUND":"false",
               "GIT_CONFIG_NOSYSTEM":"1", "GIT_CONFIG_GLOBAL":os.devnull,
               "GIT_CONFIG_SYSTEM":os.devnull, "GIT_OPTIONAL_LOCKS":"0",
               "LC_ALL":"C", "TZ":"UTC", "PYTHONDONTWRITEBYTECODE":"1"}
        require(review.run(["git","rev-parse","HEAD"], ROOT, env, True).strip() == reviewed_commit
                and not review.run(["git","status","--porcelain"], ROOT, env, True).strip(),
                "exact clean reviewed checkout required")
        require(review.run(["node","--version"], scratch, env, True).strip() == manifest["toolchain"]["node"]
                and review.run(["npm","--version"], scratch, env, True).strip() == manifest["toolchain"]["npm"],
                "unreviewed toolchain")
        app = scratch/"owner"/"plugin/web/apps-sdk-ui"
        for n, raw in tree.items():
            review.write_new(app/n, raw)
        for name in ("saved-progress.patch", "owner-disconnected-overlay.patch"):
            review.write_new(scratch/"owner"/name, inp[name])
            review.run(["git","apply","--unidiff-zero","--check",name], scratch/"owner", env)
            review.run(["git","apply","--unidiff-zero",name], scratch/"owner", env)
        require({p.relative_to(app).as_posix() for p in app.rglob("*") if p.is_file()} == set(tree),
                "unexpected disposable source members")
        require(all(digest(safe_read(app,n)) == sha for n, sha in post.items()), "owner overlay postimage drift")
        for name, dest in (("browser-host.ts","src/browser-host.ts"),
                           ("vite.browser.config.mjs","vite.browser.config.mjs"),
                           ("inline_browser_bundle.py","inline_browser_bundle.py")):
            review.write_new(app/dest, inp[name])
        # One isolated dependency tree only, exact lock, no lifecycle scripts or network.
        review.run(["npm","ci","--offline","--ignore-scripts","--no-audit","--no-fund","--cache",str(cache)], app, env)
        require((app/"package-lock.json").read_bytes() == tree["package-lock.json"], "dependency lock changed")
        review.run(["node_modules/.bin/tsc","--noEmit"], app, env)
        review.run(["node_modules/.bin/vite","build","--config","vite.browser.config.mjs"], app, env)
        review.run([sys.executable,"-B","inline_browser_bundle.py"], app, env)
        owner = safe_read(app, "Waypoint-Browser-Dashboard.html")
        require(0 < len(owner) <= review.OWNER_LIMIT and digest(owner) != manifest["expected"]["owner.html"]["sha256"],
                "owner candidate size or unchanged previous bytes")
        notice_bytes = (OWNER_NOTICE.encode(), *(OWNER_NOTICE.replace("·", escape).encode()
                         for escape in ("\\xB7","\\xb7","\\u00B7","\\u00b7")))
        require(any(n in owner for n in notice_bytes) and all(t.encode() not in owner for t in NO_EXAMPLES+review.OWNER_FORBIDDEN),
                "owner example, sign-in or parked transport boundary")
        require(not re.search(rb"<(?:script|link)[^>]+(?:src|href)=", owner, re.I), "external owner resource")
        # These output pins are only computed from newly qualified actual bytes.
        # Never write a deployable policy or refresh the historical strict pins here.
        policy = {"schemaVersion":1, "mode":"owner-browser-readonly-v1",
                  "ownerArtifactSha256":digest(owner),
                  "demoArtifactSha256":manifest["expected"]["demo.html"]["sha256"],
                  "demoInnerScriptSha256":manifest["expected"]["demoInnerScriptSha256"],
                  "localProgressReadApproved":False}
        prospective_policy = (json.dumps(policy,sort_keys=True,indent=2)+"\n").encode()
        receipt = {"schemaVersion":1,"kind":"owner-overlay-candidate-not-deployable",
                   "sourceCommit":reviewed_commit,"inputSha256":INPUT_SHA256,
                   "existingOwnerArtifact":manifest["expected"]["owner.html"],
                   "preservedDemoArtifact":manifest["expected"]["demo.html"],
                   "preservedDemoInnerScriptSha256":manifest["expected"]["demoInnerScriptSha256"],
                   "preservedStrictPolicySha256":manifest["expected"]["policySha256"],
                   "candidateOutputPins":{"owner.html":{"bytes":len(owner),"sha256":digest(owner)},
                                          "prospectivePolicySha256":digest(prospective_policy)},
                   "actualComputerUseAccepted":False,"artifactPinsRefreshed":False,
                   "localProgressReadApproved":False,"providerAccessApproved":False,"deploymentAuthorized":False}
        out.mkdir(mode=0o700)
        review.write_new(out/OWNER_FILE, owner)
        review.write_new(out/"OWNER-OVERLAY-CANDIDATE-RECEIPT.json",
                         (json.dumps(receipt,sort_keys=True,indent=2)+"\n").encode())
        return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-only", action="store_true", required=True)
    parser.add_argument("--reviewed-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--npm-cache", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output,args.npm_cache,args.reviewed_commit),sort_keys=True))
