"""Rebuild only the actual shared owner UI, sans fictional examples.
No state, provider credentials, account data, listener or deployment.
"""
import argparse, importlib.util, json, os, re, sys, tempfile
from pathlib import Path
MODULE=Path(__file__).resolve().parent
ROOT=MODULE.parents[1]
STANDALONE=ROOT/"plugin/web/standalone-host"
spec=importlib.util.spec_from_file_location("waypoint_reviewed_source",STANDALONE/"build.py")
review=importlib.util.module_from_spec(spec);spec.loader.exec_module(review)

def substitute(text,old,new):
    review.require(text.count(old)==1,"desktop transformation source mismatch")
    return text.replace(old,new)

def remove_examples(app):
    p=app/"src/Calendar.tsx"; s=p.read_text()
    s=substitute(s,"import {fictionalCalendar} from './calendar-sample';\n","")
    s=substitute(s,"const [example,setExample]=useState(Boolean(fictionalItems)),[mode,setMode]=useState<Mode>('Month');","const example=false; const [mode,setMode]=useState<Mode>('Month');")
    s=substitute(s," const exampleSnapshot=useMemo(()=>fictionalSnapshot??fictionalCalendar(fictionalDay),[fictionalDay,fictionalSnapshot]);\n","")
    s=substitute(s,"example?exampleSnapshot:actual&&!expired","actual&&!expired")
    s=substitute(s,"example?'Fictional example · no account data':snapshot?","snapshot?")
    s=substitute(s,"{(example||!snapshot)&&<Button variant=\"ghost\" color=\"secondary\" aria-pressed={example} onClick={()=>{setExample(old=>!old);setMode('Month')}}>{example?'Hide example':'Show fictional example'}</Button>}","")
    p.write_text(s)
    p=app/"src/Learning.tsx";s=p.read_text()
    s=substitute(s,"{fictionalLearningLibrary,learningTitle","{learningTitle")
    s=substitute(s,"const [demo,setDemo]=useState(false),[library,setLibrary]=useState<LearningLibrary>(fictionalLearningLibrary);","const demo=false; const [library,setLibrary]=useState<LearningLibrary>({folders:[],items:[]});")
    lines=s.splitlines(keepends=True)
    removed=[l for l in lines if l.lstrip().startswith(("const showExample=","const leaveExample="))]
    review.require(len(removed)==2,"learning example controls mismatch")
    s="".join(l for l in lines if l not in removed)
    s=substitute(s,'{demo&&<Button variant="ghost" color="secondary" className="learning-exit" onClick={leaveExample}>Exit example</Button>}',"")
    s=substitute(s,'      <Button variant="ghost" color="secondary" onClick={showExample}>Show fictional example</Button>\n',"")
    p.write_text(s)
    p=app/"src/learning-contract.ts";s=p.read_text()
    start=s.index("export function fictionalLearningLibrary")
    end=s.index("// Deployment declaration only:",start)
    p.write_text(s[:start]+s[end:])
    p=app/"src/HealthTab.tsx";s=p.read_text()
    s=substitute(s,"disconnectedReadings, fictionalHealthExample,","disconnectedReadings,")
    start=s.index("export function HealthTab(){")
    s=s[:start]+'''export function HealthTab(){
 const readings=disconnectedReadings;
 return <section className="wp-health" aria-labelledby="health-title">
  <h2 className="sr-only" id="health-title">Health overview</h2>
  <div className="wp-health-context"><p className="text-secondary">Noop · Not connected</p></div>
  <dl className="wp-health-rings" aria-label="Unavailable health readings">
   {prominent.map(metric=><MetricRing key={metric} metric={metric} readings={readings} day={null}/>)}
  </dl>
  <div className="wp-health-sections">
   <details className="wp-health-disclosure"><summary><span>What metrics mean</span><Caret/></summary><SourceRows readings={readings} includeSources={false}/></details>
  </div>
 </section>;
}
'''
    p.write_text(s)
    p=app/"src/health-example.ts";s=p.read_text()
    start=s.index("const missing =")
    keep=s.index("export const disconnectedReadings:",start)
    end=s.index("const recentDay",keep)
    p.write_text(s[:start]+s[keep:end])
    # The actual owner source does not import other sample modules after these
    # transformations. The desktop artifact will have no example controls or
    # sentinel fixture records; ordinary UI labels, dates and definitions remain.

