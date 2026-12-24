"""Deterministic fictional contract proof; no real records or filesystem writes."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import json
import sys
from pathlib import Path

from adapter import project_fixture
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from runtime.widget_stats import _project

NOW = datetime(2030, 6, 15, 12, 0, tzinfo=timezone.utc)
STAMP = "2030-06-15T12:00:00Z"
LID = "demo-habits"
BASE = {
    "selected_ids": (LID,), "observed_at": STAMP, "now": NOW,
    "timezone_name": "UTC", "schedule_coverage_verified": True,
    "list_result": {"source":"synthetic-fixture","schema_version":1,
                    "items":[{"id":LID,"title":"Fictional habits"}]},
    "task_results": ({"source":"synthetic-fixture","schema_version":1,
                      "list_id":LID,"hierarchy":"unavailable","items":[
        {"id":"demo-task-1","list_id":LID,"title":"Example checklist item",
         "due_date":"2030-06-15","completed":True,
         "completed_at":"2030-06-15T10:00:00Z","parent_id":None},
        {"id":"demo-task-2","list_id":LID,"title":"Example pending item",
         "due_date":"2030-06-15","completed":False,
         "completed_at":None,"parent_id":None}]},),
    "verified_history":{"source":"synthetic-fixture","schema_version":1,
                        "observed_at":STAMP,"timezone":"UTC","selected_ids":(LID,),
                        "days":[{"date":"2030-06-14","state":"complete"},
                                {"date":"2030-06-13","state":"rest"},
                                {"date":"2030-06-12","state":"complete"},
                                {"date":"2030-06-11","state":"incomplete"}]},
}
def check(mutator, expect):
    params=deepcopy(BASE); mutator(params); out=project_fixture(**params)
    assert out["synthetic"] is True and out["source"]=="synthetic-fixture"
    assert all(out[k]==v for k,v in expect.items()), out
    try: _project(json.dumps(out).encode("utf-8"),NOW)
    except ValueError: pass
    else: raise AssertionError("Synthetic projection unexpectedly accepted live")
    return out
known=check(lambda p:None,{"done":1,"scheduled_total":2,"streak_days":2,"state":"in_progress"})
def finish(p):
    p["task_results"][0]["items"][1]["completed"]=True
check(finish,{"done":2,"scheduled_total":2,"streak_days":3,"state":"complete"})
check(lambda p:p.update(verified_history=None),{"done":1,"streak_days":None})
check(lambda p:p["verified_history"]["days"][0].update(state="unknown"),{"streak_days":None})
check(lambda p:p["verified_history"]["days"].pop(),{"streak_days":None})
check(lambda p:p["verified_history"]["days"][1].update(date="2030-06-12"),{"streak_days":None})
check(lambda p:p["task_results"][0]["items"].clear(),{"done":0,"scheduled_total":0,"streak_days":2,"state":"unknown"})
check(lambda p:p.update(schedule_coverage_verified=False),{"availability":"unavailable","done":None})
check(lambda p:p.update(now=NOW+timedelta(minutes=16)),{"availability":"stale","done":None})
check(lambda p:p["task_results"][0].update(source="selected-reminders"),{"availability":"unavailable","done":None})
check(lambda p:p["task_results"][0]["items"][1].update(list_id="demo-outside"),{"availability":"unavailable","done":None})
check(lambda p:p["task_results"][0]["items"][1].update(parent_id="demo-task-1"),{"availability":"unavailable","done":None})
check(lambda p:p["task_results"][0]["items"][0].update(completed_at="2030-06-15T12:01:00Z"),{"availability":"unavailable","done":None})
print("PASS 13 fictional projections; all rejected by exact live runtime _project")
print(json.dumps(known,sort_keys=True))
