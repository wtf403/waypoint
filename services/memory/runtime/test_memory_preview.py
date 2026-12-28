"""Synthetic-only tests. No memory service endpoint, user secrets, or data."""
import asyncio
from dataclasses import replace
import json
from unittest import TestCase, main

from memory_preview import (
    MAX_EXCERPT, PreviewGrant, PreviewUnavailable, SelectedPreviewProvider,
    preview_result, register_selected_preview,
)
from mcp.server.mcpserver import MCPServer

NOW = 1767225600  # fixed fictional fixture time, 2026-01-01
IDS = tuple(f"00000000-0000-4000-8000-{i:012d}" for i in range(1, 7))
GRANT = PreviewGrant("fictional-app-account", "fictional-mem0-owner", "fictional-consent", "memory.preview_selected", IDS[:5], NOW - 3, NOW + 60)


class Fixture:
    def __init__(self):
        self.account = GRANT.account
        self.grant = GRANT
        self.now = NOW
        self.calls = []
        self.records = {mid: {"id": mid, "user_id": GRANT.mem0_owner, "memory": f"Fictional note {i + 1}"} for i, mid in enumerate(IDS[:5])}
        self.on_get = lambda _: None
        self.provider = SelectedPreviewProvider(lambda: self.account, lambda: self.grant, self.get_one, clock=lambda: self.now)

    def get_one(self, mid):
        self.calls.append(mid)
        self.on_get(mid)
        return self.records.get(mid)


def envelope(result):
    return result.model_dump(mode="json", by_alias=True, exclude_none=True)


def assert_denied(test, result):
    row = envelope(result)
    test.assertEqual(row.get("structuredContent"), {"status": "unavailable", "count": 0})
    test.assertEqual(row.get("content"), [])
    test.assertNotIn("_meta", row)
    test.assertNotIn("Fictional note", json.dumps(row))


class Tests(TestCase):
    def test_selected_get_only_and_ui_envelope(self):
        f = Fixture()
        result = envelope(preview_result(IDS[:5], f.provider))
        self.assertEqual(f.calls, list(IDS[:5]))
        self.assertEqual(result["structuredContent"], {"status": "ready", "count": 5})
        self.assertEqual(result["content"], [])
        self.assertEqual(result["_meta"]["memoryPreviews"], [{"id": mid, "text": f"Fictional note {i+1}"} for i, mid in enumerate(IDS[:5])])
        public = json.dumps({k: v for k, v in result.items() if k != "_meta"})
        self.assertNotIn("Fictional note", public)
        for value in IDS:
            self.assertNotIn(value, public)

    def test_no_scope_stale_or_wrong_account(self):
        for grant, account in [(None, GRANT.account), (replace(GRANT, scope="mcp"), GRANT.account), (replace(GRANT, expires_at=NOW), GRANT.account), (replace(GRANT, issued_at=NOW+1), GRANT.account), (replace(GRANT, expires_at=NOW+400), GRANT.account), (GRANT, "other-account"), (GRANT,None)]:
            f = Fixture()
            f.grant, f.account = grant, account
            assert_denied(self, preview_result([IDS[0]], f.provider))
            self.assertEqual(f.calls, [])

    def test_no_unselected_duplicate_malformed_or_bulk(self):
        for bad in [[], IDS, [IDS[0], IDS[0]], [IDS[0], IDS[5]], ["invalid"], [42], [IDS[0].upper().replace("0", "A")], {"ids": IDS[:1]}]:
            f = Fixture()
            assert_denied(self, preview_result(bad, f.provider))
            self.assertEqual(f.calls, [])

    def test_recheck_scope_per_read_discard_partial(self):
        for change in [lambda f: setattr(f,"grant",None), lambda f: setattr(f,"account","another"), lambda f: setattr(f,"grant",replace(GRANT, selected_ids=IDS[1:5])), lambda f: setattr(f,"now",GRANT.expires_at)]:
            f = Fixture()
            f.on_get = lambda _: change(f)
            assert_denied(self, preview_result(IDS[:3], f.provider))
            self.assertEqual(f.calls, [IDS[0]])

    def test_backends_do_not_release_wrong_owner_id_missing_or_expired(self):
        invalid = [None, {"id": IDS[0], "user_id":"foreign-owner", "memory":"Fictional note cross owner"}, {"id":IDS[1], "user_id":GRANT.mem0_owner,"memory":"Fictional note wrong id"}]
        template={"id": IDS[0], "user_id": GRANT.mem0_owner, "memory":"Fictional note"}
        invalid += [dict(template, expiration_date=value) for value in ("2025-12-31", "bad date", 123, "2026-02-30")]
        invalid += [dict(template, memory=value) for value in ("", " \n", "x"*2049, "evil\u202econtrol", "\ud800", 123)]
        for row in invalid:
            f=Fixture()
            f.records[IDS[0]]=row
            assert_denied(self, preview_result([IDS[0]], f.provider))
            self.assertEqual(f.calls, [IDS[0]])

    def test_bounded_plain_text(self):
        f=Fixture(); f.records[IDS[0]]["memory"]="Ф"*350
        row=envelope(preview_result([IDS[0]], f.provider))["_meta"]["memoryPreviews"][0]
        self.assertEqual(len(row["text"]), MAX_EXCERPT)
        self.assertTrue(row["text"].endswith("…"))
        f.records[IDS[0]]["memory"]="  Plain\n\t text   "
        self.assertEqual(envelope(preview_result([IDS[0]], f.provider))["_meta"]["memoryPreviews"][0]["text"],"Plain text")

    def test_malformed_or_unavailable_transport_no_raw_data(self):
        for response in [None, [], [{"id":IDS[1],"text":"Fictional note"}], [{"id": IDS[0], "text":"x"*181}], [{"id":IDS[0],"text":"Fictional note", "raw":"private"}], [{"id":IDS[0],"text":"a\n"}]]:
            assert_denied(self, preview_result([IDS[0]], lambda _: response))
        assert_denied(self, preview_result([IDS[0]], None))
        def throw(_): raise ValueError("Fictional note backend exception")
        assert_denied(self, preview_result([IDS[0]],throw))

    def test_actual_pinned_sdk_tool_wire_and_default_off(self):
        async def run():
            f=Fixture(); s=MCPServer("fictional-memory-preview", log_level="CRITICAL")
            self.assertFalse(register_selected_preview(s))
            self.assertEqual(await s.list_tools(), [])
            self.assertTrue(register_selected_preview(s,f.provider))
            tools=await s.list_tools(); self.assertEqual(len(tools),1)
            t=tools[0]
            descriptor=t.model_dump(mode="json",by_alias=True,exclude_none=True)
            self.assertEqual(descriptor["name"],"memory.preview_selected")
            self.assertEqual(descriptor["_meta"],{"ui":{"visibility":["app"]}})
            self.assertTrue(descriptor["annotations"]["readOnlyHint"])
            self.assertEqual(set(descriptor["outputSchema"]["properties"]),{"status","count"})
            self.assertEqual(set(descriptor["inputSchema"]["properties"]),{"ids"})
            actual=await s.call_tool("memory.preview_selected",{"ids":[IDS[0]]})
            wire=envelope(actual)
            self.assertEqual(wire["_meta"]["memoryPreviews"],[{"id":IDS[0],"text":"Fictional note 1"}])
            self.assertEqual(wire["structuredContent"],{"status":"ready","count":1})
            self.assertEqual(wire["content"],[])
            self.assertEqual(f.calls,[IDS[0]])
        asyncio.run(run())


if __name__=="__main__": main()
