"""Private owner-local direct remote MCP archive (may be Desktop only).

No registration, Store submission, network, private source or provider
credential. Reuse the existing local packaging path guards. Endpoint/client
values are supplied only by the owner after separately verified access.
"""
from __future__ import annotations
import argparse, datetime, hashlib, io, json, os, re, stat, subprocess, zipfile
from pathlib import Path
from urllib.parse import urlsplit

from owner_local_package import (
    SCHEMA, VERSION, HASH, forbid_ci, private_regular, private_directory,
    canonical_https_mcp, unique,
)

FIELDS = {"existing_package_slug","version","previous_version","mcp_url",
          "authorization_url","token_url","client_mode","registration_url","protected_dcr_registration_verified","read_scope",
          "verified_at_utc","endpoint_read_oauth_verified","pkce_s256_verified","actual_client_mode_verified",
          "desktop_only_may_apply_acknowledged","metadata_and_distribution_approved"}
MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
NAME = "waypoint-direct-remote-DESKTOP-CANDIDATE.zip"
INSTALL_NAME = "waypoint-direct-remote-INSTALL-CANDIDATE-AUTH-PENDING.zip"
SETUP_NAME = "waypoint-direct-remote-INSTALL-CANDIDATE-SETUP-PENDING.zip"
READY = "authenticated-review"
AUTH_PENDING = "install-auth-pending"
SETUP_PENDING = "setup-pending"
READY_FLAGS = {"endpoint_read_oauth_verified", "pkce_s256_verified", "actual_client_mode_verified"}
PENDING_FLAGS = {"endpoint_challenge_and_resource_metadata_verified", "deployed_oauth_provider_profile_reviewed",
                 "pkce_s256_profile_reviewed", "declared_read_scope_contract_reviewed",
                 "recipient_oauth_pending"}
SETUP_FLAGS = {"planned_canonical_https_profile_owner_approved", "intended_cimd_pkce_s256_profile_reviewed",
               "intended_read_scope_contract_reviewed", "provider_setup_pending", "recipient_oauth_pending"}
INSTALL_FIELDS = (FIELDS - READY_FLAGS) | PENDING_FLAGS | {"review_stage"}
SETUP_FIELDS = (FIELDS - READY_FLAGS) | SETUP_FLAGS | {"review_stage"}
STAGES = {
    READY: (FIELDS, READY_FLAGS, NAME, "Use the authorized Waypoint remote MCP service."),
    AUTH_PENDING: (INSTALL_FIELDS, PENDING_FLAGS, INSTALL_NAME,
        "Waypoint remote MCP install candidate. Recipient OAuth sign-in and authenticated access are pending verification."),
    SETUP_PENDING: (SETUP_FIELDS, SETUP_FLAGS, SETUP_NAME,
        "Waypoint remote MCP install candidate. Provider setup and recipient OAuth are pending; endpoint availability is not verified."),
}


def canonical(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False)+"\n").encode()


def endpoint(value):
    # The original helper verifies canonical HTTPS syntax. Add denial of
    # documentation/fixture names for any actual generated candidate.
    if not canonical_https_mcp(value):
        return False
    h=urlsplit(value).hostname
    return (h.split(".")[-1] not in {"invalid","test","example"} and
            h not in {"example.com","example.net","example.org"} and
            not any(h.endswith("."+x) for x in ("example.com","example.net","example.org")))


def same_origin_oauth_url(value, origin):
    if type(value) is not str or len(value)>300 or not re.fullmatch(
        r"https://[a-z0-9.-]+(?:/[A-Za-z0-9_-]+)+",value):
        return False
    return urlsplit(value).netloc==origin


