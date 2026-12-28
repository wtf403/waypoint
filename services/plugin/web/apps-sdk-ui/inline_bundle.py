from pathlib import Path
import re,hashlib,json,sys
assert sys.argv[1:] in ([], ["--web-review"]), "only explicit --web-review may export separate non-plugin HTML"
web_review=sys.argv[1:]==["--web-review"]
p=Path("dist");h=(p/"index.html").read_text()
scripts=list((p/"assets").glob("*.js"));styles=list((p/"assets").glob("*.css"))
# The constrained Vite build omits the otherwise unused preload polyfill.
# Keep the single-inline assumption explicit; fail closed if the build changes.
if not web_review:
    assert len(scripts)==len(styles)==1, "constrained app requires one JS and CSS asset"
    assert not re.search(r"<link\b[^>]*\bmodulepreload\b",h,re.I), "unexpected module preload"
js=scripts[0].read_text();css=styles[0].read_text()
if not web_review:
    assert not re.search(r"\bimport\s*\(",js), "unexpected dynamic import in constrained app"
# SDK ships KaTeX font declarations used only by math UI, which this app does not render.
# Remove exactly these external font declarations rather than download or expose any font.
pattern=r"@font-face\s*\{[^{}]*\}"
n=0
def drop(m):
    global n
    body=m.group(0)
    if re.search(r"font-family:KaTeX_[A-Za-z0-9]+;",body) and re.search(r"url\(https://cdn\.openai\.com/common/fonts/katex/KaTeX_[A-Za-z0-9]+-[A-Za-z]+\.woff2\)",body):
        n+=1;return ""
    return body
css=re.sub(pattern,drop,css);assert n==20,n
# This app imports no math renderer. Remove only the exact pinned, globally
# bundled KaTeX selector groups, never other SDK selectors or theme tokens.
# Fail closed if the dependency shape or app capabilities change.
assert json.loads(Path("package-lock.json").read_text())["packages"]["node_modules/@openai/apps-sdk-ui"]["version"]=="0.2.2", "unexpected SDK version"
assert "katex" not in js.lower(), "math UI now present; keep KaTeX CSS"
math_rules=0
def drop_math(m):
    global math_rules
    selector=m.group(1)
    if ".katex" not in selector:return m.group(0)
    assert all(re.match(r"\.katex(?:[-.\s#:\[>|+~]|$)",part.lstrip()) for part in selector.split(",")), "mixed math and app CSS selector"
    math_rules+=1
    return ""
css=re.sub(r"([^{}]+)\{([^{}]*)\}",drop_math,css)
assert math_rules==227 and ".katex" not in css, math_rules
assert not re.search(r"url\(|@import\s",css,re.I);assert "</script" not in js.lower() and "</style" not in css.lower();h,n=re.subn(r"<script type=\"module\" crossorigin src=\"/assets/[^\"]+\.js\"></script>",lambda m:"<script type=\"module\">\n"+js+"\n</script>",h);assert n==1;h,n=re.subn(r"<link rel=\"stylesheet\" crossorigin href=\"/assets/[^\"]+\.css\">",lambda m:"<style>\n"+css+"\n</style>",h);assert n==1;assert not re.search(r"<(?:script|link)[^>]+(?:src|href)=",h,re.I);assert all(t in js for t in ["waypoint.progress","life_os.read","memory.metadata_list","Health is not connected","Yearly coverage unavailable"]);assert "waypoint.habit_complete" not in js and "waypoint.habit_add" not in js;
parked_tools=("reminders.account_catalog","reminders.account_current_list","notebook.learning.selected")
if web_review:
    assert all(tool in js for tool in parked_tools), "expected explicit review-only provider seams"
else:
    assert all(tool not in js for tool in parked_tools), "parked provider seam in constrained app build"
    assert len(h.encode())<=524288, "plugin HTML exceeds existing operator bound"
out=Path("Waypoint-Web-Review.html" if web_review else "Waypoint-Apps-SDK-UI.html")
out.write_text(h);print("web-review only; not an app archive" if web_review else "self-contained constrained app",len(h.encode()),hashlib.sha256(h.encode()).hexdigest());print("SDK lock",hashlib.sha256(Path("package-lock.json").read_bytes()).hexdigest())