def build(out,cache):
    out=out.absolute()
    review.require(out.resolve()==out and not out.exists() and not out.is_relative_to(ROOT) and out.parent.is_dir(),"fresh external output required")
    cache=cache.resolve(strict=True)
    manifest=json.loads(review.safe_read(STANDALONE,"reviewed-inputs.json"))
    tree=review.reviewed_tree(ROOT/"plugin/web/apps-sdk-ui",manifest)
    patch=review.safe_read(STANDALONE,"saved-progress.patch")
    review.require(review.digest(patch)=="4253c16b33f667e2396d58739ab95f4e7130123896f6c7a4ced4d32e05abbd38","reviewed source overlay drift")
    with tempfile.TemporaryDirectory(prefix="waypoint-desktop-review-") as tmp:
        scratch=Path(tmp).resolve();home=scratch/"home";home.mkdir(mode=0o700)
        usercfg=scratch/"npm-user.config";globalcfg=scratch/"npm-global.config"
        review.write_new(usercfg,b"");review.write_new(globalcfg,b"")
        env={"PATH":os.environ["PATH"],"HOME":str(home),"NPM_CONFIG_USERCONFIG":str(usercfg),
              "NPM_CONFIG_GLOBALCONFIG":str(globalcfg),"NPM_CONFIG_UPDATE_NOTIFIER":"false","NPM_CONFIG_OFFLINE":"true",
              "NPM_CONFIG_AUDIT":"false","NPM_CONFIG_FUND":"false","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":os.devnull,
              "GIT_CONFIG_SYSTEM":os.devnull,"GIT_OPTIONAL_LOCKS":"0","LC_ALL":"C","TZ":"UTC","PYTHONDONTWRITEBYTECODE":"1"}
        review.require(review.run(["node","--version"],scratch,env,True).strip()==manifest["toolchain"]["node"],"node version not reviewed")
        review.require(review.run(["npm","--version"],scratch,env,True).strip()==manifest["toolchain"]["npm"],"npm version not reviewed")
        app=scratch/"plugin/web/apps-sdk-ui"
        for name,data in tree.items():review.write_new(app/name,data)
        review.write_new(scratch/"saved-progress.patch",patch)
        review.run(["git","apply","--unidiff-zero","--check","saved-progress.patch"],scratch,env)
        review.run(["git","apply","--unidiff-zero","saved-progress.patch"],scratch,env)
        remove_examples(app)
        for file,dest in (("browser-host.ts","src/browser-host.ts"),("vite.browser.config.mjs","vite.browser.config.mjs"),("inline_browser_bundle.py","inline_browser_bundle.py")):
            review.write_new(app/dest,review.safe_read(STANDALONE,file))
        review.run(["npm","ci","--offline","--ignore-scripts","--no-audit","--no-fund","--cache",str(cache)],app,env)
        review.require((app/"package-lock.json").read_bytes()==tree["package-lock.json"],"lockfile changed")
        review.run(["node_modules/.bin/tsc","--noEmit"],app,env)
        review.run(["node_modules/.bin/vite","build","--config","vite.browser.config.mjs"],app,env)
        review.run([sys.executable,"-B","inline_browser_bundle.py"],app,env)
        raw=(app/"Waypoint-Browser-Dashboard.html").read_bytes()
        review.require(len(raw)<=review.OWNER_LIMIT and all(t.encode() not in raw for t in review.OWNER_FORBIDDEN),"desktop capability/size boundary")
        for fixture in ("Show fictional example","Hide fictional example","example-course-1","2042-05-14","Introduction to distributed systems"):
            review.require(fixture.encode() not in raw,"example content present: "+fixture)
        review.require(not re.search(rb'<(?:script|link)[^>]+(?:src|href)=',raw,re.I),"external resource")
        review.write_new(out,raw)
        print(json.dumps({"bytes":len(raw),"sha256":review.digest(raw),"disposition":"desktop-owner-disconnected-no-examples"}))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--review-only",required=True,action="store_true");p.add_argument("--npm-cache",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args();build(a.output,a.npm_cache)
