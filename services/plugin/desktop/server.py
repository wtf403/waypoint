"""App-only Waypoint sidebar. No network or host inventory."""
import base64
import json
from pathlib import Path
import sys

URI = "ui://waypoint-desktop/dashboard-v0.1.1.html"
VIEW = Path(__file__).with_name("view.html").read_text(encoding="utf-8")
RESOURCE_META = {"ui": {"csp": {"connectDomains": [], "resourceDomains": [], "frameDomains": []}}}
# Global entrypoint labels use MCP Tool.icons, not the plugin logo.
ICONS = [{"src": "data:image/svg+xml;base64," +
          base64.b64encode(Path(__file__).with_name("assets").joinpath("icon.svg").read_bytes()).decode("ascii"),
          "mimeType": "image/svg+xml", "sizes": ["48x48"]}]
TOOL = {"name": "open_waypoint", "title": "Waypoint",
        "description": "Open the Waypoint dashboard in disconnected desktop mode.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
        "icons": ICONS,
        "_meta": {"ui": {"resourceUri": URI, "visibility": ["app"]},
                  "openai/ui": {"entrypoints": [{"type": "global"}]}}}
VERSIONS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}
LIMIT = 65536


def send(request_id, result=None, error=None):
    response = {"jsonrpc": "2.0", "id": request_id}
    if error is None:
        response["result"] = result
    else:
        response["error"] = {"code": error[0], "message": error[1]}
    print(json.dumps(response, ensure_ascii=True, separators=(",", ":")), flush=True)


def main():
    while True:
        line = sys.stdin.buffer.readline(LIMIT + 1)
        if not line:
            return
        if len(line) > LIMIT or not line.endswith(b"\n"):
            send(None, error=(-32700, "Invalid input"))
            return
        try:
            msg = json.loads(line)
        except (UnicodeError, ValueError, RecursionError):
            send(None, error=(-32700, "Invalid JSON"))
            continue
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            send(None, error=(-32600, "Invalid request"))
            continue
        if "id" not in msg:  # MCP notifications have no response.
            continue
        request_id = msg["id"]
        if not (type(request_id) is int or isinstance(request_id, str)):
            send(None, error=(-32600, "Invalid ID"))
            continue
        method = msg["method"]
        params = msg.get("params", {})
        if not isinstance(params, dict):
            send(request_id, error=(-32602, "Invalid params"))
            continue
        if method == "initialize":
            version = params.get("protocolVersion")
            send(request_id, {"protocolVersion": version if isinstance(version, str) and version in VERSIONS else "2025-11-25",
                              "capabilities": {"tools": {}, "resources": {}},
                              "serverInfo": {"name": "waypoint-desktop", "title": "Waypoint", "version": "0.1.1"}})
        elif method == "ping":
            send(request_id, {})
        elif method == "tools/list":
            send(request_id, {"tools": [TOOL]})
        elif method == "tools/call":
            if params.get("name") == TOOL["name"] and params.get("arguments", {}) == {}:
                send(request_id, {"content": [{"type": "text", "text": "Waypoint dashboard opened. Account and provider data are disconnected."}]})
            else:
                send(request_id, error=(-32602, "Unknown tool or arguments"))
        elif method == "resources/list":
            send(request_id, {"resources": [{"uri": URI, "name": "Waypoint", "mimeType": "text/html;profile=mcp-app", "_meta": RESOURCE_META}]})
        elif method == "resources/templates/list":
            send(request_id, {"resourceTemplates": []})
        elif method == "resources/read":
            if params.get("uri") == URI:
                send(request_id, {"contents": [{"uri": URI, "mimeType": "text/html;profile=mcp-app", "text": VIEW, "_meta": RESOURCE_META}]})
            else:
                send(request_id, error=(-32602, "Unknown resource"))
        elif method == "prompts/list":
            send(request_id, {"prompts": []})
        else:
            send(request_id, error=(-32601, "Method not found"))


if __name__ == "__main__":
    main()
