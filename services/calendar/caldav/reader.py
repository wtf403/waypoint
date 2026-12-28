"""Selected, read-only VEVENT CalDAV adapter; source-only, no credential,
HTTP client, registration, write operation, actual calendar access or listener.
Trusted composition supplies the exact owner-bound transport and grant.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date,datetime,time,timedelta,timezone
import asyncio,hashlib,json,re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from xml.etree import ElementTree as ET
from defusedxml.ElementTree import fromstring
import pytz,vobject

D='{DAV:}';C='{urn:ietf:params:xml:ns:caldav}'
ET.register_namespace('D','DAV:');ET.register_namespace('C','urn:ietf:params:xml:ns:caldav')
CONSENT='selected-waypoint-caldav-VEVENT-read-v1'
COMPOUND_CONSENT='selected-waypoint-caldav-VEVENT-compound-read-v1'
RADICALE_WINDOW_CONSENT='selected-waypoint-caldav-VEVENT-compound-utc-boundary-v1'
ORIGIN='http://127.0.0.1:31127'
MAX_BYTES=262144;MAX_ROWS=100;MAX_VISIBLE=30;MAX_INT=2**53-1
COLLECTION=re.compile(r'/waypoint/[A-Za-z0-9_-]{1,64}/\Z')
BINDING=re.compile(r'[a-f0-9]{32,64}\Z')
UNAVAILABLE={'status':'unavailable','view':'calendar'}

@dataclass(frozen=True)
class Grant:
    consent:str
    binding_id:str
    collection_path:str
    time_zone:str
@dataclass(frozen=True)
class Reply:
    status:int
    body:bytes
@dataclass(frozen=True)
class AuthorizedTransport:
    binding_id:str
    # Called with fixed method/path/depth/body. Must bound streaming bytes,
    # refuse redirects, validate exact loopback target and current separate
    # selected-read grant; no credentials in returned data or logs.
    request:object
    consent:str=CONSENT

def need(ok):
    if not ok:raise ValueError('Calendar unavailable')
def text(x,n):
    return isinstance(x,str) and 0<len(x)<=n and not any(ord(c)<32 or ord(c)==127 for c in x)
def grant_ok(g):
    return (type(g) is Grant and g.consent in (CONSENT,COMPOUND_CONSENT,RADICALE_WINDOW_CONSENT) and isinstance(g.binding_id,str) and BINDING.fullmatch(g.binding_id)
            and isinstance(g.collection_path,str) and COLLECTION.fullmatch(g.collection_path)
            and g.collection_path.lower()!='/waypoint/habits/' and text(g.time_zone,80))
def midnight(day,zone):
    naive=datetime.combine(day,time.min);values=set()
    for fold in (0,1):
        v=naive.replace(tzinfo=zone,fold=fold).astimezone(timezone.utc)
        if v.astimezone(zone).replace(tzinfo=None)==naive:values.add(v)
    need(len(values)==1)
    return next(iter(values))
def bound(day,zone):
    return midnight(day,zone),midnight(day+timedelta(days=7),zone)
def requested_range(g,day,zone):
    start,end=bound(day,zone)
    if g.consent==RADICALE_WINDOW_CONSENT:
        # Radicale3.9.4 handles floating DATE overlap in UTC despite the
        # requested home timezone. Explicit alternate grant permits ONLY
        # the union of seven local civil days and same seven UTC civil days.
        a=datetime.combine(day,time.min,tzinfo=timezone.utc)
        b=datetime.combine(day+timedelta(days=7),time.min,tzinfo=timezone.utc)
        start,end=min(start,a),max(end,b)
        need(end-start<=timedelta(days=8))
    return start,end
def iso(value):return value.astimezone(timezone.utc).isoformat().replace('+00:00','Z')
def cal_time(value):return value.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')

def component_query():
    root=ET.Element(D+'propfind');p=ET.SubElement(root,D+'prop')
    ET.SubElement(p,C+'supported-calendar-component-set')
    ET.SubElement(p,D+'resourcetype')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def event_query(start,end,zone):
    root=ET.Element(C+'calendar-query');p=ET.SubElement(root,D+'prop')
    data=ET.SubElement(p,C+'calendar-data')
    vc=ET.SubElement(data,C+'comp',{'name':'VCALENDAR'})
    for prop in ('VERSION','PRODID'):ET.SubElement(vc,C+'prop',{'name':prop})
    ev=ET.SubElement(vc,C+'comp',{'name':'VEVENT'})
    for prop in ('UID','DTSTAMP','DTSTART','DTEND','DURATION','RECURRENCE-ID','SUMMARY','STATUS'):
        ET.SubElement(ev,C+'prop',{'name':prop})
    bounds={'start':cal_time(start),'end':cal_time(end)}
    ET.SubElement(data,C+'expand',bounds)
    f=ET.SubElement(root,C+'filter')
    events=ET.SubElement(ET.SubElement(f,C+'comp-filter',{'name':'VCALENDAR'}),C+'comp-filter',{'name':'VEVENT'})
    ET.SubElement(events,C+'time-range',bounds)
    # RFC4791 calendar-query timezone specifies interpretation of floating
    # DATE/DATE-TIME values for matching. Do not query padded days or all calendars.
    tz=vobject.icalendar.TimezoneComponent(tzinfo=pytz.timezone(zone))
    ET.SubElement(root,C+'timezone').text='BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Waypoint//Calendar query//EN\r\n'+tz.serialize()+'END:VCALENDAR\r\n'
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def response_rows(reply):
    need(type(reply) is Reply and reply.status==207 and type(reply.body) is bytes and 0<len(reply.body)<=MAX_BYTES)
    root=fromstring(reply.body,forbid_dtd=True,forbid_entities=True,forbid_external=True)
    need(root.tag==D+'multistatus' and all(r.tag==D+'response' for r in root))
    return list(root)
def prop(row):
    need(len(row.findall(D+'href'))==1 and len(row.findall(D+'propstat'))==1 and len(row)==2)
    status=row.find(D+'propstat'); need(len(status)==2)
    need(status.findtext(D+'status','').split()[:2]==['HTTP/1.1','200'])
    p=status.find(D+'prop');need(p is not None)
    return row.findtext(D+'href'),p
def normalized_href(href):
    need(text(href,1024))
    h=urlsplit(href)
    need(not h.query and not h.fragment and not h.username and not h.password
         and (not h.scheme and not h.netloc or h.scheme=='http' and h.netloc=='127.0.0.1:31127')
         and not any(x in h.path for x in ('%','\\','//','/../','/./')))
    return h.path

def is_event_collection(reply,g):
    rows=response_rows(reply);need(len(rows)==1)
    href,p=prop(rows[0]);need(normalized_href(href)==g.collection_path and all(x.tag in (C+'supported-calendar-component-set',D+'resourcetype') for x in p))
    component=p.findall(C+'supported-calendar-component-set');res=p.findall(D+'resourcetype')
    need(len(component)==len(res)==1 and res[0].find(C+'calendar') is not None)
    need(len(component[0])==1 and component[0][0].tag==C+'comp' and component[0][0].attrib=={'name':'VEVENT'})

def unique_property(ev,name,required=False):
    properties=ev.contents.get(name.lower(),[])
    need(len(properties)==1 if required else len(properties)<=1)
    return properties[0].value if properties else None

def as_time(value):
    # Expanded RFC4791 values must be UTC or floating DATE. Floating timed
    # values and TZID overrides are not silently interpreted.
    if type(value) is datetime:
        need(value.utcoffset()==timedelta(0));return value.astimezone(timezone.utc)
    need(type(value) is date);return value

def event_items(data,g,day,zone):
    startWindow,endWindow=bound(day,zone)
    until=day+timedelta(days=7)
    need(type(data) is str and 0<len(data.encode())<=65536)
    parsed=list(vobject.readComponents(data))
    need(len(parsed)==1 and parsed[0].name=='VCALENDAR' and set(parsed[0].contents)<= {'version','prodid','vevent'})
    events=parsed[0].contents.get('vevent',[]);need(0<len(events)<=MAX_ROWS)
    allowed={'uid','dtstamp','dtstart','dtend','duration','recurrence-id','summary','status'}
    out=[]
    for ev in events:
        # Fail closed if server ignores property projection/expansion.
        need(all(len(ev.contents.get(n,[]))<=1 for n in allowed))
        if g.consent==CONSENT:
            need(set(ev.contents)<=allowed)
        else:
            # Known Radicale release ignores requested property selection.
            # The separately approved compound grant permits receiving bounded
            # selected VEVENT records; never inspect/persist extra properties.
            # Recurrence must nonetheless be expanded by the trusted server.
            need(not set(ev.contents)&{'rrule','rdate','exrule','exdate','vtimezone'})
        uid=unique_property(ev,'uid',True);need(text(uid,1024))
        start=as_time(unique_property(ev,'dtstart',True)); is_day=type(start) is date
        end=unique_property(ev,'dtend');duration=unique_property(ev,'duration')
        need(end is None or duration is None)
        if duration is not None:
            need(type(duration) is timedelta and duration>=timedelta(0))
            if is_day:need(duration.seconds==duration.microseconds==0)
            end=start+duration
        elif end is None:end=start+timedelta(days=1) if is_day else start
        end=as_time(end);need(type(start) is type(end))
        if is_day:
            need(start<end)
            if not (start<until and end>day):
                # Alternate boundary scope may receive neighboring DATE
                # rows; project none of them. No wholly unrelated range.
                qstart,qend=requested_range(g,day,zone)
                sa=datetime.combine(start,time.min,tzinfo=timezone.utc)
                ea=datetime.combine(end,time.min,tzinfo=timezone.utc)
                need(g.consent==RADICALE_WINDOW_CONSENT and
                     (sa<qend and ea>qstart or midnight(start,zone)<qend and midnight(end,zone)>qstart))
                continue
            startText=start.isoformat();endText=end.isoformat()
            startHome,endHome=startText,endText
            sort=midnight(start,zone)
        else:
            need(start<=end)
            if not (start<endWindow and (end>startWindow or start==end>=startWindow)):
                qstart,qend=requested_range(g,day,zone)
                need(g.consent==RADICALE_WINDOW_CONSENT and start<qend and (end>qstart or start==end>=qstart))
                continue
            startText=iso(start);endText=iso(end)
            startHome=start.astimezone(zone).isoformat();endHome=end.astimezone(zone).isoformat();sort=start
        original=unique_property(ev,'recurrence-id')
        if original is not None:
            original=as_time(original);need(type(original) is type(start))
        # Only one opaque series ID plus standard original occurrence ID,
        # never provider UID, raw collection URL or resource href.
        d=lambda x:hashlib.sha256(json.dumps(x,ensure_ascii=True,separators=(',',':')).encode()).digest()
        key_bytes=d([g.binding_id,g.collection_path,uid]);numeric=int.from_bytes(key_bytes[:8],'big')%MAX_INT+1
        recurrence=d([g.binding_id,g.collection_path,uid,original.isoformat()]).hex() if original is not None else None
        key=json.dumps(['event',numeric,recurrence],separators=(',',':'))
        status=unique_property(ev,'status');need(status in (None,'CONFIRMED','TENTATIVE','CANCELLED'))
        title=unique_property(ev,'summary')
        if title in (None,''):title='Untitled event'
        need(text(title,256))
        row={'id':numeric,'kind':'event','recurrenceId':recurrence,'key':key,'title':title,'allDay':is_day,'start':startText,'end':endText,'startHome':startHome,'endHome':endHome}
        out.append((sort,key,key_bytes,status,row))
    return out,len(events)

def project(reply,g,day,zone):
    items=[];hrefs=set();ids={};keys=set();raw_count=0
    for response in response_rows(reply):
        href,p=prop(response);path=normalized_href(href)
        need(path.startswith(g.collection_path) and re.fullmatch(r'[A-Za-z0-9_.-]{1,255}\.ics',path[len(g.collection_path):])
             and path not in hrefs and len(p)==1 and p[0].tag==C+'calendar-data')
        hrefs.add(path)
        parsed,count=event_items(p[0].text,g,day,zone)
        raw_count+=count;need(raw_count<=MAX_ROWS)
        for sort,key,series,status,row in parsed:
            need(key not in keys and len(keys)<MAX_ROWS and ids.setdefault(row['id'],series)==series)
            keys.add(key)
            if status!='CANCELLED':items.append((sort,key,row))
    items.sort(key=lambda x:(x[0],x[1]))
    return {'status':'ready','schemaVersion':1,'view':'calendar','day':day.isoformat(),'timeZone':g.time_zone,
            'data':{'items':[row for _,_,row in items[:MAX_VISIBLE]],'truncated':len(items)>MAX_VISIBLE}}

class SelectedCalDavReader:
    def __init__(self, transport, grant, *, clock=lambda:datetime.now(timezone.utc)):
        need(grant_ok(grant) and type(transport) is AuthorizedTransport and transport.binding_id==grant.binding_id and transport.consent==grant.consent and callable(transport.request))
        self.transport=transport;self.grant=grant;self.clock=clock
    async def read(self):
        try:
            g=self.grant;zone=ZoneInfo(g.time_zone);started=self.clock()
            need(type(started) is datetime and started.utcoffset() is not None)
            day=started.astimezone(zone).date();start,end=requested_range(g,day,zone)
            async def exact_reads():
                # Verify explicit VEVENT-only collection before REPORT; never
                # use the existing VTODO Habits collection or a principal path.
                capability=await self.transport.request('PROPFIND',ORIGIN+g.collection_path,'0',component_query())
                is_event_collection(capability,g)
                report=await self.transport.request('REPORT',ORIGIN+g.collection_path,'1',event_query(start,end,g.time_zone))
                return project(report,g,day,zone)
            result=await asyncio.wait_for(exact_reads(),timeout=5)
            finished=self.clock()
            need(type(finished) is datetime and finished.utcoffset() is not None and
                 timedelta(0)<=finished-started<=timedelta(seconds=5) and finished.astimezone(zone).date()==day)
            return result
        except Exception:return dict(UNAVAILABLE)
