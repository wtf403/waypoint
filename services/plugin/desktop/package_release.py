"""Validate retained Desktop shell bytes, or package an intentionally revised shell.
No server secrets, fixture export, provider data, or release publication.
"""
import argparse, hashlib, io, json, re, stat, zipfile
from pathlib import Path
from package_view import BANNER, BRIDGE, build as wrap_owner

ROOT = Path(__file__).resolve().parent
MEMBERS = ("assets/icon.svg", "mcp.json", "plugin.json", "server.py", "view.html")
# Only change together with an independently reviewed Desktop version update.
PINNED_VERSION = "0.1.1"
PINNED_ZIP_SHA = "0000000000000000000000000000000000000000000000000000000000000000"
MAX_MEMBER = 524288
MAX_ARCHIVE = len(MEMBERS) * MAX_MEMBER + 65536

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def check(value, reason):
    if not value:
        raise ValueError(reason)

def regular(path, limit):
    check(path.resolve() == path and path.is_file() and not path.is_symlink(), "noncanonical Desktop source or archive")
    check(0 < path.stat().st_size <= limit, "Desktop file outside existing bound")
    raw = path.read_bytes()
    check(len(raw) <= limit, "Desktop file outside existing bound")
    return raw

def reviewed_members():
    check(__debug__, "optimised Python is not supported")
    files = {name: regular(ROOT / name, MAX_MEMBER) for name in MEMBERS}
    version = json.loads(files["plugin.json"])["version"]
    check(isinstance(version, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), "invalid Desktop version")
    # Recover the exact owner document from the already reviewed immutable view;
    # no Vite/build/npm or current hosted UI dependency is required. Reusing the
    # original wrapper verifies its OWNER_SHA and its exact link/banner bridge.
    view = files["view.html"]
    banner, bridge = BANNER.encode(), BRIDGE.encode()
    check(view.count(banner) == view.count(bridge) == 1, "Desktop wrapper drift")
    owner = view.replace(banner, b"", 1).replace(bridge, b"", 1)
    check(wrap_owner(owner) == view, "Desktop owner/wrapper pin changed")
    check(b"waypoint.403.wtf/" in view and b"tools/call" not in view, "Desktop transport boundary changed")
    return version, files

def archive_name(version):
    return f"waypoint-desktop-v{version}.zip"

def validate_archive(raw, files, *, expected_digest=None):
    check(0 < len(raw) <= MAX_ARCHIVE, "Desktop archive outside member bounds")
    if expected_digest is not None:
        check(sha(raw) == expected_digest, "Desktop release checksum pin mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        check(z.namelist() == list(MEMBERS) and z.testzip() is None, "Desktop archive inventory or CRC mismatch")
        for i in z.infolist():
            check(i.file_size == len(files[i.filename]) and i.file_size <= MAX_MEMBER and not i.flag_bits & 1
                  and i.compress_type == zipfile.ZIP_DEFLATED and stat.S_IFMT(i.external_attr >> 16) == stat.S_IFREG,
                  "Desktop archive member shape changed")
            check(z.read(i.filename) == files[i.filename], "Desktop archive source bytes differ")

def render(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in MEMBERS:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, files[name], compresslevel=9)
    raw = out.getvalue()
    validate_archive(raw, files)
    return raw

def require_pin(version):
    check(version == PINNED_VERSION and PINNED_ZIP_SHA != "0"*64 and re.fullmatch(r"[0-9a-f]{64}", PINNED_ZIP_SHA), "separate Desktop version/checksum review required")

def verify_existing(archive, checksum, receipt):
    version, files = reviewed_members()
    require_pin(version)
    name = archive_name(version)
    check(archive.name == name and checksum.name == name + ".sha256", "wrong immutable Desktop release asset names")
    raw = regular(archive, MAX_ARCHIVE)
    expected = (PINNED_ZIP_SHA + "  " + name + "\n").encode("ascii")
    check(regular(checksum, 256) == expected, "Desktop checksum sidecar mismatch")
    validate_archive(raw, files, expected_digest=PINNED_ZIP_SHA)
    # This receipt is not an installer or authority to publish. Never emit a ZIP
    # on this path; the original release stays where it already is.
    doc = {"version": version, "archiveSha256": sha(raw), "archiveBytes": len(raw),
           "filesSha256": {name: sha(files[name]) for name in MEMBERS},
           "disposition": "existing-immutable-desktop-shell-retained-no-rebuild"}
    check(receipt.absolute().resolve() == receipt.absolute() and not receipt.absolute().is_relative_to(ROOT.parents[1]), "review receipt must be external to the checkout")
    with receipt.open("x") as f:
        f.write(json.dumps(doc, sort_keys=True, indent=2) + "\n")
    print(json.dumps(doc, sort_keys=True))

def package(out):
    version, files = reviewed_members()
    require_pin(version)
    raw = render(files)
    validate_archive(raw, files, expected_digest=PINNED_ZIP_SHA)
    out = out.absolute()
    check(out.resolve() == out and not out.is_relative_to(ROOT.parents[1]), "Desktop package output must be external to the checkout")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = out / archive_name(version)
    with target.open("xb") as f:
        f.write(raw)
    with target.with_name(target.name + ".sha256").open("x") as f:
        f.write(sha(raw) + "  " + target.name + "\n")
    print(target.name)

def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("out", nargs="?", type=Path)
    a.add_argument("--verify-existing", type=Path)
    a.add_argument("--checksum", type=Path)
    a.add_argument("--receipt", type=Path)
    a.add_argument("--derive-pin", action="store_true", help="print reviewed candidate digest only; no installer")
    args = a.parse_args()
    if args.verify_existing is not None:
        check(args.out is None and args.checksum is not None and args.receipt is not None and not args.derive_pin, "exact retained archive verification arguments required")
        verify_existing(args.verify_existing, args.checksum, args.receipt)
    elif args.derive_pin:
        check(args.out is None and args.checksum is None and args.receipt is None, "derive-only prints no package")
        version, files = reviewed_members()
        raw = render(files)
        print(json.dumps({"version": version, "candidateZipSha256": sha(raw), "disposition": "review-only-not-a-release"}, sort_keys=True))
    else:
        check(args.out is not None and args.checksum is None and args.receipt is None, "explicit Desktop package output required")
        package(args.out)

if __name__ == "__main__":
    main()
