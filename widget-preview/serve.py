#!/usr/bin/env python3
"""Private Waypoint art preview. Only localhost and manifest-verified assets."""
import argparse
import hashlib
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
VALID_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,100}\Z")
HEX_SHA = re.compile(r"[a-f0-9]{64}\Z")
SAFE_SVG_TAGS = {
    "svg", "g", "path", "rect", "circle", "ellipse", "polygon", "polyline",
    "line", "defs", "linearGradient", "radialGradient", "stop", "clipPath",
    "mask", "title", "desc", "pattern", "use",
}
FORMATS = {"png": "image/png", "svg": "image/svg+xml", "webp": "image/webp"}
CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "font-src data:; img-src 'self' data:; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def require_asset(root, item, fmt):
    record = item.get("files", {}).get(fmt)
    if not isinstance(record, dict):
        raise ValueError(f"{item.get('id')}: no {fmt} asset")
    raw_path = record.get("path", "")
    rel = PurePosixPath(raw_path)
    if rel.is_absolute() or rel.parts[:1] != ("widget-art",) or ".." in rel.parts:
        raise ValueError(f"{item.get('id')}: invalid relative asset path")
    path = root.joinpath(*rel.parts)
    art_root = (root / "widget-art").resolve(strict=True)
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(art_root) or not path.is_file() or path.suffix != "." + fmt:
        raise ValueError(f"{item.get('id')}: asset outside art directory or wrong extension")
    if any((root.joinpath(*rel.parts[:i])).is_symlink() for i in range(1, len(rel.parts)+1)):
        raise ValueError(f"{item.get('id')}: symlink asset refused")
    body = path.read_bytes()
    sig = record.get("sha256", "")
    if not HEX_SHA.fullmatch(sig) or hashlib.sha256(body).hexdigest() != sig or len(body) != record.get("bytes"):
        raise ValueError(f"{item.get('id')}: asset hash or size mismatch")
    if fmt == "svg":
        if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
            raise ValueError(f"{item.get('id')}: external XML definitions refused")
        svg = ElementTree.fromstring(body)
        for node in svg.iter():
            if node.tag.rsplit("}", 1)[-1] not in SAFE_SVG_TAGS:
                raise ValueError(f"{item.get('id')}: unsafe SVG element")
            for key, value in node.attrib.items():
                k = key.rsplit("}", 1)[-1].lower()
                if k.startswith("on") or k == "style":
                    raise ValueError(f"{item.get('id')}: unsafe SVG attribute")
                if k == "href" and not value.startswith("#"):
                    raise ValueError(f"{item.get('id')}: external SVG reference")
                for target in re.findall(r"url\((.*?)\)", value, re.I):
                    if not target.strip("'\" ").startswith("#"):
                        raise ValueError(f"{item.get('id')}: external SVG URL")
    return body


def tag_list(value):
    """Expose only string tags; never pass arbitrary manifest records to the UI."""
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    if isinstance(value, list):
        return list(dict.fromkeys(v.strip() for v in value if isinstance(v, str) and v.strip()))
    return []


def build_routes(root, preview):
    root, preview = root.resolve(strict=True), preview.resolve(strict=True)
    manifest_path = root / "widget-art" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schemaVersion") != 1 or not isinstance(manifest.get("scenes"), list):
        raise ValueError("Unsupported manifest schema")
    scenes = []
    routes = {}
    seen = set()
    for item in manifest["scenes"]:
        ident = item.get("id", "")
        if not VALID_ID.fullmatch(ident) or ident in seen:
            raise ValueError("Duplicate or invalid scene identifier")
        seen.add(ident)
        fmt = item.get("preferredFormat", "png")
        if fmt not in FORMATS:
            raise ValueError(f"{ident}: unsupported preferred format")
        try:
            body = require_asset(root, item, fmt)
        except (ValueError, ElementTree.ParseError):
            if fmt != "svg":
                raise
            # A source PNG is an exact fallback if its trace cannot be safely served.
            fmt = "png"
            body = require_asset(root, item, fmt)
        url = "/assets/" + ident
        routes[url] = (FORMATS[fmt], body)
        scenes.append({
            "id": ident,
            "title": item.get("title", ident),
            "trigger": item.get("trigger", ""),
            "state": tag_list(item.get("eligibleStates")) or tag_list(item.get("state")) or ["unspecified"],
            "timeOfDay": tag_list(item.get("timeOfDay")) or ["unspecified"],
            "season": tag_list(item.get("season")) or ["unspecified"],
            "occasion": tag_list(item.get("occasion")) or ["unspecified"],
            "foreground": item.get("recommendedForeground", "white"),
            "format": fmt,
            "url": url,
        })
    # Only the hand-picked normalized presentation data is served, never raw manifest paths.
    routes["/manifest.json"] = (
        "application/json; charset=utf-8",
        json.dumps({"schemaVersion": 1, "sceneCount": len(scenes), "scenes": scenes},
                   ensure_ascii=False, separators=(",", ":")).encode(),
    )
    html = preview.read_bytes()
    routes["/"] = routes["/index.html"] = ("text/html; charset=utf-8", html)
    return routes, len(scenes)


def run(port, root=HERE.parent, preview=HERE / "index.html"):
    routes, count = build_routes(root, preview)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.serve(head=False)

        def do_HEAD(self):
            self.serve(head=True)

        def serve(self, head):
            # Literal lookup, no URL decoding, no filesystem access, directory listing or redirect.
            raw_target = self.requestline.split(maxsplit=2)[1]
            result = routes.get(self.path) if raw_target == self.path else None
            if result is None:
                mime, body, status = "text/plain; charset=utf-8", b"Not found\n", 404
            else:
                mime, body, status = *result, 200
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if not head:
                self.wfile.write(body)

    class LocalHTTPServer(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    with LocalHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Waypoint preview: http://127.0.0.1:{server.server_port}/ ({count} verified scenes; loopback only)", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=57220)
    args = parser.parse_args()
    run(args.port)
