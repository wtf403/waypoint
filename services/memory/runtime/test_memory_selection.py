"""Fictional selected-memory route tests; no network socket or actual records."""
from dataclasses import replace
import asyncio, base64, hashlib, hmac, json, time
from unittest import TestCase, main
import httpx2
from memory_selection import (
    METADATA, PREVIEW, OwnerSelection, VerifiedMemoryRequest, ProviderSelectedMemoryRoute,
    DedicatedMemoryReadRoutes, WaypointMemoryBinding,
)
from memory_context import DOMAIN, HEADER, verify_memory_context, MemoryContextError
from memory_preview import PreviewUnavailable
from server import build
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

NOW=1767225600
ACCOUNT='a'*64; SESSION='b'*64; CONSENT='c'*64
IDS=tuple(f"00000000-0000-4000-8000-{i:012d}" for i in range(1,7))
TOKEN=b'fictional_internal_only_'+b'x'*43
KEY=b'fictional_memory_context_only_'+b'y'*43
URL='http://127.0.0.1:31121/life-os/mcp'
GENERAL={"life_os.open","life_os.read","memory.metadata_list","waypoint.progress","waypoint.widget_stats"}

def result_object(value):
    return value.model_dump(mode="json",by_alias=True,exclude_none=True)

def assert_denied(test,value):
    d=result_object(value)
    test.assertEqual(d["content"],[])
    test.assertEqual(d["structuredContent"],{"status":"unavailable","count":0})
    test.assertNotIn("_meta",d)

class Fixture:
    def __init__(self,now=NOW,preview=False):
        self.now=now
        scopes=frozenset((METADATA,PREVIEW)) if preview else frozenset((METADATA,))
        self.grant=OwnerSelection(ACCOUNT,SESSION,CONSENT,"fictional-mem0-owner",IDS[:2],scopes,now-3,now+60)
        self.request=self.proof(METADATA)
        self.reads=[]
        self.on_read=lambda _:None
        self.records={i:{"id":i,"user_id":"fictional-mem0-owner","memory":f"Fictional note {n+1}"} for n,i in enumerate(IDS[:2])}
        self.provider=ProviderSelectedMemoryRoute(lambda proof:self.grant,self.get_one,clock=lambda:self.now)
        self.routes=DedicatedMemoryReadRoutes(self.provider.metadata,
            self.provider.preview if preview else None,self.provider.can_preview if preview else None)
        self.binding=WaypointMemoryBinding(self.routes,lambda:self.request,clock=lambda:self.now)
    def proof(self,scope):
        return VerifiedMemoryRequest(ACCOUNT,SESSION,CONSENT,scope,self.now-1,self.now+15)
    def get_one(self,id):
        self.reads.append(id)
        self.on_read(id)
        return self.records.get(id)

def signed_context(message,scope,now,*,key=KEY,change=None):
    body=json.dumps(message,separators=(",",":")).encode()
    data={"schemaVersion":1,"kind":"waypoint-memory-selected-read","accountRef":ACCOUNT,
          "sessionRef":SESSION,"consentRef":CONSENT,"scope":scope,
          "issuedAt":now-1,"expiresAt":now+20,"bodySha256":hashlib.sha256(body).hexdigest()}
    if change:change(data)
    encoded=base64.urlsafe_b64encode(json.dumps(data,separators=(",",":")).encode()).rstrip(b"=")
    signature=hmac.new(key,DOMAIN+encoded,hashlib.sha256).hexdigest().encode()
    return body,encoded+b"."+signature

def req(name,args=None,id=4):
    return {"jsonrpc":"2.0","id":id,"method":"tools/call","params":{"name":name,"arguments":args or {}}}

