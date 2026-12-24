#!/usr/bin/env python3
"""Private source release exact-ID verification; never executes application code."""
import os,json,pathlib,sys,time,urllib.error,urllib.parse,urllib.request
from package_app_source import APPS, TAG, SHA, require, sha, strict_json
REPO = os.environ.get("APP_SOURCE_REPOSITORY","")
MAX_FILE = 2 * 1024 * 1024
def validate_version(tag,commit=None):
    require(REPO in APPS and os.environ.get("GITHUB_REPOSITORY")==REPO, "wrong repository")
    require(TAG.fullmatch(tag) is not None, "invalid release tag")
    require(commit is None or SHA.fullmatch(commit) is not None, "invalid commit")
def paths_for(tag,directory):
    prefix=REPO.split("/",1)[1]+"-source-"+tag
    return directory/(prefix+".zip"),directory/(prefix+".receipt.json")
def release_candidates(tag,file):
    validate_version(tag)
    pages=strict_json(file.read_bytes())
    require(isinstance(pages,list) and pages and all(isinstance(page,list) for page in pages),
            "incomplete release metadata listing")
    seen=set()
    matched=[]
    for page in pages:
        for release in page:
            require(isinstance(release,dict) and isinstance(release.get("tag_name"),str)
                    and type(release.get("id")) is int and release["id"]>0 and release["id"] not in seen,
                    "invalid or duplicate release metadata")
            seen.add(release["id"])
            if release["tag_name"]==tag: matched.append(release)
    return matched

def verify_release(tag,commit,directory,metadata,phase):
    validate_version(tag,commit)
    require(phase in ("draft","published"),"invalid release phase")
    archive,receipt=paths_for(tag,directory)
    record=strict_json(receipt.read_bytes())
    require(record["repository"]==REPO and record["tag"]==tag and record["commit"]==commit
            and record["archive"]["sha256"]==sha(archive.read_bytes()),"invalid local release receipt")
    release=strict_json(metadata.read_bytes())
    require(release.get("tag_name")==tag and release.get("draft") is (phase=="draft")
            and release.get("prerelease") is False and type(release.get("id")) is int,
            "unexpected release state")
    assets=release.get("assets")
    require(isinstance(assets,list) and len(assets)==2,"unexpected asset count")
    expected={p.name:{"digest":"sha256:"+sha(p.read_bytes()),"size":p.stat().st_size} for p in (archive,receipt)}
    seen=set()
    for asset in assets:
        name=asset.get("name")
        require(name in expected and name not in seen and asset.get("state")=="uploaded"
                and asset.get("digest")==expected[name]["digest"] and asset.get("size")==expected[name]["size"],
                "release asset digest/identity mismatch")
        seen.add(name)
    require(seen==set(expected),"missing uploaded asset")
    immutable=release.get("immutable") is True
    print(f"Verified {phase} release assets; immutable={immutable}. Exact version/hash verified; no immutability claim unless true.")

def created_id(tag, commit, metadata):
    validate_version(tag, commit)
    row=strict_json(metadata.read_bytes())
    release_id=row.get("id")
    require(type(release_id) is int and release_id>0 and row.get("tag_name")==tag
            and row.get("target_commitish")==commit and row.get("draft") is True
            and row.get("prerelease") is False and row.get("assets")==[],
            "unexpected newly created draft identity")
    expected=f"https://uploads.github.com/repos/{REPO}/releases/{release_id}/assets{{?name,label}}"
    require(row.get("upload_url")==expected,"unexpected draft upload URL")
    return release_id

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def github_request(url, method, data=None, content_type=None):
    # A fixed GitHub API or uploads URL built from validated numeric ID/tag.
    # The existing workflow token is read only within this process, not args.
    token=os.environ.get("GH_TOKEN")
    require(bool(token),"workflow token missing")
    headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
             "X-GitHub-Api-Version":"2022-11-28","User-Agent":"sidebar-private-release"}
    if content_type: headers["Content-Type"]=content_type
    req=urllib.request.Request(url,data=data,headers=headers,method=method)
    opener=urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(req,timeout=15) as response:
            raw=response.read(1_048_577)
            require(len(raw)<=1_048_576,"GitHub response exceeds limit")
            return response.status,strict_json(raw)
    except urllib.error.HTTPError as exc:
        # This caller handles only known HTTP status. Do not expose response body.
        return exc.code,None