def validate(value, *, with_digest=True, stage=READY):
    if type(stage) is not str or stage not in STAGES:
        raise ValueError("Explicit supported review stage required")
    keys,stage_flags,_,_=STAGES[stage]
    expected=keys|({"reviewed_fields_sha256"} if with_digest else set())
    if type(value) is not dict or set(value)!=expected:
        raise ValueError("Exact reviewed direct remote receipt required")
    if stage!=READY and value["review_stage"]!=stage:
        raise ValueError("Pending receipt must identify its exact review stage")
    required_flags=stage_flags|{"desktop_only_may_apply_acknowledged","metadata_and_distribution_approved"}
    if any(value[k] is not True for k in required_flags):
        if stage==AUTH_PENDING:
            raise ValueError("Actual deployed protected-resource/provider profile, read-scope contract, audience/rights and pending OAuth review required")
        if stage==SETUP_PENDING:
            raise ValueError("Owner-approved planned CIMD profile, intended read scope, audience/rights and pending setup/OAuth review required")
        raise ValueError("Actual endpoint/consent/client-mode/PKCE, metadata/rights and Desktop-only review required")
    slug=value["existing_package_slug"]
    if type(slug) is not str or len(slug)>64 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",slug):
        raise ValueError("Explicit reviewed package identity required")
    versions=[value[k] for k in ("version","previous_version")]
    if any(type(v) is not str or len(v)>32 or not VERSION.fullmatch(v) for v in versions):
        raise ValueError("Reviewed x.y.z wrapper versions required")
    if tuple(map(int,versions[0].split(".")))<=tuple(map(int,versions[1].split("."))):
        raise ValueError("New version must exceed the original wrapper")
    if not endpoint(value["mcp_url"]):
        raise ValueError("Exact owner-reviewed canonical public HTTPS /mcp required")
    host=urlsplit(value["mcp_url"]).netloc
    if not all(same_origin_oauth_url(value[k],host) for k in ("authorization_url","token_url")):
        raise ValueError("Exact owner-reviewed same-origin HTTPS OAuth endpoints required")
    mode=value["client_mode"]
    if type(mode) is not str or mode not in {"cimd","dcr"}:
        raise ValueError("Verified CIMD preferred or explicitly verified DCR fallback required")
    if stage==SETUP_PENDING and mode!="cimd":
        raise ValueError("Setup-pending is restricted to an expressly reviewed intended CIMD profile; DCR requires actual protected support")
    if mode=="cimd":
        if (value["registration_url"] is not None or
                not (value["protected_dcr_registration_verified"] is None or
                     value["protected_dcr_registration_verified"] is False)):
            raise ValueError("CIMD does not declare or attest a DCR endpoint")
    elif (value["protected_dcr_registration_verified"] is not True
            or not same_origin_oauth_url(value["registration_url"],host)):
        raise ValueError("Actual reviewed protected non-anonymous DCR capability and HTTPS endpoint required")
    if stage!=READY:
        # Distinct endpoints are a structural condition of the reviewed
        # pending profile. This is not a live HTTP or OAuth flow check.
        urls=[value[k] for k in ("mcp_url","authorization_url","token_url")]
        if mode=="dcr":urls.append(value["registration_url"])
        if len(set(urls))!=len(urls):
            raise ValueError("Distinct reviewed protected-resource and OAuth endpoints required")
    scope=value["read_scope"]
    if type(scope) is not str or not re.fullmatch(r"[a-zA-Z][A-Za-z0-9._:-]{0,100}[.:]read",scope):
        raise ValueError("Explicit verified read scope required")
    # Scope spelling alone is not permission verification: require owner review.
    t=value["verified_at_utc"]
    if type(t) is not str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",t):
        raise ValueError("Actual UTC verification timestamp required")
    age=datetime.datetime.now(datetime.timezone.utc)-datetime.datetime.strptime(t,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    if age<datetime.timedelta() or age>datetime.timedelta(days=90):
        raise ValueError("Verification expired or not yet valid")
    fields={k:value[k] for k in keys}
    digest=review_digest(fields,stage=stage)
    if with_digest and (type(value["reviewed_fields_sha256"]) is not str or
            not HASH.fullmatch(value["reviewed_fields_sha256"]) or value["reviewed_fields_sha256"]!=digest):
        raise ValueError("Receipt must bind the exact reviewed portable endpoint and metadata")
    return fields,digest


def package_bytes(review, *, stage=READY):
    if type(stage) is not str or stage not in STAGES:
        raise ValueError("Explicit supported review stage required")
    manifest={"$schema":SCHEMA,"name":review["existing_package_slug"],"version":review["version"],
              "description":STAGES[stage][3]}
    # Fixed HTTPS definition. CIMD preferred; DCR is a fallback only when
    # the actual provider supports it and PKCE was independently verified.
    # Setup-pending may name a reviewed intended CIMD profile, not claim
    # live capability. No client identity, static bearer or anonymous fallback.
    auth={"type":"oauth","authorizationUrl":review["authorization_url"],
          "tokenUrl":review["token_url"],"client":{"mode":review["client_mode"]},
          "baseScopes":[review["read_scope"]],"defaultScopes":[]}
    if review["client_mode"]=="dcr":
        auth["registrationUrl"]=review["registration_url"]
    mcp={"$schema":MCP_SCHEMA,"mcpServers":{"waypoint":{"type":"streamable-http","url":review["mcp_url"],
        "extensions":{"com.openai":{"auth":auth}}}}}
    entries={"plugin.json":canonical(manifest),"mcp.json":canonical(mcp)}
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED) as z:
        for name,data in sorted(entries.items()):
            f=zipfile.ZipInfo(name,(1980,1,1,0,0,0));f.create_system=3
            f.external_attr=(stat.S_IFREG|0o644)<<16;z.writestr(f,data)
    result=out.getvalue()
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        if z.namelist()!=sorted(entries) or z.testzip() is not None or any(z.read(k)!=v for k,v in entries.items()):
            raise ValueError("Archive readback failed")
    return result


