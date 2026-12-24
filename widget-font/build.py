#!/usr/bin/env python3
"""Build Waypoint Digits from the original hand-drawn stroke SVG. macOS CoreGraphics + fontTools."""
from pathlib import Path
import hashlib, json, re, subprocess, tempfile
from xml.etree import ElementTree as ET
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
SVG = HERE.parent / "widget-art/digits.svg"
SOURCE_SHA = "dd6234f8afa0b31bd0ef47d51d29cf962c81eb5aa66978f9f1a91857d5222ab5"
UPM = 1000
SCALE = 10
BASELINE = 99
TRACKING = 6
NS = {"s": "http://www.w3.org/2000/svg"}
TOKEN = re.compile(r"[MLHVCZ]|-?\d+(?:\.\d+)?")

def parse(path):
    tokens = TOKEN.findall(path)
    if re.sub(r"[\s,]","",path) != "".join(tokens):
        raise ValueError("unexpected SVG syntax")
    i=0; xy=(0,0); start=xy; out=[]
    while i<len(tokens):
        op=tokens[i]; i+=1
        num={"M":2,"L":2,"H":1,"V":1,"C":6,"Z":0}[op]
        values=[float(v) for v in tokens[i:i+num]]; i+=num
        if op=="H": values=[values[0],xy[1]]; op="L"
        elif op=="V": values=[xy[0],values[0]]; op="L"
        if op=="Z": xy=start
        else:
            xy=tuple(values[-2:])
            if op=="M": start=xy
        out.append({"op":op,"points":values})
    return out

def build():
    data=SVG.read_bytes()
    if hashlib.sha256(data).hexdigest()!=SOURCE_SHA:
        raise ValueError("original source SVG digest changed")
    root=ET.fromstring(data)
    commands=[]; widths=[]
    for i in range(10):
        symbol=root.find(f".//s:symbol[@id='digit-{i}']",NS)
        assert symbol is not None
        x,y,w,h=map(float,symbol.attrib["viewBox"].split())
        assert (x,y,h)==(0,0,100)
        path=symbol.find("s:path",NS)
        assert path is not None and path.attrib["stroke-width"]=="18" and path.attrib["stroke-linecap"]=="round" and path.attrib["stroke-linejoin"]=="round"
        widths.append(round((w+TRACKING)*SCALE))
        commands.append(parse(path.attrib["d"]))
    with tempfile.TemporaryDirectory(prefix="waypoint-font-build-") as tmp:
        exe=Path(tmp)/"expand"
        subprocess.run(["swiftc",str(HERE/"expand.swift"),"-o",str(exe)],check=True)
        res=subprocess.run([str(exe)],input=json.dumps(commands).encode(),capture_output=True,check=True)
        outlines=json.loads(res.stdout)

    names=[".notdef","space"]+[f"digit{i}" for i in range(10)]
    glyphs={n:TTGlyphPen(None).glyph() for n in names}
    for i,outline in enumerate(outlines):
        pen=TTGlyphPen(None); q=Cu2QuPen(pen,max_err=0.5,reverse_direction=False)
        active=False
        for cmd in outline:
            op=cmd["op"]; p=cmd["points"]
            pts=[(p[k]*SCALE,(BASELINE-p[k+1])*SCALE) for k in range(0,len(p),2)]
            if op=="M":
                if active: q.closePath()
                q.moveTo(pts[0]); active=True
            elif op=="L": q.lineTo(pts[0])
            elif op=="Q": q.qCurveTo(*pts)
            elif op=="C": q.curveTo(*pts)
            elif op=="Z":
                q.closePath();active=False
            else: raise ValueError("unexpected outline command")
        if active:q.closePath()
        glyphs[f"digit{i}"]=pen.glyph()
    fb=FontBuilder(UPM,isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({32:"space",**{48+i:f"digit{i}" for i in range(10)}})
    fb.setupGlyf(glyphs)
    metrics={".notdef":(500,0),"space":(300,0)}
    for i,w in enumerate(widths):
        n=f"digit{i}"; g=fb.font["glyf"][n]
        assert g.numberOfContours>0
        metrics[n]=(w,g.xMin)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=1000,descent=-100,lineGap=0)
    fb.setupNameTable({"familyName":"Waypoint Digits","styleName":"Regular",
        "uniqueFontIdentifier":"WaypointDigits-Regular-1.000","fullName":"Waypoint Digits Regular",
        "psName":"WaypointDigits-Regular","version":"Version 1.000",
        "copyright":"Original Waypoint vector numerals; no third-party typeface glyphs."})
    fb.setupOS2(sTypoAscender=1000,sTypoDescender=-100,sTypoLineGap=0,
        usWinAscent=1000,usWinDescent=100,sCapHeight=970,sxHeight=0,usWeightClass=700,
        fsSelection=0x40)
    fb.setupPost(keepGlyphNames=True)
    fb.setupMaxp()
    fb.font.recalcTimestamp=False
    fb.font["head"].created=fb.font["head"].modified=2082844800
    target=HERE/"WaypointDigits-Regular.ttf"
    fb.save(target)
    with TTFont(target) as font:
        assert font.getGlyphOrder()==names
        assert set(font.getBestCmap())=={32,*range(48,58)}
        assert all(font["glyf"][n].numberOfContours>0 for n in names[2:])
        print("glyph metrics",[(n,font["hmtx"][n],(font["glyf"][n].xMin,font["glyf"][n].yMin,font["glyf"][n].xMax,font["glyf"][n].yMax)) for n in names[2:]])
    print(hashlib.sha256(target.read_bytes()).hexdigest(),target.name)

if __name__=="__main__": build()
