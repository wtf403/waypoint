"""Synthetic-only QdrantClient(:memory:) ordered read proof, no real collection."""
from datetime import datetime,timezone
from dataclasses import replace
from qdrant_client import QdrantClient, models as m
from importlib.metadata import version
from provider_recent import (QdrantOrderedRecentMetadata,ProviderRecentPreview,RecentConsent,VerifiedRecentRequest,SCOPE,RecentUnavailable)
client=QdrantClient(location=":memory:")
client.create_collection("fictional-recent",vectors_config=m.VectorParams(size=1,distance=m.Distance.COSINE))
def point(n,owner,created,expiry=None):
    payload={"user_id":owner,"created_at":created,"data":"Fictional memory text must not be in metadata","unrelated":"fictional"}
    if expiry is not None:payload["expiration_date"]=expiry
    return m.PointStruct(id=f"00000000-0000-4000-8000-{n:012d}",vector=[1.0],payload=payload)
points=[
    point(1,"fictional-selected","2026-01-08T10:00:00Z"),
    point(2,"fictional-selected","2026-01-07T12:00:00+01:00","2026-01-10"),
    point(3,"fictional-selected","2026-01-06T13:00:00-01:00"),
    point(4,"fictional-selected","2026-01-05T10:00:00Z"),
    point(5,"fictional-selected","2026-01-04T10:00:00Z"),
    point(6,"fictional-selected","2026-01-03T10:00:00Z"),
    point(7,"fictional-other","2026-01-09T10:00:00Z"),
    point(8,"fictional-selected","2026-01-09T12:00:00Z","2026-01-09"),
    point(9,"fictional-selected","2026-01-09T13:00:00Z","bad-date"),
    point(10,"fictional-selected","2025-10-01T10:00:00Z"),
    point(11,"fictional-selected","bad-date"),
    point(12,"fictional-selected","2026-01-11T10:00:00Z"),
]
client.upsert("fictional-recent",points)
now=datetime(2026,1,10,12,tzinfo=timezone.utc)
lower=datetime(2025,12,11,12,tzinfo=timezone.utc)
day=now.replace(hour=0,minute=0,second=0)
instant=int(now.timestamp())
scope=RecentConsent("fictional-account","fictional-session","fictional-consent",
    "fictional-selected","fictional-bound-store",SCOPE,30,5,True,instant-3,instant+60)
proof=VerifiedRecentRequest("fictional-account","fictional-session","fictional-consent",
    SCOPE,instant-1,instant+20)
queries=[]
def scroll(**kwargs):
    queries.append({k:v for k,v in kwargs.items()})
    return client.scroll(**kwargs)
reader=QdrantOrderedRecentMetadata(scroll,collection_name="fictional-recent",
                                  store_ref="fictional-bound-store")
try:reader.read(replace(scope,store_ref="foreign-store"),instant)
except RecentUnavailable:pass
else:raise AssertionError("foreign store binding not refused")
assert queries==[]
point_reads=[]
# Supplied synthetic point dictionary only, never a live Memory.get.
records={str(p.id):{"id":str(p.id),"user_id":p.payload["user_id"],"created_at":p.payload["created_at"],
                    "expiration_date":p.payload.get("expiration_date"),
                    "memory":f"Fictional memory {n}"} for n,p in enumerate(points)}
def get_one(mid):
    point_reads.append(mid)
    return records[mid]
route=ProviderRecentPreview(lambda request:scope,reader.read,get_one,enabled=True,clock=lambda:instant)
result=route.recent(proof)
assert result["status"]=="ready",result
ids=[int(r["id"].split("-")[-1]) for r in result["rows"]]
assert ids==[1,2,3,4,5],ids
assert len(queries)==1 and queries[0]["limit"]==5 and queries[0]["with_vectors"] is False
assert queries[0]["with_payload"]==["user_id","created_at","expiration_date"]
assert len(point_reads)==5 and [int(i.split("-")[-1]) for i in point_reads]==[1,2,3,4,5]
print("PASS exact",version("qdrant-client"),"candidate provider adapter: one owned datetime-filtered DESC top-5 metadata query then exact fictional point reads; no vector/full payload or broad list, foreign/expired/bad-date/future/outside-window excluded")
client.close()
