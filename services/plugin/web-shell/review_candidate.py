"""Create the first private, owner-only Connect candidate; never publish it."""
from __future__ import annotations
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import sys
from build import CONTRACT, SCOPE, archive, check, digest, live, stage_shell, validate

REPO = "review-required/waypoint-services"
ID = "0"

def unique(pairs):
    result = {}
    for key, value in pairs:
        check(key not in result, "duplicate review field")
        result[key] = value
    return result

def prepare(out):
    if ID == "0": raise ValueError("Public source snapshot has no reviewed private publication binding")
    # The deployment review is distinct from a later distribution/real Connect
    # receipt. Only a protected owner-main dispatch may stage these exact bytes.
    env = os.environ
    check(env.get("GITHUB_ACTIONS") == "true" and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
          and env.get("GITHUB_REPOSITORY") == REPO and env.get("GITHUB_REPOSITORY_ID") == ID
          and env.get("GITHUB_REF") == "refs/heads/main"
          and env.get("GITHUB_ACTOR") == env.get("GITHUB_TRIGGERING_ACTOR") == "wtf403", "owner dispatch required")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    repo = event["repository"]
    commit = env["GITHUB_SHA"]
    check(event.get("sender", {}).get("login") == "wtf403" and repo.get("private") is True
          and str(repo.get("id")) == ID and repo.get("full_name") == REPO
          and re.fullmatch("[a-f0-9]{40}",commit) and event.get("inputs",{}).get("approved_commit") == commit,
          "wrong repository or revision")
    check(CONTRACT.get("client_id") and CONTRACT.get("callback"), "canonical public client not configured")
    raw = env.get("WAYPOINT_WEB_CANDIDATE_REVIEW","")
    check(0 < len(raw.encode()) <= 8192, "missing candidate review")
    review = json.loads(raw,object_pairs_hook=unique)
    flags = {"owner_private_upload_authorized", "client_enrolled", "exact_callback_reviewed",
             "github_flow_reviewed", "canonical_read_only", "no_refresh_or_write"}
    fields = {"repository","source_commit","deployed_revision","contract_sha256",
              "client_id","callback","scope","reviewed_at_utc"}
    check(set(review) == fields | flags and all(review[k] is True for k in flags), "invalid candidate review")
    check(review["repository"] == REPO and review["source_commit"] == commit
          and re.fullmatch("[a-f0-9]{40}",review["deployed_revision"])
          and review["contract_sha256"] == validate() and review["client_id"] == CONTRACT["client_id"]
          and review["callback"] == CONTRACT["callback"] and review["scope"] == SCOPE,"candidate binding mismatch")
    now = dt.datetime.now(dt.timezone.utc)
    reviewed = dt.datetime.strptime(review["reviewed_at_utc"],"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    check(dt.timedelta() <= now-reviewed <= dt.timedelta(days=7), "expired candidate review")
    live()  # public exact metadata and anonymous challenge only; no credentials
    payload = archive()  # same deterministic bytes the final release will check
    out.mkdir(mode=0o700, parents=False, exist_ok=False)
    stage_shell(out, payload)
    name = "waypoint-PRIVATE-CONNECT-PENDING.zip"
    with (out/name).open("xb") as f: f.write(payload)
    with (out/(name+".sha256")).open("x") as f: f.write(f"{digest(payload)}  {name}\n")
    print("Owner-review candidate ready. Web upload, real consent and iPhone Open are NOT verified.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    try:
        prepare(parser.parse_args().out)
    except (KeyError, OSError, TypeError, ValueError):
        sys.exit("No candidate created or approved for distribution: verify owner dispatch, protected review, client and canonical HTTPS.")
