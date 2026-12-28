"""Emit actual GoalsStore response fixtures for the existing TypeScript decoder."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from goals.runtime import goals_store as g


def fixture():
    now = 1798763400  # fictional 2027-01-01
    read = g.VerifiedGoalsContext("fictional_fixture_owner", "fictional_fixture_session", frozenset((g.READ,)),
        g.AUDIENCE, now + 1800, "mcp-bearer", True, True, False)
    browser = replace(read, scopes=frozenset((g.READ, g.WRITE)), transport="owner-browser", explicit_user_action=True)
    confirm = replace(browser, transport="owner-confirmation")
    with TemporaryDirectory(prefix="waypoint-goals-wire-fixture-") as directory:
        store = g.GoalsStore(Path(directory).resolve() / "goals.sqlite", time_zone="UTC", clock=lambda: now)
        values = {"empty": store.read(read), "disconnected": g.GoalsReader().read(None),
                  "lifeEmpty": store.read_life_areas(read), "lifeDisconnected": g.GoalsReader().read_life_areas(None)}
        counter = 0
        def apply(action, payload):
            nonlocal counter
            counter += 1
            rid = f"fictional_wire_request_{counter:06d}"
            p = store.prepare(browser, action, payload, rid)
            return store.commit(confirm, action, payload, rid, p["confirmation"])["receipt"]
        first = apply("create_goal", {"title": "Fictional journey", "targetDate": "2027-02-01"})
        gid = first["goalId"]
        version = first["version"]
        mids = []
        for i in range(31):
            r = apply("add_milestone", {"goalId": gid, "expectedVersion": version, "title": f"Fictional step {i+1}",
                "completionCriterion": "Fictional completion criterion", "dueDate": None})
            version = r["version"]
            mids.append(r["milestoneId"])
        for mid in mids[:-1]:
            r = apply("set_milestone_done", {"goalId": gid,"expectedVersion": version,"milestoneId": mid,"done": True})
            version = r["version"]
        values["partial"] = store.read(read)
        last = apply("set_milestone_done", {"goalId": gid,"expectedVersion": version,"milestoneId": mids[-1],"done": True})
        values["complete"] = store.read(read)
        apply("set_goal_plan", {"goalId": gid, "expectedVersion": last["version"], "areaId": "learning", "horizon": "multi-year"})
        apply("record_life_review", {"reviewDate": "2027-01-01", "ratings": {a: (7 if a=="learning" else None) for a in g.LIFE_AREAS}})
        values["lifeReady"] = store.read_life_areas(read)
        return values


if __name__ == "__main__":
    print(json.dumps(fixture(), ensure_ascii=True, separators=(",", ":")))
