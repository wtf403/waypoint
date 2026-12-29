#!/usr/bin/env python3
"""Owner-private source relocation and offline legacy-format assembly.

No Git remote/network, deployment, state directories, secrets or service access.
Run migrate on a reviewed private candidate with all intended source files in
its local Git index. Uses worktree bytes so reviewed staged/unstaged edits to
those indexed files are preserved. Explicitly add any new reviewed files first.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import zipfile

ASSETS = ("app.json", "app/index.html", "app/icon.svg", "SHA256SUMS")
IDENTITY = {"route": "life-os", "server_name": "life-os-preview", "title": "Waypoint", "tool_name": "life_os.open"}
VERSION = re.compile(r'ui://life-os-preview/today-v(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})\.(?:0|[1-9][0-9]{0,5})')
REQUIRED = frozenset(ASSETS + ("runtime/server.py", "runtime/serve_systemd.py", "runtime/systemd_credentials.py",
    "auth/service.mjs", "auth/package.json", "auth/package-lock.json", "web/apps-sdk-ui/package.json",
    "web/apps-sdk-ui/package-lock.json", "web/apps-sdk-ui/src/App.tsx"))
DENY = {"node_modules", "dist", "__pycache__", "coverage", "venv", "key", "keys", "secrets", "credentials", "state"}
SOURCE_SUFFIX = {".py", ".mjs", ".mts", ".ts", ".tsx", ".js", ".css", ".json", ".html", ".svg", ".md", ".yaml", ".yml", ".lock", ".txt", ".service", ".timer", ".png"}
ROOT_CHECK = re.compile(r'[\w.-]+(?:\.test\.ts|\.test\.mts|\.test\.mjs|-fixture\.html|\.test\.py)',re.ASCII)
ROOT_CHECK_EXACT = {"browser-learning-binding.py", "fixture-learning-host.html"}
META = "sync/source-layout.json"
# Independently reviewed source-only service slices. Keep out of legacy
# assembly and deploy archive. Native Swift sources live in the private iOS
# checkout, not this services repository.
OPTIONAL_LEARNING = frozenset("learning/snapshot/"+n for n in (
    "README.md","snapshot.py","test_snapshot.py","fixture_wire.py"))
OPTIONAL_MEMORY = frozenset("memory/runtime/"+n for n in (
    "memory_context.py","memory_selection.py","test_memory_selection.py"))
OPTIONAL_CALDAV = frozenset("calendar/caldav/"+n for n in (
    "README.md","fixture_radicale.py","reader.py","test_reader.py"))
OPTIONAL_EVENTKIT = frozenset("calendar/eventkit/"+n for n in (
    "README.md","fixture-wire.json","snapshot_contract.py","test_snapshot.py"))
OPTIONAL_REMINDERS = frozenset("reminders/bridge/"+n for n in (
    "DEPLOYMENT-REVIEW.md","emit_scope.py","selected_socket_bridge.py","test_socket.py",
    "waypoint-reminders.socket","waypoint-reminders@.service"))
OPTIONAL_HEALTH = frozenset("health/"+n for n in (
    "__init__.py","sleep_store.py","binding.py","test_sleep_store.py"))
OPTIONAL_CALCOM = frozenset("calendar/calcom/"+n for n in (
    "README.md","calcom_calendar.py","composition.py","test_calcom.py","test_composition.py",
    "service.py","standalone.py","test_standalone.py",
    "STANDALONE-REVIEW.md","deployment/board-authorization.conf","deployment/nginx-callback.conf",
    "deployment/service-requirements.txt","deployment/waypoint-calcom-board.socket","deployment/waypoint-calcom-callback.socket",
    "deployment/waypoint-calcom-control.socket","deployment/waypoint-calcom.service"))
OPTIONAL_CALCOM_TODAY = frozenset("calendar/calcom/"+n for n in (
    "TODAY-CALCOM.md","today_calcom.py","test_today_calcom.py"))
OPTIONAL_CALCOM_TODAY_UI = frozenset("calendar/calcom/ui/"+n for n in (
    "README.md","fixture_today_ui.py","today-board.ts","today-board.test.ts"))
OPTIONAL_NOTEBOOK_PROJECTION = frozenset("notebook/projection/"+n for n in (
    "README.md","fixture_selected.mjs","learning_projection.py","project_selected.mjs","test_learning_projection.py"))
OPTIONAL_NOTEBOOK_OWNER_CONTROL = frozenset(("notebook/owner_control/README.md","notebook/owner_control/owner_page.mjs"))
OPTIONAL_WEB_OWNER_GITHUB_URL = frozenset(("sync/web_owner_contract/README.md","sync/web_owner_contract/github_authorization_url.mjs"))
OPTIONAL_MEMORY_ACTIVATION = frozenset("memory/activation/"+n for n in (
    "README.md","browser_gateway.mjs","browser_gateway.test.mjs","consent_lease.py","owner_page.mjs","provider_binding.py","test_consent_lease.py","test_provider_binding.py"))
OPTIONAL_MEMORY_TRANSPORT = frozenset("memory/transport/"+n for n in (
    "README.md","bridge.mjs","bridge.test.mjs","fixture_bridge.mjs","fixture_provider.py","fixture_wrong_peer.py","protocol.py","provider_socket.py","test_protocol.py"))
OPTIONAL_MEMORY_OWNER_ACTIVATION = frozenset(("memory/activation/owner_activation.mjs",))
OPTIONAL_MEMORY_PROVIDER_ROLLOUT = frozenset("memory/provider_rollout/"+n for n in (
    "BASE-SOURCE-HASHES.txt","PROVIDER-POLICY.REVIEW.txt","README.md","RELEASE-SOURCE-HASHES.txt","SERVICE-OVERLAY.patch","TRANSPORT-SHUTDOWN-OVERLAY.patch","UNIT-DELTA.REVIEW.txt","recent_provider_release.py","test_release.py"))
OPTIONAL_HABIT_TESTS = frozenset(("habits/tests/test_progress_store.py",))
OPTIONAL_HABIT_ROLES = frozenset(("habits/role_mapping/README.md","habits/role_mapping/role_selection.py"))
OPTIONAL_HABIT_CURRENT_WRITE_GUARD = frozenset(("habits/current_write_guard/README.md","habits/current_write_guard/validate_current_checkin.py"))
OPTIONAL_TODAY = frozenset("calendar/today/"+n for n in ("README.md","agenda.py","test_agenda.py"))
OPTIONAL_NATIVE_MY_HABITS = frozenset(("habits/runtime/native_my_habits.py","habits/tests/test_native_my_habits.py"))
OPTIONAL_NATIVE_CURRENT_PROJECTION = frozenset(("habits/runtime/native_current_projection.py","habits/tests/test_native_current_projection.py"))
OPTIONAL_MEMORY_CAPTURE = frozenset("memory/capture/"+n for n in (
    "README.md","dated_preview.py","ingestion.py","provider_binding.py","test_capture.py","test_provider_binding.py"))
OPTIONAL_MEMORY_OWNER_WRITE = frozenset("memory/capture/owner_write/"+n for n in (
    "README.md","fixture_owner.mjs","fixture_provider.py","fixture_wrong_peer.py","owner_gateway.mjs","owner_gateway.test.mjs","protocol.py","provider_socket.py","test_protocol.py","write_bridge.mjs"))
OPTIONAL_CURRENT_TRANSPORT = frozenset("reminders/v2_transport/"+n for n in (
    "README.md","reminders_socket.py","reminders_socket_wire.py","selected_current_view.ts","selected_socket_bridge.py","test_current_transport.py"))
OPTIONAL_GOALS = frozenset(('goals/README.md','goals/runtime/goals_store.py','goals/tests/fixture_wire.py','goals/tests/test_goals_store.py','goals/tests/test_goals_wire.ts'))
OPTIONAL_GOALS_READONLY = frozenset(('goals/READONLY-REVIEW.md','goals/runtime/goals_readonly.py'))
OPTIONAL_GOALS_OWNER_READ = frozenset(('goals/activation/owner_read_gateway.mjs',))
OPTIONAL_MEMORY_RECENT = frozenset("memory/recent/"+n for n in (
    "README.md","app_recent.py","fixture_qdrant.py","provider_recent.py","test_recent.py"))
OPTIONAL_HEALTH_AGGREGATE = frozenset(('health/AGGREGATE-SERVICE-REVIEW.md','health/aggregate_binding.py','health/aggregate_store.py','health/daily_aggregate_contract.py','health/fixture_aggregate_wire.py','health/fixtures/aggregate-read-fictional.json','health/fixtures/noop-daily-fictional.json','health/test_aggregate_e2e.py','health/test_daily_aggregate_contract.py','plugin/health-aggregate-wire.test.ts','plugin/web/apps-sdk-ui/src/health-aggregate-wire.ts'))
OPTIONAL_EVENTKIT_TODAY = frozenset(('calendar/eventkit/TODAY-SERVICE-PLAN.md','calendar/eventkit/fixture-today-wire.json','calendar/eventkit/test_today_inbox.py','calendar/eventkit/today_inbox.py','calendar/today/device_events.py','calendar/today/test_device_events.py'))
OPTIONAL_ACCOUNT_REMINDERS_V3 = frozenset('reminders/v3_account/'+n for n in (
    'README.md','__init__.py','binding.py','check_app_fixture.mts','gateway_context.py','gateway_fixture.mjs','gateway_guard.mjs',
    'test_app_envelope.py','test_gateway.py','test_integration.py','test_monorepo_fixture.py','transport.py','wire.py'))
OPTIONAL_STANDALONE_HOST = frozenset("plugin/web/standalone-host/"+n for n in ('README.md','browser-host.ts','build.py','build_owner_overlay.py','demo-app.tsx','demo-goals-editor.tsx','demo-goals.css','demo-goals.ts','demo-learning.patch','demo-shell.html','inline_browser_bundle.py','mock-calendar.ts','mock-fixture.ts','mock-memory.test.ts','mock-memory.ts','owner-disconnected-overlay.json','owner-disconnected-overlay.patch','reviewed-inputs.json','saved-progress.patch','test_build.py','vite.browser.config.mjs'))
OPTIONAL_DESKTOP = frozenset(('plugin/desktop/README.md', 'plugin/desktop/assets/icon.svg', 'plugin/desktop/mcp.json', 'plugin/desktop/package_view.py', 'plugin/desktop/plugin.json', 'plugin/desktop/server.py', 'plugin/desktop/test_desktop.py', 'plugin/desktop/view.html', 'plugin/desktop/build_desktop.py', 'plugin/desktop/package_release.py', 'plugin/web-shell/README.md', 'plugin/web-shell/build.py', 'plugin/web-shell/review_candidate.py', 'deploy/contabo/setup.py', 'deploy/contabo/profile.json', 'deploy/contabo/compose.yaml', 'plugin/web-shell/plugin.json', 'plugin/web-shell/contract.json', 'plugin/web-shell/assets/icon.png'))
OPTIONAL_MCP_USE = frozenset("plugin/mcp-use-v2/"+n for n in ('README.md', 'index.ts', 'mcp-env.d.ts', 'package-lock.json', 'package.json', 'tsconfig.json', 'verify_local.py', 'verify_contract.mjs', 'views/dashboard/contract.ts', 'views/dashboard/styles.source.css', 'views/dashboard/view.tsx', 'src/auth/opaque-review-provider.ts', 'src/canonical.ts', 'src/inline-policy.ts', 'verify_canonical.mjs', 'src/auth/issuer-binding.mjs', 'verify_issuer_composition.mjs', 'src/auth/authority-socket.ts', 'Dockerfile', 'Dockerfile.dockerignore', 'runtime.ts'))
OPTIONAL_OWNER_AGGREGATE = frozenset(("sync/auth/owner-aggregate.mjs",))
OPTIONAL_SLICES=(OPTIONAL_OWNER_AGGREGATE,OPTIONAL_MCP_USE,OPTIONAL_DESKTOP,OPTIONAL_STANDALONE_HOST,OPTIONAL_LEARNING,OPTIONAL_MEMORY,OPTIONAL_CALDAV,OPTIONAL_EVENTKIT,
                 OPTIONAL_REMINDERS,OPTIONAL_HEALTH,OPTIONAL_CALCOM,OPTIONAL_HABIT_TESTS,OPTIONAL_HABIT_ROLES,OPTIONAL_HABIT_CURRENT_WRITE_GUARD,
                 OPTIONAL_TODAY,OPTIONAL_NATIVE_MY_HABITS,OPTIONAL_NATIVE_CURRENT_PROJECTION,
                 OPTIONAL_MEMORY_CAPTURE,OPTIONAL_MEMORY_OWNER_WRITE,OPTIONAL_CURRENT_TRANSPORT,
                 OPTIONAL_GOALS,OPTIONAL_GOALS_READONLY,OPTIONAL_GOALS_OWNER_READ,OPTIONAL_MEMORY_RECENT,OPTIONAL_CALCOM_TODAY,OPTIONAL_CALCOM_TODAY_UI,OPTIONAL_NOTEBOOK_PROJECTION,OPTIONAL_NOTEBOOK_OWNER_CONTROL,OPTIONAL_WEB_OWNER_GITHUB_URL,
                 OPTIONAL_MEMORY_ACTIVATION,OPTIONAL_MEMORY_TRANSPORT,OPTIONAL_MEMORY_OWNER_ACTIVATION,OPTIONAL_MEMORY_PROVIDER_ROLLOUT,
                 OPTIONAL_HEALTH_AGGREGATE,OPTIONAL_EVENTKIT_TODAY,OPTIONAL_ACCOUNT_REMINDERS_V3)
OPTIONAL_SOURCE=frozenset().union(*OPTIONAL_SLICES)
SERVICES=("plugin","sync","reminders","memory","notebook","learning","calendar","health","habits","goals")
REPOSITORY_ID=0
REPOSITORY="review-required/waypoint-services"
RUNTIME_OWNERS={
    "habits":frozenset(("progress_store.py",)),
    "reminders":frozenset(("current_records_binding.py","reminders_binding.py","reminders_socket.py","reminders_socket_wire.py","test_reminders_binding.py")),
    "memory":frozenset(("memory_context.py","memory_preview.py","memory_selection.py","test_memory_preview.py","test_memory_selection.py")),
    "learning":frozenset(("learning_binding.py","learning_confirmation.py","learning_context.py","learning_gateway_sdk_check.py","learning_readonly.py","learning_startup.py","learning_store.py","test_learning_confirmation.py","test_learning_startup.py","test_learning_store.py")),
    "calendar/icloud":frozenset(("calendar_binding.py","test_calendar_binding.py")),
}
SHARED_RUNTIME=frozenset(("combined_sdk_check.py","read_only_catalog_check.py","serve_systemd.py","server.py","systemd_credentials.py","widget_stats.py"))
AUTH_OWNERS={
    "notebook":frozenset(("notebook-activation.mjs","notebook-activation.test.mjs","notebook-gateway.mjs","notebook-gateway.test.mjs","notebook-grant-store.mjs")),
    "learning":frozenset(("learning-access.mjs","learning-gateway-check.mjs"))
}

def optional_source(names):
    if not isinstance(names,list) or any(type(n) is not str for n in names):
        raise ValueError("invalid source-only module list")
    if names!=sorted(set(names)) or not set(names)<=OPTIONAL_SOURCE:
        raise ValueError("invalid source-only module list")
    selected=set(names)
    if any(selected & group and not group<=selected for group in OPTIONAL_SLICES):
        raise ValueError("incomplete source-only module slice")
    dependencies = (
        (OPTIONAL_GOALS_READONLY,OPTIONAL_GOALS),
        (OPTIONAL_GOALS_OWNER_READ,OPTIONAL_GOALS|OPTIONAL_GOALS_READONLY),
        (OPTIONAL_HEALTH_AGGREGATE,OPTIONAL_HEALTH),
        (OPTIONAL_EVENTKIT_TODAY,OPTIONAL_EVENTKIT|OPTIONAL_TODAY),
        (OPTIONAL_CALCOM_TODAY,OPTIONAL_CALCOM),
        (OPTIONAL_CALCOM_TODAY_UI,OPTIONAL_CALCOM_TODAY|OPTIONAL_CALCOM),
        (OPTIONAL_MEMORY_ACTIVATION,OPTIONAL_MEMORY_RECENT),
        (OPTIONAL_MEMORY_TRANSPORT,OPTIONAL_MEMORY_RECENT|OPTIONAL_MEMORY_ACTIVATION),
        (OPTIONAL_MEMORY_OWNER_ACTIVATION,OPTIONAL_MEMORY_RECENT|OPTIONAL_MEMORY_ACTIVATION|OPTIONAL_MEMORY_TRANSPORT),
        (OPTIONAL_MEMORY_OWNER_WRITE,OPTIONAL_MEMORY_CAPTURE|OPTIONAL_MEMORY_RECENT|OPTIONAL_MEMORY_ACTIVATION|OPTIONAL_MEMORY_TRANSPORT),
        (OPTIONAL_MEMORY_PROVIDER_ROLLOUT,OPTIONAL_MEMORY_RECENT|OPTIONAL_MEMORY_ACTIVATION|OPTIONAL_MEMORY_TRANSPORT),
    )
    if any(selected & group and not required<=selected for group,required in dependencies):
        raise ValueError("incomplete optional source dependency")
    return names

def require_legacy_dependencies(plan,optional):
    if set(optional)&OPTIONAL_WEB_OWNER_GITHUB_URL and not {"sync/auth/issuer.mjs","sync/auth/package-lock.json"}<=set(plan.values()):
        raise ValueError("Owner Web GitHub URL review requires existing issuer and dependency lock")
    if set(optional)&OPTIONAL_NOTEBOOK_PROJECTION and "notebook/integration/adapter.mjs" not in plan.values():
        raise ValueError("Notebook metadata projection requires existing selected adapter")
    if set(optional)&OPTIONAL_NOTEBOOK_OWNER_CONTROL and not {"notebook/auth/notebook-activation.mjs","notebook/auth/notebook-gateway.mjs","notebook/integration/adapter.mjs"}<=set(plan.values()):
        raise ValueError("Notebook owner controls require existing private selected gateway")
    if set(optional)&OPTIONAL_ACCOUNT_REMINDERS_V3 and "plugin/web/apps-sdk-ui/src/reminders-account-contract.ts" not in plan.values():
        raise ValueError("Account Reminders V3 review requires the matching private app decoder")

def family(path):
    first=safe_rel(path).parts[0]
    if first not in SERVICES:raise ValueError("unknown service")
    return first

def sha(data):
    return hashlib.sha256(data).hexdigest()

def unique(items):
    result={}
    for key,value in items:
        if key in result: raise ValueError("duplicate JSON field")
        result[key]=value
    return result

def safe_rel(name):
    if not isinstance(name,str) or (not re.fullmatch(r'[a-zA-Z0-9_./-]+',name)
            and name!="reminders/bridge/waypoint-reminders@.service"):
        raise ValueError("invalid relative source path")
    p=PurePosixPath(name)
    if p.is_absolute() or name!=str(p) or any(x in (".","..") or x.startswith(".") for x in p.parts):
        raise ValueError("invalid relative source path")
    return p

def relocate(name):
    parts = safe_rel(name).parts
    if any(x.lower() in DENY or x.lower().endswith((".env",".pem",".p8",".p12",".key",".sqlite",".sqlite3",".db")) for x in parts):
        raise ValueError("not a reviewed code path")
    if name in ASSETS: return "plugin/"+name
    if len(parts)==2 and parts[0]=="runtime" and Path(name).suffix in SOURCE_SUFFIX:
        n=parts[1]
        for owner, files in RUNTIME_OWNERS.items():
            if n in files:return owner+"/runtime/"+n
        if n in SHARED_RUNTIME:return "sync/"+name
        raise ValueError("unknown runtime-owned source")
    if len(parts)==2 and parts[0]=="auth" and Path(name).suffix in SOURCE_SUFFIX:
        n=parts[1]
        for owner,files in AUTH_OWNERS.items():
            if n in files:return owner+"/auth/"+n
        return "sync/"+name
    if parts[:2]==("integrations","notebook") and len(parts)>2 and Path(name).suffix in SOURCE_SUFFIX:
        return "notebook/integration/"+"/".join(parts[2:])
    if name=="integrations/calendar-selected/README.md":return "calendar/icloud/README.md"
    if name=="integrations/reminders-selected/CONSOLIDATED-HANDOFF.md":return "reminders/integration/CONSOLIDATED-HANDOFF.md"
    if len(parts)>2 and parts[:2]==("web","apps-sdk-ui") and Path(name).suffix in SOURCE_SUFFIX:
        return "plugin/"+name
    # Reviewed UI tests must retain their original relative source imports.
    if len(parts)==1 and (name in ROOT_CHECK_EXACT or ROOT_CHECK.fullmatch(name)):
        return "plugin/"+name
    if parts[0]=="tests" and len(parts)>1 and Path(name).suffix in SOURCE_SUFFIX:
        return "plugin/"+name
    raise ValueError("path outside exact split-source contract: "+name)

def read(root,name,limit=1_000_000):
    relative=safe_rel(name)
    root=root.resolve(strict=True); p=root/relative
    if p.resolve(strict=True)!=p: raise ValueError("symlink source rejected")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size>limit or st.st_nlink!=1:raise ValueError("not single bounded regular source file")
        with os.fdopen(fd,"rb",closefd=False) as f: data=f.read(limit+1)
        if len(data)!=st.st_size:raise ValueError("source size changed")
        return data
    finally:os.close(fd)

def output_root(path,r):
    # Create a fresh, distinct local directory, never replace an existing tree.
    path=path.absolute()
    if path.exists() or path.is_symlink() or path.resolve().is_relative_to(r.resolve()):
        raise ValueError("output must be outside the input and not exist")
    path.mkdir(mode=0o700)
    return path.resolve()

def save(root,name,data):
    target=root/safe_rel(name)
    target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with target.open("xb") as f:f.write(data)
    target.chmod(0o600)

def mapping(names):
    if len(names)>400 or len(names)!=len(set(names)) or not REQUIRED<=set(names):
        raise ValueError("source list is incomplete, duplicate or unexpectedly large")
    res = {name:relocate(name) for name in sorted(names)}
    if len(res)!=len(set(res.values())): raise ValueError("duplicate destination")
    return res

def source_split(names):
    if len(names)!=len(set(names)):raise ValueError("duplicate source list")
    optional=optional_source(sorted(set(names)&OPTIONAL_SOURCE))
    plan=mapping([n for n in names if n not in OPTIONAL_SOURCE])
    if set(plan.values()) & OPTIONAL_SOURCE:raise ValueError("source-only paths cannot enter legacy assembly")
    require_legacy_dependencies(plan,optional)
    return plan,optional

def app_blobs(root,prefix=""):
    blobs={n:read(root,prefix+n,524288) for n in ASSETS}
    if not all(blobs.values()):raise ValueError("empty app artifact")
    entries={}
    for line in blobs["SHA256SUMS"].decode("ascii").splitlines():
        row=re.fullmatch(r"([0-9a-f]{64})  ([a-zA-Z0-9./_-]+)",line)
        if not row or row[2] not in ASSETS[:-1] or row[2] in entries:raise ValueError("invalid app manifest")
        entries[row[2]]=row[1]
    if set(entries)!=set(ASSETS[:-1]) or any(sha(blobs[n])!=entries[n] for n in entries):
        raise ValueError("app manifest mismatch")
    desc=json.loads(blobs["app.json"],object_pairs_hook=unique)
    if (set(desc)!=set(IDENTITY)|{"resource_uri","html_sha256"} or any(desc[k]!=v for k,v in IDENTITY.items())
        or not isinstance(desc["resource_uri"],str) or VERSION.fullmatch(desc["resource_uri"]) is None
        or desc["html_sha256"]!=sha(blobs["app/index.html"])):
        raise ValueError("descriptor identity/resource mismatch")
    if sum(map(len,blobs.values()))>1048576:raise ValueError("app archive budget exceeded")
    return blobs

def migrate(source,out):
    source=source.resolve(strict=True)
    # Path identity only; does not inspect Git credentials, configuration or remotes.
    names=subprocess.check_output(["git","-C",str(source),"ls-files","--cached","-z"]).decode().split("\0")[:-1]
    plan,optional=source_split(names)
    app_blobs(source)
    # Exact approved source bytes only; no recursive copying of hidden files, caches or data.
    data={new:read(source,old) for old,new in plan.items()}
    data.update({n:read(source,n) for n in optional})
    if sum(map(len,data.values()))>8_000_000:raise ValueError("source budget exceeded")
    out=output_root(out,source)
    for n,b in data.items():save(out,n,b)
    save(out,META,(json.dumps({"schemaVersion":3,"legacyToSource":plan,"sourceOnly":optional},indent=2,sort_keys=True)+"\n").encode())
    save(out,"sync/layout.py",Path(__file__).read_bytes())
    return {old:sha(data[new]) for old,new in plan.items()}

def load_inventory(source):
    source=source.resolve(strict=True)
    raw=json.loads(read(source,META,100000),object_pairs_hook=unique)
    if set(raw)!={"schemaVersion","legacyToSource","sourceOnly"} or raw["schemaVersion"]!=3 or not isinstance(raw["legacyToSource"],dict):
        raise ValueError("invalid source mapping")
    optional=optional_source(raw["sourceOnly"])
    # Source-only paths are deliberately not assembled. The manifest records
    # the distinction; absence of the optional module does not enable it.
    plan=mapping(list(raw["legacyToSource"]))
    if raw["legacyToSource"]!=plan:raise ValueError("source mapping cannot change release paths")
    if set(plan.values()) & OPTIONAL_SOURCE:raise ValueError("source-only paths cannot enter legacy assembly")
    require_legacy_dependencies(plan,optional)
    app_blobs(source,"plugin/")
    return plan,optional

def assemble(source,out):
    source=source.resolve(strict=True)
    plan,optional=load_inventory(source)
    data={old:read(source,new) for old,new in plan.items()}
    if sum(map(len,data.values()))>8_000_000:raise ValueError("source budget exceeded")
    out=output_root(out,source)
    for n,b in data.items():save(out,n,b)
    # Assembly creates a private build/test tree, not an authorized deploy archive.
    return {n:sha(b) for n,b in data.items()}

def pack_app(source,out):
    source=source.resolve(strict=True)
    blobs=app_blobs(source,"plugin/")
    # Build in memory; output is always new, never clobber a release.
    import io
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_STORED) as z:
        for name,data in sorted(blobs.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.create_system=3
            info.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(info,data)
    result=stream.getvalue()
    if len(result)>524288:raise ValueError("app ZIP exceeds current operator bound")
    with out.open("xb") as f:f.write(result)
    out.chmod(0o600)
    return {"archiveSha256":sha(result),"archiveBytes":len(result),"filesSha256":{n:sha(b) for n,b in blobs.items()}}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("migrate","assemble","pack-app"))
    p.add_argument("source",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    result={"migrate":migrate,"assemble":assemble,"pack-app":pack_app}[a.action](a.source,a.output)
    print(json.dumps(result,indent=2,sort_keys=True))

if __name__=="__main__":main()
