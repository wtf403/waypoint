"""Emit synthetic wire example from actual LearningStore, no live accounts."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from test_snapshot import A,FORM
from learning_store import LearningStore
from snapshot import read_snapshot
with TemporaryDirectory() as tmp:
    store=LearningStore(Path(tmp).resolve()/"fixture.sqlite")
    def put(action,payload,request):
        p=store.prepare(FORM,action,payload,request)
        return store.commit(FORM,action,payload,request,p["confirmation"])
    row=put("create_folder",{"title":"Fictional subject"},"f")
    put("create_item",{"folderId":row["folder"]["id"],"title":"Fictional course","kind":"course","url":"https://example.invalid/course"},"i")
    print(json.dumps(read_snapshot(store,A),separators=(",",":")))