def review_digest(review, *, stage=READY, archive=None):
    # Preserve the existing authenticated-stage digest for old receipts.
    # Both pending stages additionally bind the exact rendered ZIP, so a
    # source/manifest change cannot reuse an older candidate approval.
    if stage==READY:
        return hashlib.sha256(canonical(review)).hexdigest()
    if stage not in (AUTH_PENDING,SETUP_PENDING):
        raise ValueError("Explicit supported pending stage required")
    if archive is None:
        archive=package_bytes(review,stage=stage)
    return hashlib.sha256(canonical({"stage":stage,"receipt":review,
        "archive_sha256":hashlib.sha256(archive).hexdigest()})).hexdigest()


def read_receipt(root, path):
    path=private_regular(root,path)
    private_directory(root,path.parent)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_nlink!=1 or s.st_mode&0o077 or not 0<s.st_size<=8192:
            raise ValueError("Invalid owner-private receipt")
        raw=f.read(8193)
    if len(raw)>8192:raise ValueError("Invalid receipt bounds")
    def nonfinite(_):raise ValueError("Invalid JSON constant")
    return json.loads(raw,object_pairs_hook=unique,parse_constant=nonfinite)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reviewed-receipt",type=Path,required=True)
    p.add_argument("--private-output-dir",type=Path)
    p.add_argument("--review-hash",action="store_true")
    modes=p.add_mutually_exclusive_group()
    modes.add_argument("--install-candidate",action="store_true",
                       help="Owner-reviewed deployed profile; recipient OAuth pending")
    modes.add_argument("--setup-pending",action="store_true",
                       help="Owner-reviewed intended CIMD profile; deployment and recipient OAuth unverified")
    a=p.parse_args(argv)
    try:
        forbid_ci()
        plugin=Path(__file__).resolve().parents[1]
        root=Path(subprocess.check_output(["git","-C",str(plugin),"rev-parse","--show-toplevel"]).decode().strip()).resolve()
        receipt=read_receipt(root,a.reviewed_receipt)
        stage=SETUP_PENDING if a.setup_pending else AUTH_PENDING if a.install_candidate else READY
        fields,digest=validate(receipt,with_digest=not a.review_hash,stage=stage)
        if a.review_hash:
            print(digest);return 0
        if a.private_output_dir is None:raise ValueError("Private output directory required")
        out=private_directory(root,a.private_output_dir)
        data=package_bytes(fields,stage=stage)
        if stage!=READY and review_digest(fields,stage=stage,archive=data)!=digest:
            raise ValueError("Pending candidate bytes changed after exact review")
        name=STAGES[stage][2]
        z=out/name;check=out/(name+".sha256")
        if os.path.lexists(z) or os.path.lexists(check):raise ValueError("Fresh private output required")
        os.umask(0o077)
        with z.open("xb") as f:f.write(data)
        try:
            with check.open("x",encoding="ascii") as f:f.write(hashlib.sha256(data).hexdigest()+"  "+name+"\n")
        except Exception:
            z.unlink();raise
        if stage==SETUP_PENDING:
            print("Private install candidate; provider setup and recipient OAuth pending. Import may require live connectivity. No upload performed.")
        elif stage==AUTH_PENDING:
            print("Private install candidate; recipient OAuth and authenticated access pending. Desktop-only may apply. No upload performed.")
        else:
            print("Private direct remote candidate; Desktop-only may apply. No upload performed.")
        return 0
    except (OSError,ValueError,KeyError,TypeError,RecursionError,subprocess.CalledProcessError):
        print("Direct portable packaging refused; no private receipt values displayed.")
        return 2


if __name__=="__main__":raise SystemExit(main())
