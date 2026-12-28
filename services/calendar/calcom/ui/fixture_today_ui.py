"""Only the existing in-memory fictional Cal.com test adapter. No service."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_today_calcom import TodayCalcomTest

f = TodayCalcomTest()
f.setUp()
projection = f.project()
assert f.f.provider.calls == f.calls
print(json.dumps({"wallNow": f.now.isoformat(), "projection": projection}, sort_keys=True))
