"""Waypoint-side optional narrow recent preview binding; not mounted."""
from mcp.types import CallToolResult
from .provider_recent import (UUID,WINDOWS,MAX_ROWS,MAX_EXCERPT,valid_request,
    parse_time,time_string,utc_now)
import unicodedata

def unavailable():
    return CallToolResult(content=[],structuredContent={"status":"unavailable","count":0})

def envelope(data):
    try:
        if (type(data) is not dict or set(data)!={"status","rows","windowDays","observedAt"}
                or data["status"]!="ready" or type(data["windowDays"]) is not int or data["windowDays"] not in WINDOWS
                or type(data["rows"]) is not list or len(data["rows"])>MAX_ROWS):
            return unavailable()
        observed=parse_time(data["observedAt"])
        from datetime import timedelta
        lower=observed-timedelta(days=data["windowDays"])
        rows=[];seen=set();last=observed
        for row in data["rows"]:
            if (type(row) is not dict or set(row)!={"id","createdAt","text"}
                    or type(row["id"]) is not str or not UUID.fullmatch(row["id"]) or row["id"] in seen
                    or type(row["text"]) is not str or not 1<=len(row["text"])<=MAX_EXCERPT
                    or not row["text"].strip() or any(unicodedata.category(c).startswith("C") for c in row["text"])):
                return unavailable()
            when=parse_time(row["createdAt"])
            if not lower<=when<=last:return unavailable()
            last=when;seen.add(row["id"])
            rows.append({"id":row["id"],"createdAt":time_string(when),"text":row["text"]})
        return CallToolResult(content=[],structuredContent={"status":"ready","count":len(rows)},
          _meta={"memoryRecentRowsV1":rows,"observedAt":time_string(observed),
                 "windowDays":data["windowDays"],"coverage":"selected-owner-namespace-eligible-dated-window"})
    except Exception:return unavailable()


class OptionalRecentBinding:
    """Only a dedicated verified provider-side read transport, not general Mem0."""
    def __init__(self,read_recent=None,current_request=None,*,enabled=False,clock=utc_now):
        self._enabled=enabled is True;self._read=read_recent;self._request=current_request;self._clock=clock
        if self._enabled and (not callable(read_recent) or not callable(current_request)):
            raise ValueError("dedicated provider route and verified proof required")
    def recent(self):
        # Proposed app-only zero-argument route, no client-supplied IDs/filter.
        if not self._enabled:return unavailable()
        try:
            proof=self._request()
            if not valid_request(proof,self._clock()):return unavailable()
            data=self._read(proof)
            now=self._clock()
            if self._request()!=proof or not valid_request(proof,now):return unavailable()
            if type(data) is not dict or data.get("status")!="ready":return unavailable()
            observed=parse_time(data.get("observedAt")).timestamp()
            if not proof.issued_at<=observed<proof.expires_at or not now-5<=observed<=now+1:
                return unavailable()
            return envelope(data)
        except Exception:return unavailable()
