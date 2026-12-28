"""Optional dedicated internal Memory context; no active OAuth issuer or grant.

Only an independently reviewed, owner-consented gateway may mint short signed
exact-body Memory proofs. This verifier fails closed without configured routes.
The signature key is distinct from the ordinary runtime bearer; no new key is
created/read here. A signed proof is not itself owner-selection authorization.
"""
import base64, hashlib, hmac, re
try:
    from .learning_context import buffered_body, replay_body, decode
    from .memory_selection import (VerifiedMemoryRequest, METADATA, PREVIEW,
                                   valid_request)
    from .memory_preview import valid_ids, utc_now
except ImportError:
    from learning_context import buffered_body, replay_body, decode
    from memory_selection import VerifiedMemoryRequest, METADATA, PREVIEW, valid_request
    from memory_preview import valid_ids, utc_now

HEADER = b"x-waypoint-memory-context"
DOMAIN = b"waypoint-memory-selected-read-v1."
ENCODED = re.compile(rb"[A-Za-z0-9_-]{1,1536}\.[0-9a-f]{64}")
HEX = re.compile(r"[0-9a-f]{64}")
FIELDS = {"schemaVersion","kind","accountRef","sessionRef","consentRef",
          "scope","issuedAt","expiresAt","bodySha256"}


class MemoryContextError(ValueError):pass


def _require(ok):
    if not ok:raise MemoryContextError("invalid selected Memory context")


def verify_memory_context(raw, key, body, *, clock=utc_now):
    try:
        _require(type(raw) is bytes and bool(ENCODED.fullmatch(raw))
                 and type(key) is bytes and len(key) >= 32
                 and type(body) is bytes and len(body) <= 16384)
        data,sig=raw.split(b".")
        expected=hmac.new(key,DOMAIN+data,hashlib.sha256).hexdigest().encode("ascii")
        _require(hmac.compare_digest(sig,expected))
        plain=base64.b64decode(data+b"="*((4-len(data)%4)%4),altchars=b"-_",validate=True)
        _require(base64.urlsafe_b64encode(plain).rstrip(b"=")==data)
        ctx=decode(plain)
        _require(type(ctx) is dict and set(ctx)==FIELDS
                 and type(ctx["schemaVersion"]) is int and ctx["schemaVersion"]==1
                 and ctx["kind"]=="waypoint-memory-selected-read"
                 and all(type(ctx[k]) is str and HEX.fullmatch(ctx[k])
                         for k in ("accountRef","sessionRef","consentRef","bodySha256"))
                 and hmac.compare_digest(ctx["bodySha256"],hashlib.sha256(body).hexdigest()))
        proof=VerifiedMemoryRequest(ctx["accountRef"],ctx["sessionRef"],ctx["consentRef"],
                                    ctx["scope"],ctx["issuedAt"],ctx["expiresAt"])
        _require(valid_request(proof,clock(),proof.scope))
        msg=decode(body)
        _require(type(msg) is dict and msg.get("jsonrpc")=="2.0"
                 and "id" in msg and type(msg["id"]) in (str,int))
        method=msg.get("method")
        if method=="tools/list":
            _require(set(msg) in ({"jsonrpc","id","method"},{"jsonrpc","id","method","params"})
                     and msg.get("params",{})=={})
        else:
            _require(method=="tools/call" and set(msg)=={"jsonrpc","id","method","params"}
                     and type(msg["params"]) is dict)
            params=msg["params"]
            _require(set(params)=={"name","arguments"} and type(params["arguments"]) is dict)
            if proof.scope==METADATA:
                _require(params["name"]=="memory.metadata_list" and params["arguments"]=={})
            else:
                _require(params["name"]=="memory.preview_selected"
                         and set(params["arguments"])=={"ids"}
                         and valid_ids(params["arguments"]["ids"]))
        return proof
    except Exception:
        raise MemoryContextError("invalid selected Memory context") from None
