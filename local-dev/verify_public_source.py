"""Verify committed public service integrity only, never release qualification."""
import hashlib
import json
import subprocess
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args])


def main():
    root = Path(git("rev-parse", "--show-toplevel").decode().strip())
    if Path.cwd().resolve() != root:
        raise SystemExit("Run from the Waypoint monorepo root")
    inventory = json.loads(git("show", "HEAD:services/PUBLIC-SOURCE-HASHES.json"))
    if not (inventory.get("schemaVersion") == 1 and inventory.get("kind") == "waypoint-public-source-integrity" and inventory.get("publicSourceOnly") is True and inventory.get("releaseQualified") is False and inventory.get("privateRepositoryBinding") is None):
        raise SystemExit("Invalid public source-only integrity classification")
    entries = git("ls-tree", "-rz", "HEAD:services").split(b"\0")
    actual = {}
    absent = {"SOURCE-HASHES.json", "sync/source-provenance.json", "plugin/web/standalone-host/reviewed-inputs.json", "plugin/web/standalone-host/owner-disconnected-overlay.json"}
    for entry in entries:
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        name = name.decode()
        if name in absent or kind != "blob" or mode not in ("100644", "100755"):
            raise SystemExit("Unexpected protected receipt or non-file source entry")
        if name != "PUBLIC-SOURCE-HASHES.json":
            actual[name] = hashlib.sha256(git("cat-file", "blob", oid)).hexdigest()
    if actual != inventory.get("sha256"):
        raise SystemExit("Committed public service integrity differs")
    print(f"Public source-only integrity verified for {len(actual)} committed files; not release qualified.")


if __name__ == "__main__":
    main()