def upload_created(tag,commit,directory,metadata):
    release_id=created_id(tag,commit,metadata)
    for path in paths_for(tag,directory):
        # Exact names from validated tag; never overwrite or retry failed POST.
        data=path.read_bytes()
        require(0<len(data)<=MAX_FILE,"invalid asset size")
        url=f"https://uploads.github.com/repos/{REPO}/releases/{release_id}/assets?"+urllib.parse.urlencode({"name":path.name})
        content_type="application/zip" if path.suffix==".zip" else "application/json"
        status,row=github_request(url,"POST",data,content_type)
        require(status==201 and isinstance(row,dict) and row.get("name")==path.name
                and row.get("size")==len(data) and row.get("digest")=="sha256:"+sha(data)
                and row.get("state")=="uploaded","asset upload failed or uncertain; preserve draft")

def wait_draft(tag,commit,directory,metadata,output):
    release_id=created_id(tag,commit,metadata)
    expected={p.name:{"digest":"sha256:"+sha(p.read_bytes()),"size":p.stat().st_size} for p in paths_for(tag,directory)}
    # Six exact-ID reads, at most 25s sleep, no retries of creation/upload/PATCH.
    for delay in (0,1,2,4,8,10):
        if delay: time.sleep(delay)
        status,row=github_request(f"https://api.github.com/repos/{REPO}/releases/{release_id}","GET")
        if status==404: continue
        require(status==200 and isinstance(row,dict) and row.get("id")==release_id
                and row.get("tag_name")==tag and row.get("target_commitish")==commit
                and row.get("draft") is True and row.get("prerelease") is False,
                "unexpected release readback; preserve draft")
        assets=row.get("assets")
        require(isinstance(assets,list) and len(assets)<=len(expected),"unexpected release assets")
        seen=set()
        for asset in assets:
            name=asset.get("name")
            require(name in expected and name not in seen and asset.get("state")=="uploaded"
                    and asset.get("size")==expected[name]["size"]
                    and asset.get("digest")==expected[name]["digest"],
                    "contradictory asset readback; preserve draft")
            seen.add(name)
        if seen!=set(expected): continue
        output.write_text(json.dumps(row,sort_keys=True)+"\n",encoding="utf-8")
        verify_release(tag,commit,directory,output,"draft")
        return
    raise ValueError("exact draft assets not visible within readback window; preserve draft")


def main(args):
    if len(args)==4 and args[0]=="created-id":
        _,tag,commit,metadata=args
        print(created_id(tag,commit,pathlib.Path(metadata)))
    elif len(args)==5 and args[0]=="upload-created":
        _,tag,commit,directory,metadata=args
        upload_created(tag,commit,pathlib.Path(directory),pathlib.Path(metadata))
    elif len(args)==6 and args[0]=="wait-draft":
        _,tag,commit,directory,metadata,output=args
        wait_draft(tag,commit,pathlib.Path(directory),pathlib.Path(metadata),pathlib.Path(output))
    elif len(args)==3 and args[0]=="absent":
        op,tag,file=args
        matches=release_candidates(tag,pathlib.Path(file))
        require(not matches,"release already exists; no overwrite")
    elif len(args)==6 and args[0]=="verify-published-id":
        _,tag,commit,directory,created,published=args
        rid=created_id(tag,commit,pathlib.Path(created))
        row=strict_json(pathlib.Path(published).read_bytes())
        require(row.get("id")==rid and row.get("target_commitish")==commit,"published release identity mismatch")
        verify_release(tag,commit,pathlib.Path(directory),pathlib.Path(published),"published")
    else:
        raise ValueError("invalid package command")
if __name__=="__main__":
    try:
        main(sys.argv[1:])
    except (ValueError,TypeError,KeyError,AttributeError,OSError):
        sys.exit("Blocked: exact private release not verified; preserve draft if one exists.")
