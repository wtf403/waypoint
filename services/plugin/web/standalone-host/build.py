"""Explicit, offline, review-only standalone build. No provider or deploy operations."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

MODULE = Path(__file__).resolve().parent
ROOT = MODULE.parents[2]
MAX_SOURCE = 1_000_000
OWNER_LIMIT = 524288
DEMO_LIMIT = 1048576
TOKEN = "__INLINE_DEMO_JSON__"
OWNER_FORBIDDEN = (
    "/api/dashboard/progress", "x-waypoint-dashboard-action", "tools/call",
    "ui/initialize", "waypoint.habit_complete", "waypoint.habit_add",
    "reminders.account_catalog", "reminders.account_current_list", "notebook.learning.selected",
)

def require(value, reason):
    if not value:
        raise ValueError(reason)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def safe_read(root, name):
    p = root / name
    require(Path(name).as_posix() == name and not p.is_relative_to(Path("/dev")) and
            not Path(name).is_absolute() and all(part not in (".", "..") and not part.startswith(".")
            for part in Path(name).parts), "unsafe reviewed source name")
    require(p.resolve(strict=True) == p, "source symlink denied")
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and 0 < st.st_size <= MAX_SOURCE,
                "expected a bounded single-link source file")
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(MAX_SOURCE + 1)
        require(len(data) == st.st_size, "source changed during read")
        return data
    finally:
        os.close(fd)

def write_new(p, data):
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with p.open("xb") as f:
        f.write(data)
    p.chmod(0o600)

def reviewed_tree(root, manifest):
    """Read only exact pinned app source, not caches, state or sibling services."""
    require(manifest["schemaVersion"] == 1 and isinstance(manifest["files"], dict),
            "invalid reviewed source manifest")
    require(0 < len(manifest["files"]) <= 100, "unexpected reviewed source count")
    tree = {}
    for name, sha in sorted(manifest["files"].items()):
        require(re.fullmatch(r"[a-zA-Z0-9_./-]+", name) and re.fullmatch(r"[0-9a-f]{64}", sha),
                "malformed source pin")
        data = safe_read(root, name)
        require(digest(data) == sha, "reviewed UI source drift: " + name)
        tree[name] = data
    require({"src/App.tsx", "src/Habits.tsx", "src/host.ts", "package-lock.json",
             "package.json", "vite.config.mjs", "inline_bundle.py"} <= set(tree),
            "incomplete UI source")
    return tree

def run(args, cwd, env, capture=False):
    return subprocess.run(args, cwd=cwd, env=env, check=True, timeout=180,
                          stdout=subprocess.PIPE if capture else None, text=capture).stdout

def validate_artifacts(owner, demo, inner, manifest):
    require(0 < len(owner) <= OWNER_LIMIT and 0 < len(demo) <= DEMO_LIMIT, "HTML exceeds existing review cap")
    require(all(t.encode() not in owner for t in OWNER_FORBIDDEN), "owner includes parked transport")
    require(not re.search(rb'<(?:script|link)[^>]+(?:src|href)=', owner, re.I), "owner HTML external source")
    require(b'Fictional dashboard \xc2\xb7 no account data' in demo and b'sandbox="allow-scripts"' in demo,
            "demo boundary lost")
    # No generated document is accepted unless exact prior independently verified byte pins match.
    expected = manifest["expected"]
    for name, data in (("owner.html",owner),("demo.html",demo)):
        require({"bytes":len(data),"sha256":digest(data)} == expected[name], "artifact differs from reviewed build: " + name)
    scripts = re.findall(r'<script(?: type="module")?>([\s\S]*?)</script>', inner.decode())
    require(len(scripts)==1 and digest(scripts[0].encode()) == expected["demoInnerScriptSha256"],
            "demo inner script differs")
    policy = {"schemaVersion":1, "mode":"owner-browser-readonly-v1",
              "ownerArtifactSha256":digest(owner), "demoArtifactSha256":digest(demo),
              "demoInnerScriptSha256":digest(scripts[0].encode()), "localProgressReadApproved":False}
    result = (json.dumps(policy, sort_keys=True, indent=2)+"\n").encode()
    require(digest(result)==expected["policySha256"], "policy differs")
    return result

def render_demo(template, inner):
    require(template.count(TOKEN) == 1 and 'const fixtureHtml='+TOKEN+';\nframe.srcdoc=' in template,
            "unexpected demo source template")
    require('sandbox="allow-scripts"' in template and 'allow-same-origin' not in template
            and 'Fictional dashboard · no account data' in template, "unsafe demo source template")
    literal = json.dumps(inner.decode(), ensure_ascii=True).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    require(json.loads(literal).encode() == inner, "demo escape roundtrip failed")
    return template.replace(TOKEN,literal).encode()

def build(out, cache):
    require(__debug__, "optimized Python is not supported")
    out = out.absolute()
    require(out.resolve() == out and not out.exists() and not out.is_symlink() and
            not out.is_relative_to(ROOT), "output must be a fresh path outside the checkout")
    require(out.parent.is_dir(), "output parent must exist")
    cache = cache.resolve(strict=True)
    require(cache.is_dir() and not cache.is_relative_to(ROOT), "cache must be an existing external npm package cache")
    manifest = json.loads(safe_read(MODULE,"reviewed-inputs.json"))
    tree = reviewed_tree(ROOT/"plugin/web/apps-sdk-ui", manifest)
    # Explicit build copies only the reviewed UI source to two disposable trees.
    # npm package installation is lockfile-only and offline; no lifecycle scripts,
    # no user npmrc, no inherited credentials, no provider connections.
    with tempfile.TemporaryDirectory(prefix="waypoint-standalone-review-") as tmp:
        scratch = Path(tmp).resolve()
        home=scratch/"home";home.mkdir(mode=0o700)
        usercfg=scratch/"npm-user.config";globalcfg=scratch/"npm-global.config"
        write_new(usercfg,b"");write_new(globalcfg,b"")
        env={"PATH":os.environ["PATH"],"HOME":str(home),"NPM_CONFIG_USERCONFIG":str(usercfg),
             "NPM_CONFIG_GLOBALCONFIG":str(globalcfg),"NPM_CONFIG_UPDATE_NOTIFIER":"false",
             "NPM_CONFIG_LOGS_DIR":str(scratch/"npm-logs"),"NPM_CONFIG_OFFLINE":"true",
             "NPM_CONFIG_AUDIT":"false","NPM_CONFIG_FUND":"false","GIT_CONFIG_NOSYSTEM":"1",
             "GIT_CONFIG_GLOBAL":os.devnull,"GIT_CONFIG_SYSTEM":os.devnull,"GIT_OPTIONAL_LOCKS":"0",
             "LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1"}
        require(run(["node","--version"],scratch,env,True).strip()==manifest["toolchain"]["node"],"node version not reviewed")
        require(run(["npm","--version"],scratch,env,True).strip()==manifest["toolchain"]["npm"],"npm version not reviewed")
        deps=scratch/"deps";deps.mkdir(mode=0o700)
        for file in ("package.json","package-lock.json"):write_new(deps/file,tree[file])
        run(["npm","ci","--offline","--ignore-scripts","--no-audit","--no-fund","--cache",str(cache)],deps,env)
        require((deps/"package-lock.json").read_bytes()==tree["package-lock.json"],"lockfile changed")
        modes={}
        for mode in ("owner","demo"):
            mode_root=scratch/mode
            app=mode_root/"plugin/web/apps-sdk-ui"
            for name,data in tree.items():write_new(app/name,data)
            write_new(mode_root/"saved-progress.patch",safe_read(MODULE,"saved-progress.patch"))
            run(["git","apply","--unidiff-zero","--check","saved-progress.patch"],mode_root,env)
            run(["git","apply","--unidiff-zero","saved-progress.patch"],mode_root,env)
            (app/"node_modules").symlink_to(deps/"node_modules",target_is_directory=True)
            if mode=="owner":
                for file,dest in (("browser-host.ts","src/browser-host.ts"),("vite.browser.config.mjs","vite.browser.config.mjs"),("inline_browser_bundle.py","inline_browser_bundle.py")):
                    write_new(app/dest,safe_read(MODULE,file))
                run(["node_modules/.bin/tsc","--noEmit"],app,env)
                run(["node_modules/.bin/vite","build","--config","vite.browser.config.mjs"],app,env)
                run([sys.executable,"-B","inline_browser_bundle.py"],app,env)
                modes[mode]=(app/"Waypoint-Browser-Dashboard.html").read_bytes()
            else:
                # Demo is a separate source-only fixture App, never a runtime fallback.
                # Keep controlled fictional Learning out of the constrained/owner App.
                write_new(mode_root/"demo-learning.patch",safe_read(MODULE,"demo-learning.patch"))
                run(["git","apply","--check","demo-learning.patch"],mode_root,env)
                run(["git","apply","demo-learning.patch"],mode_root,env)
                (app/"src/App.tsx").write_bytes(safe_read(MODULE,"demo-app.tsx"))
                write_new(app/"src/mock-fixture.ts",safe_read(MODULE,"mock-fixture.ts"))
                write_new(app/"src/mock-calendar.ts",safe_read(MODULE,"mock-calendar.ts"))
                write_new(app/"src/mock-memory.ts",safe_read(MODULE,"mock-memory.ts"))
                for file in ("demo-goals.ts","demo-goals-editor.tsx","demo-goals.css"):
                    write_new(app/"src"/file,safe_read(MODULE,file))
                run(["node_modules/.bin/tsc","--noEmit"],app,env)
                run(["node_modules/.bin/vite","build","--mode","web-review"],app,env)
                run([sys.executable,"-B","inline_bundle.py","--web-review"],app,env)
                modes[mode]=(app/"Waypoint-Web-Review.html").read_bytes()
        owner=modes["owner"];inner=modes["demo"]
        demo=render_demo(safe_read(MODULE,"demo-shell.html").decode(),inner)
        policy=validate_artifacts(owner,demo,inner,manifest)
        # No output directory is created before both exact artifacts pass.
        out.mkdir(mode=0o700)
        for name,raw in (("owner.html",owner),("demo.html",demo),("SOURCE-ONLY-POLICY.json",policy)):
            write_new(out/name,raw)
        receipt={"schemaVersion":1,"uiReferenceCommit":manifest["uiReferenceCommit"],
                 "disposition":"review-only-not-deployable","localProgressReadApproved":False,
                 "providerAccessApproved":False,"deploymentAuthorized":False,
                 "sourceManifestSha256":digest(safe_read(MODULE,"reviewed-inputs.json")),
                 "files":{p.name:{"bytes":p.stat().st_size,"sha256":digest(p.read_bytes())} for p in sorted(out.iterdir())}}
        write_new(out/"BUILD-RECEIPT.json",(json.dumps(receipt,indent=2,sort_keys=True)+"\n").encode())
        return receipt

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-only", action="store_true", required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--npm-cache",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(build(args.output,args.npm_cache),sort_keys=True))
