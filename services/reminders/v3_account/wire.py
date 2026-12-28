"""V3 account private read wire; never treated as selected v1/v2 scope."""
import json,re
from datetime import date,datetime
V=3;MAX_FRAME=280000;MAX_LISTS=256;MAX_TASKS=200;MAX_DEPTH=8
REF=re.compile(r'[A-Za-z0-9_-]{32,128}\Z');ALIAS=re.compile(r'(?:list|task)-[0-9a-f]{64}\Z')
class Unavailable(ValueError):pass
def need(x):
    if not x:raise Unavailable('account Reminders read unavailable')
def exact(x,ks):return type(x) is dict and set(x)==set(ks)
def ref(x):return type(x) is str and REF.fullmatch(x) is not None
def alias(x,prefix):return type(x) is str and ALIAS.fullmatch(x) is not None and x.startswith(prefix+'-')
def title(x):return type(x) is str and 0<len(x)<=256 and all(32<=ord(c)!=127 for c in x)
def ttl(x):return type(x) is int and 0<x<=60000
def unique(items):
    d={}
    for k,v in items:need(k not in d);d[k]=v
    return d
def bad(_):raise Unavailable()
def decode(data):
    need(type(data) is bytes and 0<len(data)<=MAX_FRAME)
    return json.loads(data.decode('utf-8'),object_pairs_hook=unique,parse_constant=bad)
async def read_frame(reader):
    data=await reader.readline();need(data.endswith(b'\n'));return decode(data[:-1])
async def send_frame(writer,data):
    raw=json.dumps(data,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii');need(0<len(raw)<=MAX_FRAME)
    writer.write(raw+b'\n');await writer.drain()
def valid_req(d):
    need(type(d) is dict and type(d.get('schemaVersion')) is int and d['schemaVersion']==V and d.get('op') in ('catalog','current'))
    need(exact(d,('schemaVersion','op','bindingRef')+(() if d['op']=='catalog' else ('listAlias',))) and ref(d['bindingRef']))
    if d['op']=='current':need(alias(d['listAlias'],'list'))
    return d

def payload(result):
    # Exact provider MCP text-only output (same approved stdio result pattern).
    need(not result.is_error and len(result.content)==1 and result.content[0].type=='text' and type(result.content[0].text) is str)
    return decode(result.content[0].text.encode('utf-8'))
def catalog(d):
    need(exact(d,('schemaVersion','status','kind','coverage','catalogRef','expiresInMs','lists')) and type(d['schemaVersion']) is int and d['schemaVersion']==V and d['status']=='ready' and
         d['kind']=='owner-private-reminders-catalog' and d['coverage']=='unknown' and ref(d['catalogRef']) and ttl(d['expiresInMs']) and type(d['lists']) is list and len(d['lists'])<=MAX_LISTS)
    need(all(exact(x,('listAlias','title')) and alias(x['listAlias'],'list') and title(x['title']) for x in d['lists']))
    need(len({r['listAlias'] for r in d['lists']})==len(d['lists']));return d

def civil(x):
    if x is None:return True
    if type(x) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',x):return False
    try:return date.fromisoformat(x).isoformat()==x
    except ValueError:return False
def timestamp(x):
    if x is None:return True
    if type(x) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z',x):return False
    try:datetime.fromisoformat(x[:-1]+'+00:00');return True
    except ValueError:return False

def records(d,alias_expected):
    # Provider's nested current-record projection, NOT a selected v2 scope or
    # history result. Validate v3 snapshot independently at the account boundary.
    need(alias(alias_expected,'list') and exact(d,('schema_version','status','observation','coverage','occurrence_coverage','items')) and type(d['schema_version']) is int and d['schema_version']==2 and d['status']=='ready' and d['observation']=='current-provider-records' and d['coverage']==d['occurrence_coverage']=='unknown' and type(d['items']) is list and len(d['items'])<=MAX_TASKS)
    parents={}
    for r in d['items']:
        need(exact(r,('id','list_id','title','due_date','completed','completed_at','parent_id','recurrence','due_source','completion_source')) and alias(r['id'],'task') and r['id'] not in parents and r['list_id']==alias_expected and title(r['title']) and civil(r['due_date']) and type(r['completed']) is bool and timestamp(r['completed_at']) and (r['completed_at'] is None or r['completed']) and (r['parent_id'] is None or alias(r['parent_id'],'task')) and r['completion_source']=='provider-record-only' and r['due_source']==('unavailable' if r['due_date'] is None else 'provider-record'))
        rule=r['recurrence'];need(rule is None or (exact(rule,('kind','frequency','interval')) and rule['kind']=='linked-rule' and rule['frequency'] in ('daily','weekly','monthly','yearly','hourly') and type(rule['interval']) is int and 1<=rule['interval']<=10000))
        parents[r['id']]=r['parent_id']
    for task,parent in parents.items():
        seen={task}
        while parent is not None:
            need(parent in parents and parent not in seen and len(seen)<=MAX_DEPTH);seen.add(parent);parent=parents[parent]
    return d

def current(d,token,lid):
    need(exact(d,('schemaVersion','status','kind','catalogRef','listAlias','expiresInMs','currentRecords')) and type(d['schemaVersion']) is int and d['schemaVersion']==V and d['status']=='ready' and d['kind']=='owner-private-reminders-current-list' and ref(token) and d['catalogRef']==token and d['listAlias']==lid and ttl(d['expiresInMs']))
    records(d['currentRecords'],lid);return d

def client_reply(d,req):
    if exact(d,('schemaVersion','status')) and type(d['schemaVersion']) is int and d['schemaVersion']==V and d['status']=='unavailable':return d
    need(type(d) is dict and type(d.get('schemaVersion')) is int and d['schemaVersion']==V and d.get('status')=='ready' and ttl(d.get('expiresInMs')))
    if req['op']=='catalog':
        need(exact(d,('schemaVersion','status','kind','coverage','expiresInMs','lists')) and d['kind']=='owner-private-reminders-catalog' and d['coverage']=='unknown')
        catalog(d|{'catalogRef':'x'*32})
    else:
        need(exact(d,('schemaVersion','status','kind','listAlias','title','expiresInMs','currentRecords')) and d['kind']=='owner-private-reminders-current-list' and d['listAlias']==req['listAlias'] and title(d['title']))
        records(d['currentRecords'],req['listAlias'])
    return d

def unavailable():return {'schemaVersion':V,'status':'unavailable'}
