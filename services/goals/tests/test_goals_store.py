"""Fictional fixtures only. Run as unprivileged user in a scratch directory."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from goals.runtime import goals_store as g


class GoalsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="waypoint-goals-fixture-")
        self.dir = Path(self.temp.name).resolve()
        self.addCleanup(self.temp.cleanup)
        self.path = self.dir / "goals.sqlite"
        # 2027-01-01 00:30 UTC, fixed fictional clock.
        self.now = 1798763400
        self.store = g.GoalsStore(self.path, time_zone="UTC", clock=lambda: self.now)
        self.counter = 0
        self.read = self.context("mcp-bearer", (g.READ,))
        self.browser = self.context("owner-browser", (g.READ, g.WRITE))
        self.confirm = self.context("owner-confirmation", (g.READ, g.WRITE))

    def context(self, transport, scopes, owner="fictional_owner_A", session="fictional_session_A"):
        return g.VerifiedGoalsContext(owner, session, frozenset(scopes), g.AUDIENCE,
                                      self.now + 1800, transport, True, True, True)

    def rid(self):
        self.counter += 1
        return f"fictional_request_{self.counter:06d}"

    def apply(self, action, payload, request=None, browser=None, confirmation=None, store=None):
        request = request or self.rid()
        store = store or self.store
        p = store.prepare(browser or self.browser, action, payload, request)
        self.assertEqual(p["status"], "confirmation_required")
        self.assertGreater(p["expiresInMs"], 0)
        r = store.commit(confirmation or self.confirm, action, payload, request, p["confirmation"])
        self.assertEqual(r["status"], "committed")
        return r["receipt"]

    def new_goal(self, title="Fictional goal"):
        return self.apply("create_goal", {"title": title, "targetDate": "2027-02-01"})

    def add(self, gid, version=0, title="Fictional step"):
        return self.apply("add_milestone", {"goalId": gid, "expectedVersion": version,
                          "title": title, "completionCriterion": "Check the fictional result", "dueDate": None})

    def rows(self, table):
        # Only the isolated fictional database, never production storage.
        with sqlite3.connect(self.path) as db:
            return db.execute("SELECT * FROM " + table).fetchall()

    def assert_error(self, code, f, *args):
        with self.assertRaisesRegex(g.GoalsError, "^" + code + "$"):
            f(*args)

    def test_default_disconnected_and_exact_empty_goals_contract(self):
        self.assertEqual(g.GoalsReader(store=self.store).read(None), {"status": "disconnected", "view": "goals"})
        self.assertEqual(g.GoalsReader(enabled=True).read(self.read), {"status": "disconnected", "view": "goals"})
        value = g.GoalsReader(enabled=True, store=self.store).read(self.read)
        self.assertEqual(value, {"status": "ready", "schemaVersion": 2, "view": "goals", "day": "2027-01-01",
                                 "timeZone": "UTC", "data": {"items": [], "truncated": False}})

    def test_goal_and_milestone_writes_have_one_aggregate_version(self):
        goal = self.new_goal()
        gid = goal["goalId"]
        self.assertEqual(goal["version"], 0)
        self.assertEqual(self.store.edit_version(self.browser, gid), {"goalId": gid, "version": 0})
        step = self.add(gid)
        mid = step["milestoneId"]
        self.assertEqual(step["version"], 1)
        second = self.add(gid, 1, "Another fictional step")
        p = self.store.read(self.read)["data"]["items"][0]["milestones"]
        self.assertEqual((p["done"], p["total"], p["percent"], p["nextId"], p["canComplete"]), (0, 2, 0, mid, False))
        self.apply("set_milestone_done", {"goalId": gid, "milestoneId": mid, "expectedVersion": 2, "done": True})
        p = self.store.read(self.read)["data"]["items"][0]["milestones"]
        self.assertEqual((p["done"], p["total"], p["percent"], p["nextId"]), (1, 2, 50, second["milestoneId"]))
        self.apply("update_milestone", {"goalId": gid, "milestoneId": mid, "expectedVersion": 3,
                   "title": "Revised fictional step", "completionCriterion": "Fixture criterion", "dueDate": "2027-02-03"})
        self.apply("set_milestone_done", {"goalId": gid, "milestoneId": mid, "expectedVersion": 4, "done": False})
        self.apply("update_goal", {"goalId": gid, "expectedVersion": 5, "title": "Revised fictional goal", "targetDate": None})
        result = self.store.read(self.read)["data"]["items"][0]
        self.assertEqual(result["title"], "Revised fictional goal")
        self.assertIsNone(result["targetDate"])
        self.assertEqual(result["milestones"]["nextId"], mid)
        self.assertEqual(result["milestones"]["items"][0]["dueDate"], "2027-02-03")
        self.assertEqual(set(result), {"id", "title", "status", "targetDate", "milestones"})
        self.assertEqual(self.store.edit_version(self.browser, gid)["version"], 6)

    def test_scope_audience_and_explicit_authority_fail_closed(self):
        for invalid in ({"owner_ref": self.read.owner_ref}, replace(self.read, scopes=frozenset()),
                        replace(self.read, scopes=frozenset((g.READ, "foreign.scope"))),
                        replace(self.read, authenticated=False), replace(self.read, request_bound=False),
                        replace(self.read, audience="other-audience"), replace(self.read, expires_at=self.now),
                        replace(self.read, transport="cookie-only")):
            self.assert_error("unauthorized", self.store.read, invalid)
        payload = {"title": "Fixture", "targetDate": None}
        rid = self.rid()
        for invalid in (self.read, replace(self.browser, explicit_user_action=False),
                        replace(self.browser, scopes=frozenset((g.READ,))),
                        replace(self.browser, transport="mcp-bearer"), self.confirm):
            self.assert_error("unauthorized", self.store.prepare, invalid, "create_goal", payload, rid)
        node = self.store.prepare(self.browser, "create_goal", payload, rid)
        for invalid in (self.browser, self.read, replace(self.confirm, explicit_user_action=False),
                        replace(self.confirm, request_bound=False)):
            self.assert_error("unauthorized", self.store.commit, invalid, "create_goal", payload, rid, node["confirmation"])
        self.assertEqual(len(self.rows("goals")), 0)

    def test_prepare_has_no_data_mutation_and_receipts_are_minimal(self):
        data = {"title": "A fictional owner title", "targetDate": None}
        rid = self.rid()
        proposal = self.store.prepare(self.browser, "create_goal", data, rid)
        self.assertEqual(len(self.rows("goals")), 0)
        serialized = json.dumps(self.rows("intents"))
        self.assertNotIn(data["title"], serialized)
        self.assertNotIn(proposal["confirmation"], serialized)
        r = self.store.commit(self.confirm, "create_goal", data, rid, proposal["confirmation"])
        self.assertEqual(len(self.rows("intents")), 0)
        self.assertNotIn(data["title"], json.dumps(self.rows("receipts")))
        self.assertNotIn(proposal["confirmation"], json.dumps(self.rows("receipts")))
        self.assertEqual(set(r["receipt"]), {"action", "goalId", "milestoneId", "version"})

    def test_idempotent_replay_and_request_collision(self):
        payload = {"title": "Fictional replay", "targetDate": None}
        rid = self.rid()
        p = self.store.prepare(self.browser, "create_goal", payload, rid)
        a = self.store.commit(self.confirm, "create_goal", payload, rid, p["confirmation"])
        b = self.store.commit(self.confirm, "create_goal", payload, rid, p["confirmation"])
        self.assertEqual(b, {"status": "already_committed", "receipt": a["receipt"]})
        self.assertEqual(self.store.prepare(self.browser, "create_goal", payload, rid), b)
        self.assert_error("request_conflict", self.store.commit, self.confirm, "create_goal",
                          {**payload, "title": "Changed fixture"}, rid, p["confirmation"])
        self.assert_error("request_conflict", self.store.commit, replace(self.confirm, session_ref="fictional_session_C"),
                          "create_goal", payload, rid, p["confirmation"])
        self.assertEqual(len(self.rows("goals")), 1)
        reopened = g.GoalsStore(self.path, time_zone="UTC", clock=lambda: self.now)
        self.assertEqual(reopened.commit(self.confirm, "create_goal", payload, rid, p["confirmation"]), b)

    def test_racing_updates_use_cas_and_rollback(self):
        gid = self.new_goal()["goalId"]
        a = {"goalId": gid, "expectedVersion": 0, "title": "Fixture revision A", "targetDate": None}
        b = {**a, "title": "Fixture revision B"}
        r1, r2 = self.rid(), self.rid()
        p1 = self.store.prepare(self.browser, "update_goal", a, r1)
        p2 = self.store.prepare(self.browser, "update_goal", b, r2)
        other = g.GoalsStore(self.path, time_zone="UTC", clock=lambda: self.now)
        def commit(arguments):
            store, data, request, proposal = arguments
            try:
                return store.commit(self.confirm, "update_goal", data, request, proposal["confirmation"])["status"]
            except g.GoalsError as error:
                return str(error)
        with ThreadPoolExecutor(max_workers=2) as pool:
            values = list(pool.map(commit, [(self.store,a,r1,p1), (other,b,r2,p2)]))
        self.assertCountEqual(values, ["committed", "version_conflict"])
        self.assertEqual(self.store.edit_version(self.browser, gid)["version"], 1)
        self.assertEqual(len(self.rows("receipts")), 2)

    def test_nonce_replacement_expiry_and_exact_action(self):
        payload = {"title": "Fixture", "targetDate": None}
        rid = self.rid()
        first = self.store.prepare(self.browser, "create_goal", payload, rid)
        second = self.store.prepare(self.browser, "create_goal", payload, rid)
        self.assert_error("invalid_intent", self.store.commit, self.confirm, "create_goal", payload, rid, first["confirmation"])
        self.assert_error("invalid_intent", self.store.commit, self.confirm, "create_goal", {**payload, "targetDate": "2027-03-03"}, rid, second["confirmation"])
        self.now += g.INTENT_TTL + 1
        self.assert_error("invalid_intent", self.store.commit, self.confirm, "create_goal", payload, rid, second["confirmation"])
        self.assertEqual(len(self.rows("goals")), 0)

    def test_cross_owner_and_cross_goal_isolation(self):
        a = self.new_goal()["goalId"]
        mid = self.add(a)["milestoneId"]
        b = self.new_goal("Fixture B")["goalId"]
        outsider = self.context("owner-browser", (g.READ, g.WRITE), "fictional_owner_B")
        outside_confirm = replace(outsider, transport="owner-confirmation")
        outside_read = replace(outsider, transport="mcp-bearer", scopes=frozenset((g.READ,)))
        self.assertEqual(self.store.read(outside_read)["data"]["items"], [])
        self.assert_error("not_found", self.store.edit_version, outsider, a)
        p = {"goalId": a, "expectedVersion": 1, "title": "Cross owner", "targetDate": None}
        self.assert_error("not_found", self.store.prepare, outsider, "update_goal", p, self.rid())
        payload = {"goalId": b, "milestoneId": mid, "expectedVersion": 0, "done": True}
        self.assert_error("not_found", self.store.prepare, self.browser, "set_milestone_done", payload, self.rid())
        own = self.apply("create_goal", {"title": "Outside fictional owner", "targetDate": None},
                         browser=outsider, confirmation=outside_confirm)
        self.assertEqual(self.store.read(outside_read)["data"]["items"][0]["id"], own["goalId"])
        self.assertEqual(len(self.store.read(self.read)["data"]["items"]), 2)

    def test_input_bounds_and_unknown_actions(self):
        for title in ("", "\n", "x\u0000y", "x\u202ey", "😀"*81, "x"*161):
            self.assert_error("invalid_input", self.store.prepare, self.browser, "create_goal",
                              {"title": title, "targetDate": None}, self.rid())
        for day in ("2027-02-29", "2027-02-31", "2027-2-01", 20270201, "0000-01-01"):
            self.assert_error("invalid_input", self.store.prepare, self.browser, "create_goal",
                              {"title": "Fixture", "targetDate": day}, self.rid())
        for extra in ({"owner": "someone"}, {"version": 0}, {"url": "https://example.invalid/"}):
            self.assert_error("invalid_input", self.store.prepare, self.browser, "create_goal",
                              {"title": "Fixture", "targetDate": None, **extra}, self.rid())
        self.assert_error("invalid_input", self.store.prepare, self.browser, "delete_goal", {}, self.rid())
        self.assertEqual(len(self.rows("goals")), 0)

    def test_exact_page_next_progress_and_goal_truncation(self):
        with sqlite3.connect(self.path) as db:
            for goal in range(1, 32):
                db.execute("INSERT INTO goals VALUES(?,?,?,?,?)", (self.read.owner_ref, goal, f"Fictional {goal}", None, 0))
            for i in range(1, 32):
                db.execute("INSERT INTO milestones VALUES(?,?,?,?,?,?,?,?)",
                           (self.read.owner_ref, 1, i, i, f"Fixture {i}", "Fixture criterion", None, int(i <= 30)))
        data = self.store.read(self.read)["data"]
        self.assertTrue(data["truncated"])
        self.assertEqual(len(data["items"]), 30)
        p = data["items"][0]["milestones"]
        self.assertEqual((p["total"], p["done"], p["percent"], p["nextId"], len(p["items"])), (31, 30, 96, 31, 30))
        self.assertEqual(p["items"][0]["id"], 31)
        self.assertFalse(p["items"][0]["done"])

    def test_wire_size_bound_preserves_complete_goal_rows(self):
        with sqlite3.connect(self.path) as db:
            for goal in range(1, 31):
                db.execute("INSERT INTO goals VALUES(?,?,?,?,?)", (self.read.owner_ref, goal, "一"*160, None, 0))
                for i in range(1, 31):
                    db.execute("INSERT INTO milestones VALUES(?,?,?,?,?,?,?,0)",
                               (self.read.owner_ref, goal, i, i, "二"*120, "三"*160, None))
        v = self.store.read(self.read)
        self.assertTrue(v["data"]["truncated"])
        self.assertLess(len(v["data"]["items"]), 30)
        self.assertGreater(len(v["data"]["items"]), 0)
        self.assertLessEqual(len(json.dumps(v, ensure_ascii=True, separators=(",", ":"))), g.MAX_READ_BYTES)
        self.assertTrue(all(len(r["milestones"]["items"]) == 30 for r in v["data"]["items"]))

    def test_limits_do_not_drop_idempotency_history(self):
        with patch.object(g, "MAX_GOALS", 1):
            self.new_goal()
            self.assert_error("limit", self.store.prepare, self.browser, "create_goal",
                              {"title": "Second fixture", "targetDate": None}, self.rid())
        with patch.object(g, "MAX_RECEIPTS", 1):
            self.assert_error("limit", self.store.prepare, self.browser, "create_goal",
                              {"title": "Third fixture", "targetDate": None}, self.rid())
            self.assertEqual(len(self.rows("receipts")), 1)
        with patch.object(g, "MAX_INTENTS", 1):
            payload = {"title": "Pending fixture", "targetDate": None}
            self.store.prepare(self.browser, "create_goal", payload, self.rid())
            self.assert_error("limit", self.store.prepare, self.browser, "create_goal", payload, self.rid())

    def test_storage_path_modes_identity_and_unrelated_db_guard(self):
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        linked = self.dir / "linked.sqlite"
        linked.symlink_to(self.path)
        with self.assertRaises(g.GoalsError):
            g.GoalsStore(linked, time_zone="UTC")
        hard = self.dir / "hard.sqlite"
        os.link(self.path, hard)
        with self.assertRaises(g.GoalsError):
            self.store.read(self.read)
        hard.unlink()
        self.path.chmod(0o644)
        with self.assertRaises(g.GoalsError):
            self.store.read(self.read)
        self.path.chmod(0o600)
        unrelated = self.dir / "unrelated.sqlite"
        fd = os.open(unrelated, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        with sqlite3.connect(unrelated) as db:
            db.execute("CREATE TABLE unrelated_fixture (n INTEGER)")
        before = unrelated.read_bytes()
        with self.assertRaises(g.GoalsError):
            g.GoalsStore(unrelated, time_zone="UTC")
        self.assertEqual(unrelated.read_bytes(), before)
        old = self.dir / "prior.sqlite"
        self.path.rename(old)
        shutil.copyfile(old, self.path)
        self.path.chmod(0o600)
        with self.assertRaises(g.GoalsError):
            self.store.read(self.read)

    def test_inconsistent_rows_and_triggers_fail_closed(self):
        gid = self.new_goal()["goalId"]
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE goals SET target_date='2027-02-31' WHERE id=?", (gid,))
        self.assertEqual(g.GoalsReader(enabled=True, store=self.store).read(self.read),
                         {"status": "unavailable", "view": "goals"})
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TRIGGER forbidden_fixture AFTER INSERT ON goals BEGIN SELECT 1; END")
        self.assertEqual(g.GoalsReader(enabled=True, store=self.store).read(self.read),
                         {"status": "unavailable", "view": "goals"})

    def test_day_is_explicit_server_timezone(self):
        # Use a synthetic near-midnight instant and compare independently.
        self.now = 1798761600 - 3600
        other = g.GoalsStore(self.path, time_zone="Europe/Moscow", clock=lambda: self.now)
        fresh = self.context("mcp-bearer", (g.READ,))
        self.assertNotEqual(self.store.read(fresh)["day"], other.read(fresh)["day"])
        self.assertEqual(other.read(fresh)["timeZone"], "Europe/Moscow")


    def test_life_area_review_and_goal_plan_owner_bound(self):
        ratings={area:(7 if area=="health" else None) for area in g.LIFE_AREAS}
        self.assertEqual(g.GoalsReader().read_life_areas(None),
            {"schemaVersion":1,"kind":"waypoint.goals.life-areas","status":"disconnected"})
        self.assertIsNone(self.store.read_life_areas(self.read)["review"])
        goal=self.new_goal()
        plan=self.apply("set_goal_plan",{"goalId":goal["goalId"],"expectedVersion":0,
                                         "areaId":"learning","horizon":"multi-year"})
        self.assertEqual(plan["version"],1)
        review=self.apply("record_life_review",{"reviewDate":"2027-01-01","ratings":ratings})
        self.assertEqual(set(review),{"action","reviewId","reviewDate"})
        projection=self.store.read_life_areas(self.read)
        self.assertEqual(projection["review"],{"date":"2027-01-01","ratings":ratings})
        self.assertEqual(projection["plans"],[{"goalId":goal["goalId"],"areaId":"learning","horizon":"multi-year"}])
        other=self.context("mcp-bearer",(g.READ,),owner="fictional_owner_B")
        self.assertEqual(self.store.read_life_areas(other)["plans"],[])
        self.assertIsNone(self.store.read_life_areas(other)["review"])
        other_browser=self.context("owner-browser",(g.READ,g.WRITE),owner="fictional_owner_B")
        self.assert_error("not_found",self.store.prepare,other_browser,"set_goal_plan",
            {"goalId":goal["goalId"],"expectedVersion":1,"areaId":"money","horizon":"year"},self.rid())
        self.assertNotIn("review",self.store.read(self.read))
        self.assertNotIn("areaId",self.store.read(self.read)["data"]["items"][0])

    def test_life_reviews_explicit_dated_ratings_no_inference_or_overwrite(self):
        ratings={area:None for area in g.LIFE_AREAS}
        for bad in [0,11,True,2.5,"8",None]:
            value=ratings|{"health":bad}
            self.assert_error("invalid_input",self.store.prepare,self.browser,"record_life_review",
                {"reviewDate":"2027-01-01","ratings":value},self.rid())
        ratings["health"]=5
        self.assert_error("invalid_input",self.store.prepare,self.browser,"record_life_review",
            {"reviewDate":"2027-01-02","ratings":ratings},self.rid())
        request=self.rid();payload={"reviewDate":"2027-01-01","ratings":ratings}
        proposed=self.store.prepare(self.browser,"record_life_review",payload,request)
        self.assertIsNone(self.store.read_life_areas(self.read)["review"])
        receipt=self.store.commit(self.confirm,"record_life_review",payload,request,proposed["confirmation"])
        self.assertEqual(self.store.commit(self.confirm,"record_life_review",payload,request,proposed["confirmation"])["receipt"],receipt["receipt"])
        self.assert_error("review_date_conflict",self.store.prepare,self.browser,"record_life_review",
            payload,self.rid())
        self.assert_error("unauthorized",self.store.prepare,self.read,"record_life_review",payload,self.rid())

    def test_goal_plan_uses_aggregate_cas_and_clear(self):
        goal=self.new_goal();gid=goal["goalId"]
        self.apply("set_goal_plan",{"goalId":gid,"expectedVersion":0,"areaId":"career","horizon":"year"})
        self.assert_error("version_conflict",self.store.prepare,self.browser,"set_goal_plan",
            {"goalId":gid,"expectedVersion":0,"areaId":"career","horizon":"near"},self.rid())
        self.apply("set_goal_plan",{"goalId":gid,"expectedVersion":1,"areaId":None,"horizon":None})
        self.assertEqual(self.store.read_life_areas(self.read)["plans"],[])
        self.assertEqual(self.store.edit_version(self.browser,gid)["version"],2)

    def test_old_schema_is_not_implicitly_migrated(self):
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA user_version=1")
        with self.assertRaisesRegex(g.GoalsError,"^invalid_storage$"):
            g.GoalsStore(self.path,time_zone="UTC")

if __name__ == "__main__":
    unittest.main()
