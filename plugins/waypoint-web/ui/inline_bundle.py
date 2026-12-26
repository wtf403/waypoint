from pathlib import Path
import re,hashlib
p=Path("dist");h=(p/"index.html").read_text();js=next((p/"assets").glob("*.js")).read_text();css=next((p/"assets").glob("*.css")).read_text()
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
css=re.sub(pattern,drop,css);assert n==20,n;assert not re.search(r"url\(|@import\s",css,re.I);assert "</script" not in js.lower() and "</style" not in css.lower();h,n=re.subn(r"<script type=\"module\" crossorigin src=\"/assets/[^\"]+\.js\"></script>",lambda m:"<script type=\"module\">\n"+js+"\n</script>",h);assert n==1;h,n=re.subn(r"<link rel=\"stylesheet\" crossorigin href=\"/assets/[^\"]+\.css\">",lambda m:"<style>\n"+css+"\n</style>",h);assert n==1;assert not re.search(r"<(?:script|link)[^>]+(?:src|href)=",h,re.I);assert all(t in js for t in ["waypoint.progress","life_os.read","memory.metadata_list","Health is not connected","Yearly coverage unavailable"]);assert "waypoint.habit_complete" not in js and "waypoint.habit_add" not in js;Path("Waypoint-Apps-SDK-UI.html").write_text(h);print("self-contained",len(h.encode()),hashlib.sha256(h.encode()).hexdigest());print("SDK lock",hashlib.sha256(Path("package-lock.json").read_bytes()).hexdigest())