class UnitTests(TestCase):
    def test_metadata_projects_only_approved_selection_no_reads(self):
        f=Fixture()
        self.assertEqual(f.binding.metadata(),{"state":"ready","schemaVersion":1,"items":[{"id":i} for i in IDS[:2]]})
        self.assertEqual(f.reads,[])
        self.assertFalse(f.binding.can_preview())
        f.request=f.proof(PREVIEW)
        assert_denied(self,f.binding.read_preview(IDS[:2]))
        self.assertEqual(f.reads,[])

    def test_no_approved_selection_or_foreign_or_expired_grant(self):
        for change in (lambda f: setattr(f,"grant",None),
                       lambda f:setattr(f,"grant",replace(f.grant,account_ref="other")),
                       lambda f:setattr(f,"grant",replace(f.grant,session_ref="other")),
                       lambda f:setattr(f,"grant",replace(f.grant,consent_ref="other")),
                       lambda f:setattr(f,"grant",replace(f.grant,selected_ids=IDS)),
                       lambda f:setattr(f,"grant",replace(f.grant,selected_ids=())),
                       lambda f:setattr(f,"grant",replace(f.grant,selected_ids=(IDS[0],IDS[0]))),
                       lambda f:setattr(f,"grant",replace(f.grant,expires_at=NOW)),
                       lambda f:setattr(f,"grant",replace(f.grant,issued_at=NOW)),
                       lambda f:setattr(f,"grant",replace(f.grant,expires_at=NOW+1)),
                       lambda f:setattr(f,"grant",replace(f.grant,scopes=frozenset(("broad",)))),
                       lambda f:setattr(f,"request",None),
                       lambda f:setattr(f,"request",replace(f.request,scope=PREVIEW)),
                       lambda f:setattr(f,"request",replace(f.request,expires_at=NOW))):
            f=Fixture();change(f)
            self.assertEqual(f.binding.metadata(),{"state":"unavailable"})
            self.assertEqual(f.reads,[])

    def test_no_preview_with_only_metadata_scope_or_callback_off(self):
        f=Fixture(preview=True);f.grant=replace(f.grant,scopes=frozenset((METADATA,)))
        f.request=f.proof(PREVIEW)
        self.assertFalse(f.binding.can_preview())
        assert_denied(self,f.binding.read_preview(IDS[:2]))
        self.assertEqual(f.reads,[])

    def test_exact_selected_order_only_and_ui_only_envelope(self):
        f=Fixture(preview=True);f.request=f.proof(PREVIEW)
        for bad in ((),IDS[:1],IDS[:3],IDS[::-1],IDS[:2][::-1],(IDS[0],IDS[0]),(IDS[0],"invalid")):
            assert_denied(self,f.binding.read_preview(bad))
        self.assertEqual(f.reads,[])
        out=result_object(f.binding.read_preview(IDS[:2]))
        self.assertEqual(f.reads,list(IDS[:2]))
        self.assertEqual(out["content"],[])
        self.assertEqual(out["structuredContent"],{"status":"ready","count":2})
        self.assertEqual(out["_meta"]["memoryPreviews"],[
            {"id":mid,"text":f"Fictional note {i+1}"} for i,mid in enumerate(IDS[:2])])
        self.assertNotIn("Fictional note",json.dumps({k:v for k,v in out.items() if k!="_meta"}))

    def test_revocation_and_session_swaps_discard_any_partial_preview(self):
        for change in (lambda f:setattr(f,"grant",None),
                       lambda f:setattr(f,"grant",replace(f.grant,session_ref="other")),
                       lambda f:setattr(f,"grant",replace(f.grant,selected_ids=IDS[1:3])),
                       lambda f:setattr(f,"now",f.grant.expires_at)):
            f=Fixture(preview=True);f.request=f.proof(PREVIEW)
            f.on_read=lambda _:change(f)
            assert_denied(self,f.binding.read_preview(IDS[:2]))
            self.assertEqual(f.reads,[IDS[0]])

    def test_provider_owner_mismatch_or_malformed_metadata_denied(self):
        f=Fixture(preview=True);f.request=f.proof(PREVIEW)
        f.records[IDS[0]]["user_id"]="foreign-owner"
        assert_denied(self,f.binding.read_preview(IDS[:2]))
        self.assertEqual(f.reads,[IDS[0]])
        f.request=f.proof(METADATA)
        for result in (None,{"state":"ready","schemaVersion":1,"items":[{"id":IDS[0],"text":"fiction"}]},
                       {"state":"ready","schemaVersion":True,"items":[{"id":IDS[0]}]},
                       {"state":"ready","schemaVersion":1,"items":[]},
                       {"state":"ready","schemaVersion":1,"items":[{"id":i} for i in IDS]}):
            b=WaypointMemoryBinding(DedicatedMemoryReadRoutes(lambda _:result),lambda:f.request,clock=lambda:f.now)
            self.assertEqual(b.metadata(),{"state":"unavailable"})

    def test_signed_context_only_exact_known_action_body_and_scope(self):
        m=req("memory.metadata_list")
        body,header=signed_context(m,METADATA,NOW)
        self.assertEqual(verify_memory_context(header,KEY,body,clock=lambda:NOW).scope,METADATA)
        bad=[
            (header,b"wrong-key"*5,body),
            (header,KEY,body+b" "),
            (signed_context(req("memory.preview_selected",{"ids":list(IDS[:2])}),METADATA,NOW)[1],KEY,
                signed_context(req("memory.preview_selected",{"ids":list(IDS[:2])}),METADATA,NOW)[0]),
        ]
        for m,s,c in [(req("memory.metadata_list",{"owner":"other"}),METADATA,None),
                      (req("memory.preview_selected",{"ids":list(IDS)}),PREVIEW,None),
                      (req("memory.preview_selected",{"ids":list(IDS[:2]),"owner":"other"}),PREVIEW,None),
                      (req("waypoint.habit_complete"),METADATA,None),
                      (req("memory.metadata_list"),METADATA,lambda d:d.update(expiresAt=NOW)),
                      (req("memory.metadata_list"),METADATA,lambda d:d.update(expiresAt=NOW+60)),
                      (req("memory.metadata_list"),METADATA,lambda d:d.update(scope="repo"))]:
            b,h=signed_context(m,s,NOW,change=c);bad.append((h,KEY,b))
        for h,k,b in bad:
            with self.assertRaises(MemoryContextError):
                verify_memory_context(h,k,b,clock=lambda:NOW)


