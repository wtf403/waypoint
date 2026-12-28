# Independently staged Mem0 recent-only provider release (REVIEW ONLY)

This is a code-only root-owned staging candidate against active
48b95c53a0c8cad0. No actual provider/listener/permissions/credentials/scope
installed or changed; no user records, state DB, vectors, owner credentials,
principal values or production content read. No service stopped or restarted.
Stage deliberately NOT in current or releases path.

## Verified actual readiness / preimage

* reviewed target mem0-private.service active/running, PID 559588 at preflight, stable
  current symlink /opt/mem0-private/releases/48b95c53a0c8cad0,
  root:root immutable-code directory 0755, root fragment 0644
  SHA256 6b4efa905f8019752f16f044e38ff935f070101c46c72be1ec1fb1041b122552.
  No DropInPaths, NeedDaemonReload=no. Existing primary UID/group names
  mem0-private:mem0-client; PrivateNetwork=yes AF_UNIX only, ProtectSystem
  strict, ProtectHome yes, no privilege increase, task max64, memory max1GiB,
  TimeoutStopSec25s. Existing runtime directory 0750 and socket 0660.
  Private network namespace metadata showed one existing socket LISTEN,
  zero ESTAB at sample only; NOT proof service will remain idle or state
  consistency. No lock acquired. Recheck impact before any approved restart.
* Exact source hashes from live allowlisted files BASE-SOURCE-HASHES.txt,
  only service.py changed; 9/10 original source/requirements files exactly
  preserved (gateway.py d2a63571…, asgi_gateway.py a55b2d06… unchanged).
  Existing maintenance_guard.py verifies exact original fragment path,
  no drop-ins, primary group, state path, MainPID and shared lock. Must
  preserve guard and existing authoritative state; no drop-in workaround.
* Actual pinned runtime versions read via importlib.metadata only:
  uvicorn0.54.0 httptools0.9.0 mem0ai2.2.1 qdrant-client1.21.0
  onnxruntime1.24.4 tokenizers0.22.2 numpy2.4.6 protobuf6.33.6.
  requirements.lock SHA75af37f7f166f82442dfadc758c006489e608475860d49d752a2844f1bcdb1ee.
  Exact model hashes verified:
  model_quint8_avx2.onnx b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21
  tokenizer.json be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037
  config.json 4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23.
  Model ~23MiB, venv ~382MiB, wheels ~71MiB. Disk free ~7.2GiB (96% used).
  Do not duplicate full venv/wheels or copy state; reuse exact pinned venv
  and explicitly copy only three verified model artifacts in later assembly.
* No new recent directory/group or dedicated credential names in current
  provider unit; no corresponding credential names in waypoint-auth unit.
  waypoint-auth.service active DynamicUser=yes, current auth release
  /opt/waypoint-native-auth-releases/60bcce22452f/auth, no dedicated Memory
  bridge source present, no supplementary groups. Separate active SDK runtime
  sidebar-apps-waypoint unchanged. No real owner-account-to-provider mapping,
  current actual keys or grant assessed. No real memory read from any route.

## Exact source and lifecycle

RELEASE-SOURCE-HASHES.txt records staged code plus requirements. The prior
tested source modules are repackaged into explicit private waypoint_recent/
namespace (real package init files, relative imports preserved; avoids
possible top-level memory import ambiguity). New recent_provider_release.py
protected composition: absent activation env flag -> no import/credential/
owner/group/provider query, exact protected policy, no broad scope,
verify current actual waypoint-auth service's primary effective UID/GID
through fixed systemd metadata + /proc/<MainPID>/status (only identity
fields), require same current main PID, dedicated bridge group distinct
from existing provider/peer primary groups and owner identities distinct.
Require already-existing exact provider owner membership from Gateway
without enumeration, then read only separately provisioned 32-byte control/
read keys, validate names/modes/root ownership. Source rejects absent/malformed
policy or key mismatch and leaves old operation available. Provider socket
transport uses previous tested finite two-channel protocol and same RLock.
Explicit env flag alone does not authorize owner content: safe config
policy needed, per-owner first-party approval and per-read proof still
required. No records accessed by optional startup/approve.

SERVICE-OVERLAY.patch purely optional hook after existing state verification
and normal general listener bind. Existing startup, general gateway,
principal loading, state integrity, no-outbound restrictions and maintenance
guard untouched; optional init failure generic/unavailable, with general
service running. On shutdown close recent threads/lease before closing
shared Memory/Qdrant. TRANSPORT-SHUTDOWN-OVERLAY.patch caps total dedicated
thread join budget at six seconds (not six per thread) inside current
25-second service manager stop budget plus up-to-15s general Uvicorn grace.
If read stuck, refuse close of shared store, let process shutdown
supervisor own failure; controlled lifecycle/rollback before activation.
No second Memory process can open same embedded Qdrant. Do NOT attempt
standalone data reader, hot inject, live patching or opening state path.

