"""Stable install-once Web shell format; publication only after real live review.
No account IDs, secret, credentials, source UI or executable is packaged.
"""
import argparse,datetime as dt,hashlib,io,json,os,re,struct,urllib.request,urllib.error,zipfile,zlib
from pathlib import Path
from urllib.parse import urlsplit
p=Path(__file__).resolve().parent
SCOPE="waypoint.canonical.read";ORIGIN="https://waypoint.403.wtf";RESOURCE=ORIGIN+"/mcp";ISSUER=ORIGIN+"/api/auth"
MANIFEST=json.loads((p/"plugin.json").read_text())
CONTRACT=json.loads((p/"contract.json").read_text())
ICON=(p/"assets/icon.png").read_bytes()
def digest(b):return hashlib.sha256(b).hexdigest()
def jb(v):return (json.dumps(v,sort_keys=True,indent=2)+"\n").encode()
def check(flag,reason):
    if not flag:raise ValueError(reason)
def validate():
    check(set(CONTRACT)=={"format","endpoint","issuer","authorization_url","token_url","scope","client_mode","client_id","callback","token_endpoint_auth_method"},"contract fields changed")
    check(CONTRACT|{"client_id":None,"callback":None}=={"format":"portable-fixed-oauth-shell-v1","endpoint":RESOURCE,
        "issuer":ISSUER,"authorization_url":ISSUER+"/oauth2/authorize","token_url":ISSUER+"/oauth2/token","scope":SCOPE,
        "client_mode":"provided","client_id":None,"callback":None,"token_endpoint_auth_method":"none"},"canonical contract mismatch")
    check(set(MANIFEST)=={"$schema","name","version","description","author","extensions"} and MANIFEST["name"]=="waypoint" and
          MANIFEST["$schema"]=="https://agent-plugins.org/schemas/1.0.0/plugin.schema.json" and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",MANIFEST["version"]),"manifest mismatch")
    interface=MANIFEST["extensions"]["com.openai"]["interface"]
    check(set(interface)=={"displayName","shortDescription","logo","composerIcon","category","capabilities"} and
          interface["logo"]==interface["composerIcon"]=="./assets/icon.png" and interface["capabilities"]==["Interactive"],"interface mismatch")
    check(ICON.startswith(b"\x89PNG\r\n\x1a\n") and len(ICON)<100000,"invalid icon")
    pos=8;kinds=[]
    while pos<len(ICON):
        n,kind=struct.unpack_from(">I4s",ICON,pos);end=pos+8+n
        check(end+4<=len(ICON) and zlib.crc32(kind+ICON[pos+8:end])&0xffffffff==struct.unpack_from(">I",ICON,end)[0],"invalid PNG")
        check(kind in (b"IHDR",b"IDAT",b"IEND"),"unexpected PNG chunk")
        if kind==b"IHDR":check(struct.unpack_from(">IIBBBBB",ICON,pos+8)==(128,128,8,6,0,0,0),"incorrect icon dimensions")
        kinds.append(kind);pos=end+4
    check(kinds[0]==b"IHDR" and kinds[-1]==b"IEND" and b"IDAT" in kinds,"invalid PNG structure")
    if CONTRACT["client_id"] is not None:
        check(isinstance(CONTRACT["client_id"],str) and re.fullmatch(r"[A-Za-z0-9_-]{10,256}",CONTRACT["client_id"]),"invalid provided client")
        u=urlsplit(CONTRACT["callback"] or "")
        check(u.scheme=="https" and u.netloc=="chatgpt.com" and bool(u.path) and not u.query and not u.fragment,"unreviewed callback")
    else:check(CONTRACT["callback"] is None,"unpaired callback")
    return digest(jb({"manifest":digest(jb(MANIFEST)),"contract":digest(jb(CONTRACT)),"icon":digest(ICON)}))
def archive():
    auth={"type":"oauth","authorizationUrl":CONTRACT["authorization_url"],"tokenUrl":CONTRACT["token_url"],
          "authorizationServerBase":ISSUER,"resource":RESOURCE,"client":{"mode":"provided","clientId":CONTRACT["client_id"],"tokenEndpointAuthMethod":"none"},
          "baseScopes":[SCOPE],"defaultScopes":[]}
    mcp={"$schema":"https://agent-plugins.org/schemas/1.0.0/mcp.schema.json","mcpServers":{"waypoint":{"type":"streamable-http","url":RESOURCE,"extensions":{"com.openai":{"auth":auth}}}}}
    entries={"plugin.json":jb(MANIFEST),"mcp.json":jb(mcp),"assets/icon.png":ICON}
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,data in sorted(entries.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.create_system=3;info.external_attr=0o100644<<16;info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data,compresslevel=9)
    return b.getvalue()
def stage_shell(parent, payload):
    """Expose exactly the three reviewed ZIP members as a clean release directory."""
    names=("assets/icon.png","mcp.json","plugin.json")
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        check(tuple(sorted(z.namelist())) == names and z.testzip() is None, "unexpected shell membership")
        data={name:z.read(name) for name in names}
    root=parent/"plugin-shell"
    root.mkdir(mode=0o700,exist_ok=False)
    (root/"assets").mkdir(mode=0o700)
    for name in names:
        with (root/name).open("xb") as handle:
            handle.write(data[name])

def stage_source(parent):
    """Retain stable source only, never an importable MCP shell or ZIP."""
    root=parent/"plugin-shell-SOURCE-NOT-INSTALLABLE"
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    (root/"assets").mkdir(mode=0o700)
    names=("plugin.json","contract.json","assets/icon.png")
    hashes=[]
    for name in names:
        data=(p/name).read_bytes()
        with (root/name).open("xb") as handle:
            handle.write(data)
        hashes.append(digest(data)+"  "+name)
    with (root/"SHA256SUMS").open("x") as handle:
        handle.write("\n".join(hashes)+"\n")
    with (root/"SOURCE-NOT-INSTALLABLE.txt").open("x") as handle:
        handle.write("Source for review only. No mcp.json, authorized installer, ZIP, or consent is included. "
                     "Do not import this directory. Compatible hosted releases reuse the reviewed installed shell.\n")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
opener=urllib.request.build_opener(NoRedirect())
def public_metadata(url):
    with opener.open(urllib.request.Request(url,headers={"Accept":"application/json"}),timeout=6) as r:
        check(r.geturl()==url and r.status==200,"metadata route unavailable")
        b=r.read(32769);check(len(b)<=32768,"metadata too large")
        return json.loads(b)
def live():
    m=public_metadata(ORIGIN+"/.well-known/oauth-protected-resource/mcp")
    check(m.get("resource")==RESOURCE and m.get("authorization_servers")==[ISSUER] and m.get("scopes_supported")==[SCOPE],"protected resource mismatch")
    i=public_metadata(ORIGIN+"/.well-known/oauth-authorization-server/api/auth")
    check(i.get("issuer")==ISSUER and i.get("authorization_endpoint")==CONTRACT["authorization_url"] and i.get("token_endpoint")==CONTRACT["token_url"] and
          SCOPE in i.get("scopes_supported",[]) and "none" in i.get("token_endpoint_auth_methods_supported",[]) and "S256" in i.get("code_challenge_methods_supported",[]) and
          "authorization_code" in i.get("grant_types_supported",[]),"live issuer contract mismatch")
    try:
        opener.open(urllib.request.Request(RESOURCE,headers={"Accept":"application/json, text/event-stream"}),timeout=6)
    except urllib.error.HTTPError as e:
        check(e.code==401 and ORIGIN+"/.well-known/oauth-protected-resource/mcp" in e.headers.get("WWW-Authenticate",""),"canonical unauthorized challenge missing")
    else:raise ValueError("endpoint is not protected")
def main():
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path,required=True);a.add_argument("--source-only",action="store_true");args=a.parse_args()
    contract_digest=validate()
    if args.source_only:
        check(not args.out.exists() and not args.out.is_symlink(),"source output already present; use fresh temporary directory")
        stage_source(args.out)
        print("Stable Web shell source retained; NOT INSTALLABLE.");return
    args.out.mkdir(parents=True,exist_ok=True)
    # Shared output can contain this build's desktop assets only; never
    # mistake stale Web files from an earlier gated run for a new release.
    check(not any(q.name.startswith(("waypoint-web-v","plugin-shell","WEB-SHELL-GATE")) for q in args.out.iterdir()),
          "Web output already present; use a fresh temporary release directory")
    gate=args.out/"WEB-SHELL-GATE.txt"
    # The private operator-reviewed receipt is a distinct approval, not a
    # synthetic fixture or the existing legacy application's identifier.
    raw=os.environ.get("WAYPOINT_WEB_SHELL_REVIEW","")
    if not CONTRACT["client_id"] or not raw:
        gate.write_text("WEB ZIP withheld: canonical OAuth client and actual Web Connect/sidebar review are not yet approved. Existing released Web shell, if any, remains untouched.\n")
        print(gate.read_text().strip());return
    try:
        check(len(raw.encode())<=8192,"oversized review")
        review=json.loads(raw)
        check(set(review)=={"repository","contract_sha256","zip_sha256","deployed_revision","verified_at_utc","client_id","callback","scope","actual_connect_verified","actual_sidebar_verified","actual_iphone_open_verified","actual_web_upload_verified","distribution_authorized","no_refresh_or_write"},"invalid review fields")
        now=dt.datetime.now(dt.timezone.utc);stamp=dt.datetime.strptime(review["verified_at_utc"],"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        check(dt.timedelta()<=now-stamp<=dt.timedelta(days=7),"review freshness")
        check(review["repository"]=="review-required/waypoint-services" and review["contract_sha256"]==contract_digest and review["client_id"]==CONTRACT["client_id"] and review["callback"]==CONTRACT["callback"] and review["scope"]==SCOPE and
          re.fullmatch(r"[0-9a-f]{40}",review["deployed_revision"]) and all(review[k] is True for k in ("actual_connect_verified","actual_sidebar_verified","actual_iphone_open_verified","actual_web_upload_verified","distribution_authorized","no_refresh_or_write")),"owner/live review mismatch")
        payload=archive();check(digest(payload)==review["zip_sha256"],"actual reviewed artifact mismatch")
        live()
    except (ValueError,TypeError,KeyError,OSError,urllib.error.URLError):
        gate.write_text("WEB ZIP withheld: current live OAuth/Connect review or exact metadata did not qualify. Existing released Web shell remains untouched.\n")
        print(gate.read_text().strip());return
    # Staging failures must stop the job, never upload a partial directory.
    stage_shell(args.out,payload)
    target=args.out/("waypoint-web-v"+MANIFEST["version"]+".zip")
    with target.open("xb") as f:f.write(payload)
    with (target.parent/(target.name+".sha256")).open("x") as f:f.write(digest(payload)+"  "+target.name+"\n")
    gate.write_text("Verified reviewed Web shell contract. Versioned release only; remote implementation updates do not change this ZIP.\n")
    print(gate.read_text().strip())
if __name__=="__main__":main()
