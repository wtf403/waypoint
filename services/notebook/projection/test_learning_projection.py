"""Synthetic source-only projection fixtures. No real provider or credentials."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import unittest

from notebook.projection import learning_projection as p

A="11111111-1111-4111-8111-111111111111"
B="22222222-2222-4222-8222-222222222222"
S="33333333-3333-4333-8333-333333333333"
URL="https://notebook.google.com/notebook/"+A
REF=lambda name:sha256(("fictional-fixture-"+name).encode()).hexdigest()
NOW=1798763400000
ISO=lambda n:datetime.fromtimestamp(n/1000,timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")


def snapshot(now=NOW):
    # Exact existing adapter response shape. All fields fictional.
    source={"id":S,"title":"Fictional private source label","mimeType":"text/plain","state":"ACTIVE",
            "createdAt":None,"originalUrl":"https://example.invalid/private-source-url"}
    return {"schemaVersion":1,"status":"ready","observedAt":ISO(now),"expiresInMs":300000,
        "notebooks":[{"id":A,"title":"Fictional Notebook course","createdAt":ISO(now-100000),"openUrl":URL,
                      "sourceCount":1,"sourceCountTruncated":True,"sources":[source]},
                     {"id":B,"title":None,"createdAt":None,"openUrl":None,"sourceCount":0,
                      "sourceCountTruncated":False,"sources":[]}]}


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.now=NOW;self.owner=REF("owner");self.client=REF("client");self.session=REF("session")
        self.share=p.CurrentNotebookShare(self.owner,self.client,REF("grant"),2,NOW+600_000,
            (p.SelectedNotebookRef(A,URL),p.SelectedNotebookRef(B,None)),REF("share"),4,NOW+600_000,verified=True,approved=True)
        self.claim=p.VerifiedOwnerSelectedRead(self.owner,REF("browser"),self.share,NOW-100,NOW+20_000,
            authenticated=True,request_bound=True,explicit_selected_read=True,explicit_learning_share=True)
        self.read=p.VerifiedNotebookMcpRead(self.owner,self.client,self.session,NOW-100,NOW+20_000,NOW+280_000,
            frozenset((p.MCP_SCOPE,p.NOTEBOOK_SCOPE)),p.MCP_AUDIENCE,p.TOOL,True,True,True)
        self.lookups=[];self.requests=0
        self.shares={(self.owner,self.client):self.share}
        def local(owner,client):
            self.lookups.append((owner,client));return self.shares.get((owner,client))
        def context():
            self.requests+=1;return self.read
        self.binding=p.NotebookLearningProjection(enabled=True,load_current_share=local,verified_request=context,clock=lambda:self.now)

    def publish(self,value=None,ctx=None):
        return self.binding.publish_selected(ctx or self.claim,value if value is not None else snapshot())

    def test_default_off_does_not_touch_suppliers_clock_or_snapshot(self):
        def forbidden(*args):raise AssertionError("disabled attempted access")
        off=p.NotebookLearningProjection(load_current_share=forbidden,verified_request=forbidden,clock=forbidden)
        self.assertEqual(off.read_selected(),p.status("disconnected"))
        self.assertEqual(off.publish_selected(None,None),p.status("disconnected"))
        incomplete=p.NotebookLearningProjection(enabled=True,load_current_share=forbidden)
        self.assertEqual(incomplete.read_selected(),p.status("disconnected"))

    def test_actual_selected_snapshot_minimal_course_fields(self):
        self.assertEqual(self.publish(),{**p.status("published"),"courseCount":2})
        out=self.binding.read_selected({})
        self.assertEqual(out["status"],"ready")
        self.assertEqual(out["expiresInMs"],280000) # bound to actual verified app grant
        self.assertEqual(out["observedAt"],ISO(NOW))
        a,b=out["courses"]
        self.assertEqual(set(a),{"id","kind","provider","title","createdAt","sourceCount","sourceCountTruncated","openUrl","thumbnailKind"})
        self.assertEqual((a["title"],a["sourceCount"],a["sourceCountTruncated"],a["openUrl"]),
                         ("Fictional Notebook course",1,True,URL))
        self.assertEqual(a["thumbnailKind"],"notebook-placeholder")
        self.assertEqual(a["kind"],"notebook")
        self.assertIsNone(b["title"]);self.assertIsNone(b["createdAt"]);self.assertIsNone(b["openUrl"])
        self.assertEqual(b["sourceCount"],0)
        # No raw source label, ID, URL, token, raw owner/provider/session/share refs
        # or actual notebook ID as the row ID. Explicitly approved link only.
        text=json.dumps(out)
        for private in ("Fictional private source label",S,"example.invalid",self.owner,self.client,self.session,self.share.provider_grant_ref,self.share.share_ref,B):
            self.assertNotIn(private,text)
        self.assertNotEqual(a["id"],A);self.assertNotEqual(b["id"],B)
        self.assertNotIn("sources",a);self.assertNotIn("progress",a)
        self.assertEqual(out,self.binding.read_selected())

    def test_app_only_private_metadata_envelope(self):
        off=p.NotebookLearningProjection()
        result=off.read_app_result({})
        self.assertEqual(result,{"content":[],"structuredContent":{"status":"disconnected","count":0},
                                 "_meta":{"notebookLearningV1":p.status("disconnected")}})
        self.assertEqual(self.publish()["status"],"published")
        private=self.binding.read_app_result({})
        self.assertEqual(private["content"],[])
        self.assertEqual(private["structuredContent"],{"status":"ready","count":2})
        self.assertEqual(private["_meta"]["notebookLearningV1"],self.binding.read_selected({}))
        self.assertNotIn("Fictional Notebook course",json.dumps(private["structuredContent"]))
        self.assertNotIn(URL,json.dumps(private["structuredContent"]))
        self.read=replace(self.read,app_only=False)
        denied=self.binding.read_app_result({})
        self.assertEqual(denied["structuredContent"],{"status":"unavailable","count":0})
        self.assertNotIn("courses",denied["_meta"]["notebookLearningV1"])

    def test_read_never_populates_missing_cache_or_invokes_provider(self):
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
        self.assertEqual(self.binding._cache,{})
        self.assertEqual(self.lookups,[(self.owner,self.client)])
        self.shares.clear()
        self.assertEqual(self.binding.read_selected(),p.status("disconnected"))
        self.assertEqual(self.binding._cache,{})

    def test_scope_client_audience_app_only_request_shape_denied_before_local_lookup(self):
        valid=self.read
        for invalid in ({"owner_ref":self.owner},replace(valid,scopes=frozenset((p.MCP_SCOPE,))),
            replace(valid,scopes=frozenset((p.MCP_SCOPE,"learning.read"))),replace(valid,app_only=False),
            replace(valid,authenticated=False),replace(valid,request_bound=False),replace(valid,transport="browser-cookie"),
            replace(valid,audience="fictional-other"),replace(valid,tool_name="learning.list"),replace(valid,expires_at_ms=NOW),
            replace(valid,grant_expires_at_ms=NOW),replace(valid,client_ref="untrusted")):
            self.read=invalid;before=len(self.lookups)
            self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
            self.assertEqual(len(self.lookups),before)
        self.read=valid
        before=len(self.lookups)
        self.assertEqual(self.binding.read_selected({"owner":self.owner}),p.status("unavailable"))
        self.assertEqual(len(self.lookups),before)
        self.publish()
        self.read=replace(valid,client_ref=REF("other-client"))
        self.assertEqual(self.binding.read_selected(),p.status("disconnected"))

    def test_publish_requires_explicit_owner_read_and_separate_share_grant(self):
        self.publish();before=len(self.lookups)
        for invalid in (replace(self.claim,explicit_selected_read=False),replace(self.claim,explicit_learning_share=False),
                        replace(self.claim,authenticated=False),replace(self.claim,request_bound=False),
                        replace(self.claim,owner_ref=REF("other-owner")),replace(self.claim,expires_at_ms=NOW),
                        replace(self.claim,current=replace(self.share,approved=False)),
                        replace(self.claim,current=replace(self.share,provider_scope="https://www.googleapis.com/auth/notebook"))):
            self.assertEqual(self.publish(ctx=invalid),p.status("unavailable"))
            self.assertEqual(len(self.lookups),before)
        self.assertEqual(self.binding.read_selected()["status"],"ready")

    def test_wrong_selected_ids_order_count_or_links_rejected(self):
        for mutate in (
            lambda q:q["notebooks"].reverse(),
            lambda q:q["notebooks"].append(deepcopy(q["notebooks"][0])),
            lambda q:q["notebooks"][0].update(id=B),
            lambda q:q["notebooks"][0].update(openUrl="https://notebook.google.com/notebook/"+B),
            lambda q:q["notebooks"][1].update(openUrl="https://notebook.google.com/notebook/"+B),
            lambda q:q["notebooks"][0].update(sourceCount=2),
            lambda q:q["notebooks"][0].update(sourceCountTruncated=1),
            lambda q:q["notebooks"][0]["sources"][0].update(sourceBody="forbidden"),
            lambda q:q["notebooks"][0].update(progress=93),
            lambda q:q.update(truncated=False)):
            self.assertEqual(self.publish()["status"],"published")
            malformed=snapshot();mutate(malformed)
            self.assertEqual(self.publish(malformed),p.status("unavailable"))
            self.assertEqual(self.binding.read_selected(),p.status("unavailable"))

    def test_candidate_list_or_error_is_never_materialized_and_no_fake_rows(self):
        self.publish()
        candidate={"schemaVersion":1,"status":"ready","notebooks":[{"id":A,"title":"Fictional list candidate","createdAt":None}],"truncated":False}
        self.assertEqual(self.publish(candidate),p.status("unavailable"))
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
        self.publish()
        self.assertEqual(self.publish({"schemaVersion":1,"status":"unavailable"}),p.status("unavailable"))
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))

    def test_empty_explicit_selected_snapshot_is_ready_not_disconnected(self):
        share=replace(self.share,selected=(),selection_revision=3)
        self.shares[(self.owner,self.client)]=share
        ctx=replace(self.claim,current=share)
        data={**snapshot(),"notebooks":[]}
        self.assertEqual(self.publish(data,ctx),{**p.status("published"),"courseCount":0})
        self.assertEqual(self.binding.read_selected()["courses"],[])
        self.assertEqual(self.binding.read_selected()["status"],"ready")

    def test_revoke_or_changed_selection_never_reuses_existing_cache(self):
        self.publish()
        self.shares.clear()
        self.assertEqual(self.binding.read_selected(),p.status("disconnected"))
        self.shares[(self.owner,self.client)]=self.share
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
        self.publish()
        changed=replace(self.share,selected=(self.share.selected[0],)) # even if old revision incorrectly retained
        self.shares[(self.owner,self.client)]=changed
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
        self.shares[(self.owner,self.client)]=self.share
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
        self.publish()
        self.shares[(self.owner,self.client)]=replace(self.share,share_revision=5)
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))

    def test_expiry_provider_observation_and_app_grant_bounds(self):
        for invalid in (snapshot(NOW+1),snapshot(NOW-300001),{**snapshot(),"expiresInMs":300001},
                        {**snapshot(),"observedAt":"2027-02-31T00:00:00.000Z"}):
            self.assertEqual(self.publish(invalid),p.status("unavailable"))
        self.publish()
        self.now=NOW+300001
        self.read=replace(self.read,issued_at_ms=self.now-1,expires_at_ms=self.now+20000,grant_expires_at_ms=self.now+120000)
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
        self.assertEqual(self.binding._cache,{})

    def test_newer_observation_not_overwritten_by_delayed_publish(self):
        self.publish(snapshot(NOW))
        self.now+=500
        latest=snapshot(self.now);latest["notebooks"][0]["title"]="New fictional title"
        self.assertEqual(self.publish(latest)["status"],"published")
        self.assertEqual(self.publish(snapshot(NOW)),p.status("unavailable"))
        self.assertEqual(self.binding.read_selected()["courses"][0]["title"],"New fictional title")

    def test_authority_or_selection_changes_mid_read_not_returned(self):
        self.publish()
        good=self.read
        calls=0
        def context():
            nonlocal calls
            calls+=1;return good if calls==1 else replace(good,session_ref=REF("new-session"))
        self.binding._request=context
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))
        self.binding._request=lambda:good
        called=0
        def change(owner,client):
            nonlocal called
            called+=1;return self.share if called==1 else None
        self.binding._load_share=change
        self.assertEqual(self.binding.read_selected(),p.status("unavailable"))

    def test_display_label_and_owner_confirmed_link_validation(self):
        for title in ("x\0y","x\u202ey","😀"*251):
            data=snapshot();data["notebooks"][0]["title"]=title
            self.assertEqual(self.publish(data),p.status("unavailable"))
        for bad in ("https://example.invalid/notebook/"+A,URL+"?token=fake",URL+"#fragment","https://user@notebook.google.com/notebook/"+A):
            share=replace(self.share,selected=(p.SelectedNotebookRef(A,bad),self.share.selected[1]))
            self.shares[(self.owner,self.client)]=share
            self.assertEqual(self.publish(ctx=replace(self.claim,current=share)),p.status("unavailable"))

    def test_other_verified_owner_gets_only_their_own_shared_projection(self):
        self.publish()
        original=self.read
        owner_b,client_b=REF("second-owner"),REF("second-client")
        share_b=replace(self.share,owner_ref=owner_b,client_ref=client_b,provider_grant_ref=REF("second-provider"),share_ref=REF("second-share"))
        self.shares[(owner_b,client_b)]=share_b
        b_claim=replace(self.claim,owner_ref=owner_b,browser_session_ref=REF("second-browser"),current=share_b)
        b_snapshot=snapshot();b_snapshot["notebooks"][0]["title"]="Other fictional owner title"
        self.assertEqual(self.publish(b_snapshot,b_claim)["status"],"published")
        first=self.binding.read_selected()["courses"][0]
        self.read=replace(original,owner_ref=owner_b,client_ref=client_b,session_ref=REF("second-session"))
        second=self.binding.read_selected()["courses"][0]
        self.assertEqual(first["title"],"Fictional Notebook course")
        self.assertEqual(second["title"],"Other fictional owner title")
        self.assertNotEqual(first["id"],second["id"])
        self.read=replace(original,owner_ref=owner_b) # mismatched client
        self.assertEqual(self.binding.read_selected(),p.status("disconnected"))

    def test_actual_private_node_producer_envelope_consumer_if_provided(self):
        path=os.environ.get("WAYPOINT_NOTEBOOK_MATERIALIZED_FIXTURE")
        if path is None:self.skipTest("run explicit fictional Node producer fixture first")
        value=json.loads(Path(path).read_text())
        self.assertTrue(all("sources" not in row for row in value["courses"]))
        self.assertNotIn("Fictional private source label",json.dumps(value))
        self.assertEqual(self.binding.publish_materialized(self.claim,value)["status"],"published")
        wire=self.binding.read_selected();self.assertEqual(wire["status"],"ready")
        self.assertEqual(wire["courses"][0]["title"],"Fictional Notebook course")
        self.assertEqual(wire["courses"][0]["sourceCount"],1)
        for invalid in ({**value,"selectionDigest":REF("bad-selection")},{**value,"ownerRef":REF("foreign-owner")},
                        {**value,"shareRevision":999},{**value,"expiresAtMs":NOW+300001},
                        {**value,"courses":[{**value['courses'][0],"sources":[]},value['courses'][1]]},
                        {**value,"courses":[{**value['courses'][0],"id":REF("fake-row")},value['courses'][1]]},
                        {**value,"courses":[{**value['courses'][0],"openUrl":"https://example.invalid/"},value['courses'][1]]}):
            self.assertEqual(self.binding.publish_materialized(self.claim,value)["status"],"published")
            self.assertEqual(self.binding.publish_materialized(self.claim,invalid),p.status("unavailable"))
            self.assertEqual(self.binding.read_selected(),p.status("unavailable"))

    def test_actual_node_adapter_fixture_reduction_if_provided(self):
        path=os.environ.get("WAYPOINT_NOTEBOOK_FIXTURE")
        if path is None:self.skipTest("run explicit synthetic Node adapter fixture first")
        emitted=json.loads(Path(path).read_text())
        self.assertEqual(self.publish(emitted)["status"],"published")
        out=self.binding.read_selected()
        self.assertEqual(out["status"],"ready")
        self.assertEqual(out["courses"][0]["title"],"Fictional Notebook course")
        self.assertEqual(out["courses"][0]["sourceCount"],1)
        self.assertTrue(out["courses"][0]["sourceCountTruncated"])
        self.assertNotIn("Fictional private source label",json.dumps(out))

if __name__=="__main__":unittest.main()