8 exact provider activation unit fixtures passed Mac and reviewed target, actual
isolated no-network nonroot reviewed target staged package fixture uses three distinct
nonroot UID/GID identities and dedicated fixture directory group, exact
Gateway source, Qdrant-client1.21.0 :memory: synthetic data. Real wrong
UID same allowed socket group denied, replay/wrong key/channel/frame/expiry/
foreign binding refused, actual Node owner gateway through both channels
returned five fictional date/text rows w/o IDs, concurrent revoke discarded
in-flight result; 3 exact metadata / 11 point reads including revoked
last one, no raw/foreign data. Actual fixture receipt reviewed target-RELEASE-FIXTURE.txt.
No fixture opened actual provider state or socket; only prior approved
source/SDK dependency reused.

## Independent rollout, actual permission and recovery

No hot-live socket mount is possible: existing process owns one embedded
Qdrant and no reload hook. One **separate Mem0 provider restart** required
to mount dedicated channels, but provider can be staged/mounted with
auth/Waypoint SDK runtime unchanged. Then it is disconnected until separate
authorized bridge setup. Current auth DynamicUser lacks new group + bridge
code/key; consumer requires separate auth restart, not Waypoint SDK restart.
Prefer coordinate auth bridge setup first (no provider reads/disabled until
ready), obtain verified current auth DynamicUser UID/GID, then one provider
activation restart. If auth UID changes later provider fails closed (exact
UID and keys), explicit rebind/restart required. Do not grant access via
old mem0-client membership, ACL workaround or broad static permissions.
No app/MCP host scope yet; first-party read only after separate owner consent.

Operator review and next exact actions, none performed here:
1. Verify current release/unit/base/model/venv identities again and
   stage manifest. Existing stage is root-only non-runnable code, no live
   files changed. Materialize new immutable release directory named from
   exact source/assembly hash (no mutable pointer until approved), copy only
   root-reviewed code + 3 exact verified model artifacts (23MiB) with exact
   file hashes; no venv/wheels duplicate, no state copy or path change.
   Use explicit old immutable venv in adjusted unit ExecStart per
   UNIT-DELTA.REVIEW.txt. Verify regular code/model files root-owned not
   writable by provider, checksums, source guard; no symlinks except existing
   reviewed current release pointer. Review optional off startup/old general
   route parity before enabling. Stage-only fixture cannot prove live startup.
2. Owner explicitly authorizes **dedicated read-only recent-memory receiver
   for exact verified private Waypoint/Mem0 owner namespace + one controlled
   Mem0 service restart**, not search/write/delete/export or broad API.
   Separate authorization to prepare auth bridge/group/restart if needed.
   Infrastructure approval alone does not permit actual content reads.
   Protected owner mapping solely normal operator provisioning, verify
   exact relation (boolean match only, no credential values shown). User
   does not manually name Memory record IDs. Register only dedicated group,
   exact scoped runtime dir, exact base-unit delta, separate keys/protected
   policy after review. Existing guard requires original fragment/path/state,
   do NOT add drop-ins. No secret values in source, stage, chat, logs,
   or CI; systemd protected key files only (no credential names present
   currently). Current auth identity resolved after its separately authorized
   restart if necessary. Validate exact root:root 0440 mounted credential
   metadata and numeric UID/GID, strict 2750/0660 socket directory/child modes.
3. Before actual provider stop/restart, verify latest active old socket
   connection metadata and guard status; zero connections not guaranteed
   no operation. Require controlled maintenance window and independent
   consistent recovery plan, if snapshot of private state is needed obtain
   separate approval; existing stopped snapshot helper requires exclusive
   guard and service stopped, never run live or query state to infer
   consistency. Preserve old release pointer and exact original base unit
   in root-only rollback custody. Do not delete or migrate actual state.
   Validate unit and stage offline, change pointer/unit only with approved
   activation. Restart only mem0-private (auth/SDK unchanged if already
   prepared), verify old authorized local gateway health without reading
   personal records, exactly two new sockets and denied unrelated peer/
   unknown/malformed proof, no public TCP, no general permissions changed.
   If optional listener fails, leave existing Mem0 available; no repeated
   blind restart or alternate broad permissions.
4. Owner then opens new first-party Waypoint recent page using normal
   owner sign-in, chooses 7/30/90 days and separately approves up to five
   newest short text+creation-date previews, 5-minute read-only lease.
   Each deliberate click read only; no automatic query or persistent
   consent. Owner inspects private browser result, assistant must not log
   actual contents. Explicit disconnect/expiry revokes, no deletion of
   memories. Any MCP app-specific read grant/host-private output proof is
   separately reviewed; do not treat cookie as MCP auth. Current source
   readiness is only provider, not activated app or auth bridge.

Rollback on any failure: stop only approved provider candidate through
current authoritative unit, ensure threads stopped/shared state not
concurrently opened; restore exact old unit/base SHA and previous immutable
current release pointer, reload service manager only for actual approved
unit restoration, then restart old service once with original lock/state.
No state migration performed so revert code/unit rather than restoring/
overwriting live data. Remove newly created dedicated socket/runtime/group
and key/policy only after verifying they belong exclusively to optional
feature and no active authorized bridge; otherwise disable and preserve for
review. Do not remove old general API, old credentials, state, any unrelated
user/service or backup. If old restart/state verification fails, stop and
report; do not reinitialize empty state or clear maintenance lock. No actual
activation, snapshot, permissions, credential or restart in this stage.
