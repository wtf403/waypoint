#!/usr/bin/env python3
"""Validate and package the exact app source; no plugin/runtime execution."""
import hashlib
import json
import pathlib
import re
import stat
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
FILES = ("app.json", "app/index.html", "app/icon.svg")
def digest(data):
    return hashlib.sha256(data).hexdigest()
def verify():
    blobs={}
    for name in (*FILES,"SHA256SUMS"):
        path=ROOT/name
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>262144:
            raise ValueError("invalid app asset")
        blobs[name]=path.read_bytes()
    entries={}
    for line in blobs["SHA256SUMS"].decode("ascii").splitlines():
        row=re.fullmatch(r"([0-9a-f]{64})  ([a-zA-Z0-9./_-]+)",line)
        if row is None or row[2] not in FILES or row[2] in entries:
            raise ValueError("invalid app manifest")
        entries[row[2]]=row[1]
    if set(entries)!=set(FILES) or any(digest(blobs[n])!=entries[n] for n in FILES):
        raise ValueError("app manifest mismatch")
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise ValueError("duplicate descriptor field")
            out[k]=v
        return out
    app=json.loads(blobs["app.json"],object_pairs_hook=unique)
    if (set(app)!={"route","server_name","title","tool_name","resource_uri","html_sha256"}
            or app["route"]!="life-os" or app["server_name"]!="life-os-preview"
            or app["title"]!="Waypoint" or app["tool_name"]!="life_os.open"
            or app["resource_uri"]!="ui://life-os-preview/today-v0.2.0"
            or app["html_sha256"]!=digest(blobs["app/index.html"])):
        raise ValueError("descriptor contract mismatch")
    return blobs
def main():
    if len(sys.argv)!=2:raise ValueError("provide a new output ZIP path")
    target=pathlib.Path(sys.argv[1])
    with zipfile.ZipFile(target,"x",compression=zipfile.ZIP_STORED) as z:
        for name,data in sorted(verify().items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.create_system=3
            info.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(info,data)
    print(digest(target.read_bytes()),target.name)
if __name__=="__main__": main()
