import json,subprocess,sys
from pathlib import Path
p=Path(__file__).resolve().parent
messages=[{"jsonrpc":"2.0","id":i,"method":m,"params":a} for i,(m,a) in enumerate([
("initialize",{"protocolVersion":"2025-11-25"}),("tools/list",{}),("tools/call",{"name":"open_waypoint","arguments":{}}),("resources/list",{}),("resources/read",{"uri":"ui://waypoint-desktop/dashboard-v0.1.1.html"}),("tools/call",{"name":"open_waypoint","arguments":{"x":1}}),("resources/read",{"uri":"file:///etc/passwd"})])]
r=subprocess.run([sys.executable,str(p/"server.py")],input="\n".join(map(json.dumps,messages))+"\n",text=True,capture_output=True,check=True); a=[json.loads(i) for i in r.stdout.splitlines()]
assert len(a)==len(messages) and a[0]["result"]["capabilities"]=={"tools":{},"resources":{}}
t=a[1]["result"]["tools"]; assert len(t)==1 and t[0]["name"]=="open_waypoint" and t[0]["_meta"]["ui"]["visibility"]==["app"]
assert "disconnected" in a[2]["result"]["content"][0]["text"]
resource=a[4]["result"]["contents"][0]; assert resource["text"]==(p/"view.html").read_text()
assert resource["_meta"]["ui"]["csp"]["connectDomains"]==[] and "Desktop mode" in resource["text"] and "tools/call" not in resource["text"]
for item in ("Show fictional example","Hide fictional example","example-course-1","2042-05-14","Introduction to distributed systems"):
    assert item not in resource["text"],item
assert "ui/open-link" in resource["text"] and "https://waypoint.403.wtf/" in resource["text"]
assert "if(!e.isTrusted)return" in resource["text"]
assert "error" in a[5] and "error" in a[6]
print("PASS desktop MCP initialize, single opener, resource bytes, invalid tool/resource denial")
