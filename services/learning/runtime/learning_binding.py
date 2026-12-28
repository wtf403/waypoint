"""Source-only composition seam for the existing Waypoint protected MCP.

No server route or tool registration here. Never enable by environment alone:
the existing OAuth gateway must provide an independently verified owner and
app-only, nonambient bearer request context, with explicit form confirmation
for writes. A cookie-only or unverified claim is refused. The server's other
MCP tools/progress scope remain separate.
"""
from __future__ import annotations
try:
    from .learning_store import configured_learning, LearningError
except ImportError:
    from learning_store import configured_learning, LearningError

class LearningBinding:
    def __init__(self,store,verified_context_supplier):
        self._store=store
        self._context=verified_context_supplier

    def list(self):
        try:return self._store.list(self._context())
        except LearningError as e:return {"schemaVersion":1,"status":"unavailable","reason":e.code}
        except Exception:return {"schemaVersion":1,"status":"unavailable"}

    def prepare(self,action,payload,request_id):
        # No user-supplied owner, session, authorization boolean or URL action.
        try:return self._store.prepare(self._context(),action,payload,request_id)
        except LearningError as e:return {"status":"unavailable","reason":e.code}
        except Exception:return {"status":"unavailable"}

    def commit(self,action,payload,request_id,confirmation):
        try:return self._store.commit(self._context(),action,payload,request_id,confirmation)
        except LearningError as e:return {"status":"unavailable","reason":e.code}
        except Exception:return {"status":"unavailable"}

def bind_learning(path=None,*,verified_context_supplier=None):
    """Only trusted server composition may pass exact private state path.
    Default returns None, so even importing this module creates zero storage.
    """
    if path is None:return None
    if not callable(verified_context_supplier):raise LearningError("unauthorized")
    return LearningBinding(configured_learning(path,trusted_owner_context_available=True),verified_context_supplier)