class RuntimeTests(TestCase):
    def test_optional_composition_requires_separate_key(self):
        f=Fixture()
        with self.assertRaises(ValueError):build(TOKEN,memory_routes=f.routes)
        with self.assertRaises(ValueError):build(TOKEN,memory_context_key=KEY)
        with self.assertRaises(ValueError):build(TOKEN,memory_routes=f.routes,memory_context_key=TOKEN)

    def test_actual_sdk_default_and_configured_signed_metadata_preview(self):
        async def run():
            now=int(time.time()); f=Fixture(now,preview=True)
            app=build(TOKEN,memory_routes=f.routes,memory_context_key=KEY)
            inner=app.app
            headers={"Authorization":"Bearer "+TOKEN.decode(),"Accept":"application/json, text/event-stream","Content-Type":"application/json","MCP-Protocol-Version":"2025-06-18"}
            async with inner.router.lifespan_context(inner):
                async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),headers=headers,trust_env=False) as client:
                    async def send(m,scope=None,*,extra=(),key=KEY):
                        if scope is None:body=json.dumps(m,separators=(",",":")).encode();h=[]
                        else:body,sig=signed_context(m,scope,now,key=key);h=[(HEADER,sig)]
                        return await client.post(URL,content=body,headers=[*h,*extra])
                    # SDK initialize handshake, ordinary bearer still cannot read
                    # selected IDs or advertise the preview capability.
                    async with streamable_http_client(URL,http_client=client) as (rx,tx):
                        async with ClientSession(rx,tx) as s:
                            await s.initialize()
                            self.assertEqual({x.name for x in (await s.list_tools()).tools},GENERAL)
                            x=await s.call_tool("memory.metadata_list",{})
                            self.assertEqual(x.structured_content,{"state":"unavailable"})
                            self.assertEqual(f.reads,[])
                    # Local in-process exact-body signed calls only, no real host.
                    listing={"jsonrpc":"2.0","id":8,"method":"tools/list","params":{}}
                    r=await send(listing,METADATA); self.assertEqual(r.status_code,200)
                    self.assertEqual({t["name"] for t in r.json()["result"]["tools"]},GENERAL)
                    r=await send(req("memory.metadata_list"),METADATA);self.assertEqual(r.status_code,200)
                    result=r.json()["result"]
                    self.assertEqual(result["content"],[])
                    self.assertEqual(result["structuredContent"],{"state":"ready","schemaVersion":1,"items":[{"id":i} for i in IDS[:2]]})
                    self.assertEqual(f.reads,[])
                    r=await send(listing,PREVIEW); self.assertEqual(r.status_code,200)
                    self.assertEqual({t["name"] for t in r.json()["result"]["tools"]},GENERAL|{"memory.preview_selected"})
                    # Extra foreign IDs denied; no point read.
                    r=await send(req("memory.preview_selected",{"ids":[IDS[0]]}),PREVIEW)
                    self.assertEqual(r.status_code,200)
                    self.assertEqual(r.json()["result"]["structuredContent"],{"status":"unavailable","count":0})
                    self.assertEqual(f.reads,[])
                    r=await send(req("memory.preview_selected",{"ids":list(IDS[:2])}),PREVIEW)
                    self.assertEqual(r.status_code,200)
                    result=r.json()["result"]
                    self.assertEqual(result["content"],[])
                    self.assertEqual(result["structuredContent"],{"status":"ready","count":2})
                    self.assertEqual(result["_meta"]["memoryPreviews"][0]["text"],"Fictional note 1")
                    self.assertEqual(f.reads,list(IDS[:2]))
                    # No context bleed to another ordinary request after signed one.
                    r=await send(req("memory.metadata_list"))
                    self.assertEqual(r.json()["result"]["structuredContent"],{"state":"unavailable"})
                    # Revocation hides preview, rejects signed preview; no reads.
                    f.grant=replace(f.grant,scopes=frozenset((METADATA,)))
                    r=await send(listing,PREVIEW)
                    self.assertEqual({t["name"] for t in r.json()["result"]["tools"]},GENERAL)
                    r=await send(req("memory.preview_selected",{"ids":list(IDS[:2])}),PREVIEW)
                    self.assertEqual(r.json()["result"]["structuredContent"],{"status":"unavailable","count":0})
                    self.assertEqual(f.reads,list(IDS[:2]))
                    # Wrong signature and cross-scope/header combination rejected.
                    self.assertEqual((await send(req("memory.metadata_list"),METADATA,key=b"wrong"*10)).status_code,401)
                    self.assertEqual((await send(req("memory.metadata_list"),METADATA,extra=[(b"x-waypoint-progress-write",b"1")])).status_code,403)
                    rb,rh=signed_context(req("memory.metadata_list"),METADATA,now)
                    self.assertEqual((await client.post(URL,content=rb,headers=[(HEADER,rh),(HEADER,rh)])).status_code,403)
            # Dedicated metadata-only installation may be enabled without even
            # supplying a provider point read or preview route.
            meta_only=Fixture(now,preview=False)
            metadata_app=build(TOKEN,memory_routes=meta_only.routes,memory_context_key=KEY)
            inner=metadata_app.app
            async with inner.router.lifespan_context(inner):
                async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=metadata_app),headers=headers,trust_env=False) as c:
                    b,h=signed_context(req("memory.metadata_list"),METADATA,now)
                    r=await c.post(URL,content=b,headers=[(HEADER,h)])
                    self.assertEqual(r.json()["result"]["structuredContent"]["state"],"ready")
                    b,h=signed_context(listing,PREVIEW,now)
                    r=await c.post(URL,content=b,headers=[(HEADER,h)])
                    self.assertEqual({t["name"] for t in r.json()["result"]["tools"]},GENERAL)
                    self.assertEqual(meta_only.reads,[])
            disabled=build(TOKEN)
            inner=disabled.app
            async with inner.router.lifespan_context(inner):
                async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=disabled),headers=headers,trust_env=False) as c:
                    b,h=signed_context(req("memory.metadata_list"),METADATA,now)
                    self.assertEqual((await c.post(URL,content=b,headers=[(HEADER,h)])).status_code,403)
        asyncio.run(run())
if __name__=="__main__":main()
