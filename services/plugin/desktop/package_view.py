"""Wrap only the reviewed owner-disconnected HTML for a local desktop MCP app."""
import hashlib
import sys
from pathlib import Path

OWNER_SHA = "a33fd445acbd3402dc5bfcfffae5aed1f3145c6f651f0c066ec8bcceffbefacc"
BRIDGE = """<script>
(() => {
  let bound=false, parentOrigin, canOpen=false, activeLink=null, seq=0;
  const url='https://waypoint.403.wtf/';
  const status=document.getElementById('wp-desktop-link-status');
  const button=document.getElementById('wp-desktop-dashboard-link');
  const fallback=()=>{status.textContent='Open this address in your browser: '+url;};
  if(button)button.addEventListener('click',e=>{
    if(!e.isTrusted)return;
    if(!bound||!canOpen||activeLink!==null){fallback();return;}
    const id='waypoint-dashboard-link-'+(++seq);activeLink=id;
    status.textContent='Opening browser…';
    send({id,method:'ui/open-link',params:{url}});
    setTimeout(()=>{if(activeLink===id){activeLink=null;fallback()}},8000);
  });
  const send=(obj)=>window.parent.postMessage({jsonrpc:'2.0',...obj},parentOrigin==='null'||!parentOrigin?'*':parentOrigin);
  window.addEventListener('message',e=>{
    if(e.source!==window.parent||!e.data||e.data.jsonrpc!=='2.0'||(bound&&e.origin!==parentOrigin))return;
    const m=e.data;
    if(!bound&&m.id==='waypoint-desktop-init'&&m.result&&typeof m.result.protocolVersion==='string'){
      parentOrigin=e.origin;bound=true;canOpen=!!m.result.hostCapabilities?.openLinks;send({method:'ui/notifications/initialized'});return;
    }
    if(bound&&activeLink!==null&&m.id===activeLink){
      activeLink=null;
      if(m.error||m.result?.isError||!m.result)fallback();
      else status.textContent='Browser requested. Dashboard sign-in may be required.';
      return;
    }
    if(bound&&m.id!==undefined&&(m.method==='ping'||m.method==='ui/resource-teardown'))send({id:m.id,result:{}});
  });
  if(window.parent===window)return;
  send({id:'waypoint-desktop-init',method:'ui/initialize',params:{protocolVersion:'2026-01-26',appInfo:{name:'Waypoint',version:'0.1.1'},appCapabilities:{}}});
})();
</script>
"""
BANNER = '<section style="padding:.55rem 1rem;font:12px system-ui;color:inherit;border-bottom:1px solid color-mix(in srgb,currentColor 12%,transparent)"><p role="status" style="margin:0 0 .45rem">Desktop mode · Account and provider data are disconnected.</p><button id="wp-desktop-dashboard-link" type="button" style="font:inherit;color:inherit;border:1px solid currentColor;background:transparent;border-radius:8px;min-height:36px;padding:.3rem .7rem;cursor:pointer">Open Waypoint in browser ↗</button><p id="wp-desktop-link-status" aria-live="polite" style="margin:.35rem 0 0;overflow-wrap:anywhere">https://waypoint.403.wtf/ · Sign-in may be required.</p></section>'

def build(raw):
    assert hashlib.sha256(raw).hexdigest()==OWNER_SHA
    html=raw.decode('utf-8')
    assert html.count('</body>')==1 and html.count('<body>')==1
    assert 'tools/call' not in html and 'ui/initialize' not in html
    return html.replace('<body>','<body>'+BANNER).replace('</body>',BRIDGE+'</body>').encode()
if __name__ == '__main__':
    result=build(Path(sys.argv[1]).read_bytes())
    Path(sys.argv[2]).write_bytes(result)
