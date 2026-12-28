"""Fictional provider, local vault and private peer/parser fixtures only."""
from datetime import timezone
from urllib.parse import urlsplit, parse_qs, urlencode
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,hmac,json,os,unittest,http.client,shutil,socket,subprocess,threading,time
from standalone import *
from service import handle,parse_callback,callback_response,RESULT_URL
from test_calcom import fixtures,NOW,OWNER,success

KEY=b'V'*32
BOARD=b'B'*32
ACCESS='synthetic-access-credential'
REFRESH='synthetic-refresh-credential'
CODE='synthetic-one-time-code'
CFG=Configuration(OWNER,'synthetic-public-client')

def tok(scopes=SCOPES,access=ACCESS,refresh=REFRESH):
    return dict(access_token=access,refresh_token=refresh,token_type='bearer',expires_in=1800,scope=' '.join(sorted(scopes)))
class Transport:
    def __init__(self):self.data=fixtures();self.answer=tok();self.calls=[]
    def request(self,method,path,query,headers,body,timeout,limit):
        self.calls.append((method,path,query,headers,body,timeout,limit))
        if method=='POST':
            assert path==TOKEN_PATH and not query and 0<timeout<=8 and limit<=32768
            value=self.answer
        else:
            assert method=='GET' and path in ENDPOINTS and 0<timeout<=1.2 and limit<=MAX_BYTES and body is None and headers['Authorization'].startswith('Bearer ')
            value=self.data[path]
        if isinstance(value,tuple):return value
        if callable(value):value=value()
        return 200,canonical(value)
class StandaloneTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name).resolve();self.t=int(NOW.timestamp());self.transport=Transport()
        self.vault=EncryptedVault(self.path,KEY,OWNER,fixture=True)
        self.svc=CalService(CFG,self.vault,self.transport,now=lambda:self.t)
    def begin(self):
        url=self.svc.begin('approve-enroll-1','Europe/Berlin');self.assertEqual(urlsplit(url).scheme,'https');self.assertEqual(urlsplit(url).netloc,'app.cal.com');self.assertEqual(urlsplit(url).path,'/auth/oauth2/authorize')
        q=parse_qs(urlsplit(url).query);self.assertEqual(q['client_id'],[CFG.client_id]);self.assertEqual(q['redirect_uri'],[CALLBACK]);self.assertEqual(set(q['scope'][0].split()),SCOPES);self.assertEqual(q['code_challenge_method'],['S256']);self.assertNotIn('client_secret',q);return q
    def grant(self):
        q=self.begin();self.assertTrue(self.svc.callback(state=q['state'][0],code=CODE));body=json.loads(self.transport.calls[0][4])
        self.assertEqual(body['grant_type'],'authorization_code');self.assertEqual(body['code'],CODE);self.assertEqual(body['redirect_uri'],CALLBACK)
        self.assertEqual(b64(hashlib.sha256(body['code_verifier'].encode()).digest()),q['code_challenge'][0]);self.assertNotIn('client_secret',body);return q
    def inventory(self):
        self.grant();account=self.svc.account('approve-profile-1');return self.svc.inventory('approve-inventory-1',account['accountId'])
    def selected(self):
        result=self.inventory();self.svc.select('approve-selection-1',result['accountId'],result['revision'],[1],True);return result
    def sign(self,**patch):
        claims=dict(aud=READ_AUD,owner=OWNER,revision=self.vault.load()['revision'],scope=APP_SCOPE,appOnly=True,action='read-calendar-board',expires=self.t+30,nonce='synthetic-nonce-1')
        claims.update(patch);return {'claims':claims,'mac':hmac.new(BOARD,canonical(claims),hashlib.sha256).hexdigest()}
    def board(self):return CalService(Configuration(OWNER,CFG.client_id,True),self.vault,self.transport,board_key=BOARD,now=lambda:self.t)
    def confidential(self,enabled=False,secret='fictional-client-secret'):
        config=Configuration(OWNER,'fictional-confidential-client',enabled,'confidential')
        return CalService(config,self.vault,self.transport,client_secret=secret,board_key=BOARD if enabled else None,now=lambda:self.t)
    def test_confidential_exact_exchange_and_refresh(self):
        svc=self.confidential();url=svc.begin('approval-confidential-enroll','Europe/Berlin');q=parse_qs(urlsplit(url).query)
        self.assertNotIn('code_challenge',q);self.assertNotIn('code_challenge_method',q);self.assertNotIn('client_secret',q)
        self.assertNotIn('verifier',self.vault.load()['pending']);self.assertTrue(svc.callback(state=q['state'][0],code=CODE))
        expected={'client_id':'fictional-confidential-client','grant_type':'authorization_code','redirect_uri':CALLBACK,'code':CODE,'client_secret':'fictional-client-secret'}
        self.assertEqual(json.loads(self.transport.calls[0][4]),expected)
        account=svc.account('approval-confidential-profile');result=svc.inventory('approval-confidential-inventory',account['accountId']);svc.select('approval-confidential-selection',result['accountId'],result['revision'],[1],True)
        self.assertNotIn('fictional-client-secret',json.dumps(self.vault.load()));self.assertNotIn(b'fictional-client-secret',self.vault.path.read_bytes());self.t+=1790
        self.transport.answer=tok(access='fictional-rotated-token',refresh='fictional-rotated-refresh')
        n=len(self.transport.calls);s,_=self.confidential(True,secret='fictional-rotated-client-secret').read_board(self.sign());self.assertEqual(s['connection'],'connected')
        self.assertEqual(json.loads(self.transport.calls[n][4]),{'client_id':'fictional-confidential-client','grant_type':'refresh_token','refresh_token':REFRESH,'client_secret':'fictional-rotated-client-secret'})
        self.assertTrue(all('client_secret' not in x[3] and 'fictional-rotated-client-secret' not in str(x[3]) for x in self.transport.calls))
    def test_confidential_requires_secret_and_no_mode_fallback(self):
        with self.assertRaises(Unavailable):self.confidential(secret=None)
        with self.assertRaises(Unavailable):CalService(CFG,self.vault,self.transport,client_secret='fictional-extra-secret',now=lambda:self.t)
        svc=self.confidential();q=parse_qs(urlsplit(svc.begin('approval-confidential-enroll','Europe/Berlin')).query)
        self.transport.answer=(400,b'invalid_client')
        with self.assertRaises(Unavailable):svc.callback(state=q['state'][0],code=CODE)
        self.assertEqual(svc.status()['status'],'reauthorize');self.assertEqual(len(self.transport.calls),1)
        with self.assertRaises(Unavailable):svc.callback(state=q['state'][0],code=CODE)
        self.assertEqual(len(self.transport.calls),1)
    def test_client_kind_or_id_change_cannot_use_existing_grant(self):
        self.selected();n=len(self.transport.calls);new=self.confidential(True)
        self.assertEqual(new.status()['status'],'reauthorize');self.assertEqual(new.read_board(self.sign()),(DISCONNECTED,None));self.assertEqual(len(self.transport.calls),n)
        different=CalService(Configuration(OWNER,'different-public-client',True),self.vault,self.transport,board_key=BOARD,now=lambda:self.t)
        self.assertEqual(different.status()['status'],'reauthorize');self.assertEqual(different.read_board(self.sign()),(DISCONNECTED,None));self.assertEqual(len(self.transport.calls),n)
    def test_client_binding_changes_deny_pending_callback(self):
        q=self.begin();other=self.confidential()
        with self.assertRaises(Unavailable):other.callback(state=q['state'][0],code=CODE)
        self.assertEqual(self.transport.calls,[]);self.assertTrue(self.svc.callback(state=q['state'][0],code=CODE))
    def test_default_disabled_no_provider_calls(self):
        self.assertEqual(self.svc.status(),{'status':'disconnected','selectedCount':0,'boardEnabled':False});self.assertEqual(self.svc.read_board({}),(DISCONNECTED,None));self.assertFalse(self.transport.calls)
    def test_state_one_use_and_pkce(self):
        q=self.begin();p=self.vault.path.read_bytes();self.assertNotIn(q['state'][0].encode(),p)
        with self.assertRaises(Unavailable):self.svc.callback(state='synthetic-wrong-state',code=CODE)
        self.assertFalse(self.transport.calls);self.assertTrue(self.svc.callback(state=q['state'][0],code=CODE))
        with self.assertRaises(Unavailable):self.svc.callback(state=q['state'][0],code=CODE)
        self.assertEqual(len(self.transport.calls),1)
    def test_expiry_or_denied_no_exchange(self):
        q=self.begin();self.t+=601
        with self.assertRaises(Unavailable):self.svc.callback(state=q['state'][0],code=CODE)
        self.assertEqual(self.transport.calls,[])
    def test_denial_consumes_state(self):
        q=self.begin();self.assertFalse(self.svc.callback(state=q['state'][0],denied=True));self.assertEqual(self.svc.status()['status'],'reauthorize');self.assertFalse(self.transport.calls)
        with self.assertRaises(Unavailable):self.svc.callback(state=q['state'][0],code=CODE)
    def test_scope_extra_missing_or_duplicate_fails_durable(self):
        for scopes in (SCOPES|{'BOOKING_WRITE'}, SCOPES-{'PROFILE_READ'}, list(SCOPES)+['PROFILE_READ']):
            with self.subTest(scopes=scopes):
                q=self.svc.begin('approve-enroll-'+str(len(self.transport.calls)+100),'Europe/Berlin');self.transport.answer=tok(scopes)
                with self.assertRaises(Unavailable):self.svc.callback(state=parse_qs(urlsplit(q).query)['state'][0],code=CODE)
                self.assertEqual(self.svc.status()['status'],'reauthorize');self.assertNotIn('tokens',self.vault.load())
    def test_inventory_and_selected_exact_no_other_calls(self):
        result=self.inventory();self.assertEqual(result['accountId'],17);self.assertEqual(len(result['choices']),1);self.assertEqual(result['choices'][0]['ordinal'],1)
        self.assertEqual([x[1] for x in self.transport.calls],[TOKEN_PATH,'/v2/me','/v2/me','/v2/calendars']);self.assertEqual(self.transport.calls[1][2],());self.assertEqual(self.transport.calls[2][2],())
        with self.assertRaises(Unavailable):self.svc.select('approve-selection-1',result['accountId'],result['revision'],[2],True)
        with self.assertRaises(Unavailable):self.svc.select('approve-selection-1',result['accountId'],result['revision'],[1],False)
        self.assertEqual(self.svc.select('approve-selection-1',result['accountId'],result['revision'],[1],True),{'status':'ready','selectedCount':1})
        self.assertEqual(len(self.transport.calls),4)
        encrypted=self.vault.path.read_bytes();self.assertEqual(self.vault.path.stat().st_mode&0o777,0o600)
        for s in (ACCESS,REFRESH,CODE,'private@example.invalid','private-profile@example.invalid','notselected'):
            self.assertNotIn(s.encode(),encrypted)
        self.assertNotIn('private-profile@example.invalid',json.dumps(self.vault.load()))
    def test_inventory_account_switch_or_provider_denial(self):
        self.inventory();self.transport.data['/v2/me']=success({'id':91})
        with self.assertRaises(Unavailable):self.svc.inventory('approve-inventory-2',17)
        self.assertEqual(self.transport.calls[-1][1],'/v2/me')
        self.assertEqual(self.svc.status()['status'],'reauthorize');self.assertNotIn('tokens',self.vault.load())
    def test_inventory_provider_denial(self):
        self.grant();self.svc.account('approve-profile-1');self.transport.data['/v2/me']=(401,b'denied')
        with self.assertRaises(Unavailable):self.svc.inventory('approve-inventory-3',17)
        self.assertEqual(self.svc.status()['status'],'reauthorize');self.assertNotIn('tokens',self.vault.load())
    def test_board_exact_owner_scope_revision_and_signature(self):
        self.selected();b=self.board();n=len(self.transport.calls)
        for bad in (self.sign(owner='wrong-owner'), self.sign(revision='wrong-revision'),self.sign(scope='waypoint.calcom.read waypoint.other'),self.sign(appOnly=False),self.sign(aud='another-audience'),self.sign(expires=self.t),self.sign(expires=self.t+31),{**self.sign(),'mac':'0'*64}):
            self.assertEqual(b.read_board(bad),(DISCONNECTED,None))
        self.assertEqual(len(self.transport.calls),n)
        signed=self.sign();summary,rows=b.read_board(signed);self.assertEqual(summary['connection'],'connected');self.assertEqual(len(rows['calendars']),1)
        calls=self.transport.calls[n:];self.assertEqual([x[1] for x in calls],['/v2/me','/v2/calendars','/v2/calendars/busy-times','/v2/bookings','/v2/schedules/default'])
        self.assertEqual([v for k,v in calls[2][2] if k=='calendar'],['81,private@example.invalid']);self.assertTrue(all(x[0]=='GET' for x in calls));self.assertTrue(all(r['title']=='Cal.com booking' for r in rows['bookings']))
        for secret in (ACCESS,REFRESH,'private@example.invalid','private-profile@example.invalid','credentialId','meetingUrl'):
            self.assertNotIn(secret,json.dumps(rows))
        self.assertEqual(b.read_board(signed),(DISCONNECTED,None));self.assertEqual(len(self.transport.calls),n+5)
        self.assertEqual(self.board().read_board(signed),(DISCONNECTED,None));self.assertEqual(len(self.transport.calls),n+5)
    def test_selection_no_longer_provider_selected(self):
        self.selected();self.transport.data['/v2/calendars']['data']['connectedCalendars'][0]['calendars'][0]['isSelected']=False
        n=len(self.transport.calls);s,b=self.board().read_board(self.sign());self.assertEqual(s['connection'],'reauthorize');self.assertIsNone(b);self.assertEqual([x[1] for x in self.transport.calls[n:]],['/v2/me','/v2/calendars'])
    def test_refresh_once_before_board_and_private_output(self):
        self.selected();self.t+=1790;self.transport.answer=tok(access='synthetic-new-access',refresh='synthetic-new-refresh');n=len(self.transport.calls)
        s,b=self.board().read_board(self.sign());self.assertEqual(s['connection'],'connected');calls=self.transport.calls[n:]
        self.assertEqual(calls[0][0:2],('POST',TOKEN_PATH));self.assertEqual(json.loads(calls[0][4])['grant_type'],'refresh_token');self.assertTrue(all(x[3]['Authorization']=='Bearer synthetic-new-access' for x in calls[1:]))
    def test_uncertain_refresh_consumed_no_provider_reads_or_retry(self):
        self.selected();self.t+=1790;self.transport.answer=(503,b'provider unavailable');n=len(self.transport.calls)
        self.assertEqual(self.board().read_board(self.sign()),(DISCONNECTED,None));self.assertEqual(len(self.transport.calls),n+1);self.assertEqual(self.svc.status()['status'],'reauthorize');self.assertNotIn('tokens',self.vault.load())
        self.assertEqual(self.board().read_board(self.sign(nonce='synthetic-other-nonce')),(DISCONNECTED,None));self.assertEqual(len(self.transport.calls),n+1)
    def test_provider_401_invalidates_and_discards_prior_output(self):
        self.selected();self.transport.data['/v2/bookings']=(401,b'expired');s,b=self.board().read_board(self.sign());self.assertEqual(s['connection'],'reauthorize');self.assertIsNone(b);self.assertEqual(self.svc.status()['status'],'reauthorize');self.assertNotIn('tokens',self.vault.load())
    def test_local_revoke_removes_grant_and_approval_replay(self):
        self.selected();n=len(self.transport.calls);self.assertEqual(self.svc.revoke_local('approve-revocation-1'),{'status':'revoked'});self.assertNotIn('tokens',self.vault.load());self.assertNotIn('selected',self.vault.load());self.assertEqual(self.board().read_board({}),(DISCONNECTED,None));self.assertEqual(len(self.transport.calls),n)
        with self.assertRaises(Unavailable):self.svc.begin('approve-enroll-1','Europe/Berlin')
    def test_vault_mode_symlink_and_key_fail_closed(self):
        self.begin();os.chmod(self.vault.path,0o644)
        with self.assertRaises(Unavailable):self.vault.load()
        os.chmod(self.vault.path,0o600);other=EncryptedVault(self.path,b'X'*32,OWNER,fixture=True)
        with self.assertRaises(Unavailable):other.load()
        self.vault.path.unlink();self.vault.path.symlink_to(self.path/'nonexistent')
        with self.assertRaises(Unavailable):self.vault.load()
    def test_http_transport_refuses_unapproved_paths_before_network(self):
        for method,path in [('DELETE','/v2/bookings'),('GET','/v2/calendars/google/event/fictional'),('POST','/v2/bookings'),('GET','https://example.invalid'),('GET','/v2/calendars?unexpected=1')]:
            with self.assertRaises(Unavailable):CalHTTP().request(method,path,(),{},None,1,100)
    def test_profile_only_requires_separate_confirmation_before_calendar_inventory(self):
        self.grant();n=len(self.transport.calls)
        with self.assertRaises(Unavailable):self.svc.inventory('approve-inventory-1',17)
        self.assertEqual(len(self.transport.calls),n)
        profile=self.svc.account('approve-account-1');self.assertEqual(profile['status'],'confirm-account');self.assertEqual(profile['accountId'],17)
        self.assertEqual([x[1] for x in self.transport.calls[n:]],['/v2/me']);self.assertNotIn('choices',profile);self.assertEqual(self.svc.status()['status'],'account-confirmation-ready')
        n=len(self.transport.calls)
        for wrong in (18,True,None,'17'):
            with self.assertRaises(Unavailable):self.svc.inventory('approve-inventory-1',wrong)
        self.assertEqual(len(self.transport.calls),n)
        result=self.svc.inventory('approve-inventory-1',17);self.assertEqual(result['accountId'],17)
        self.assertEqual([x[1] for x in self.transport.calls[n:]],['/v2/me','/v2/calendars'])
        n=len(self.transport.calls)
        with self.assertRaises(Unavailable):self.svc.select('approve-selection-1',18,result['revision'],[1],True)
        self.assertEqual(len(self.transport.calls),n);self.assertEqual(self.svc.status()['status'],'inventory-ready')
        self.assertEqual(self.svc.select('approve-selection-1',17,result['revision'],[1],True),{'status':'ready','selectedCount':1})
    def test_account_switch_after_profile_only_denies_calendar_inventory(self):
        self.grant();self.svc.account('approve-account-1');n=len(self.transport.calls);self.transport.data['/v2/me']=success({'id':999})
        with self.assertRaises(Unavailable):self.svc.inventory('approve-inventory-1',17)
        self.assertEqual([x[1] for x in self.transport.calls[n:]],['/v2/me']);self.assertEqual(self.svc.status()['status'],'reauthorize');self.assertNotIn('tokens',self.vault.load())
    def test_expired_pending_requires_explicit_revoke_and_new_begin(self):
        q=self.begin();self.t+=601
        with self.assertRaises(Unavailable):self.svc.callback(state=q['state'][0],code=CODE)
        with self.assertRaises(Unavailable):self.svc.begin('approve-enroll-2','Europe/Berlin')
        self.assertEqual(self.transport.calls,[]);self.assertEqual(self.svc.revoke_local('approve-expired-revoke'),{'status':'revoked'})
        url=self.svc.begin('approve-enroll-2','Europe/Berlin');new=parse_qs(urlsplit(url).query)['state'][0];self.assertNotEqual(new,q['state'][0])
        with self.assertRaises(Unavailable):self.svc.callback(state=q['state'][0],code=CODE)
        self.assertEqual(self.transport.calls,[]);self.assertTrue(self.svc.callback(state=new,code=CODE));self.assertEqual(len(self.transport.calls),1)
    def test_provider_refusal_and_error_redirect_identically_without_leak_or_retry(self):
        lookup=lambda user:{'www-data':1001,'sidebar-apps-waypoint':1002}[user]
        state=self.begin()['state'][0]
        raw=('GET /calcom/oauth/callback?'+urlencode({'state':state,'error':'access_denied','error_description':'fictional private provider explanation'})+' HTTP/1.0\r\nHost: waypoint.403.wtf\r\n\r\n').encode()
        denial=handle(self.svc,'callback',1001,raw,lookup=lookup);self.assertEqual(denial,callback_response());self.assertNotIn(state.encode(),denial);self.assertNotIn(b'access_denied',denial);self.assertNotIn(b'fictional private',denial);self.assertEqual(self.transport.calls,[]);self.assertEqual(self.svc.status()['status'],'reauthorize')
        self.assertEqual(handle(self.svc,'callback',1001,raw,lookup=lookup),denial);self.assertEqual(self.transport.calls,[])
        q=parse_qs(urlsplit(self.svc.begin('approve-enroll-2','Europe/Berlin')).query);self.transport.answer=(503,b'fictional confidential upstream error');new=q['state'][0]
        callback=('GET /calcom/oauth/callback?'+urlencode({'state':new,'code':CODE})+' HTTP/1.0\r\nHost: waypoint.403.wtf\r\n\r\n').encode()
        self.assertEqual(handle(self.svc,'callback',1001,callback,lookup=lookup),denial);self.assertEqual(len(self.transport.calls),1);self.assertEqual(self.svc.status()['status'],'reauthorize')
        self.assertEqual(handle(self.svc,'callback',1001,callback,lookup=lookup),denial);self.assertEqual(len(self.transport.calls),1)
    def test_private_control_account_confirmation_required_exact_schema(self):
        lookup=lambda user:{'www-data':1001,'sidebar-apps-waypoint':1002}[user]
        self.grant();n=len(self.transport.calls)
        def command(uid,doc):return json.loads(handle(self.svc,'control',uid,canonical(doc)+b'\n',lookup=lookup))
        self.assertEqual(command(1001,{'action':'account','ownerApprovalRef':'approve-profile-1'}),{'status':'unavailable'});self.assertEqual(len(self.transport.calls),n)
        result=command(0,{'action':'account','ownerApprovalRef':'approve-profile-1'});self.assertEqual(result['accountId'],17);self.assertEqual(len(self.transport.calls),n+1)
        self.assertEqual(command(0,{'action':'inventory','ownerApprovalRef':'approve-inventory-1'}),{'status':'unavailable'});self.assertEqual(len(self.transport.calls),n+1)
        self.assertEqual(command(0,{'action':'inventory','ownerApprovalRef':'approve-inventory-1','confirmedAccountId':999}),{'status':'unavailable'});self.assertEqual(len(self.transport.calls),n+1)
        inv=command(0,{'action':'inventory','ownerApprovalRef':'approve-inventory-1','confirmedAccountId':17});self.assertEqual(len(inv['choices']),1);self.assertEqual(len(self.transport.calls),n+3)
        select={'action':'select','ownerApprovalRef':'approve-selection-1','inventoryRevision':inv['revision'],'ordinals':[1],'compoundReadApproved':True}
        self.assertEqual(command(0,select),{'status':'unavailable'});self.assertEqual(command(0,{**select,'confirmedAccountId':17}),{'status':'ready','selectedCount':1})
        self.assertEqual(len(self.transport.calls),n+3)
    def test_private_peers_and_strict_protocol(self):
        lookup=lambda user:{'www-data':1001,'sidebar-apps-waypoint':1002}[user]
        status=b'{"action":"status"}\n';self.assertEqual(json.loads(handle(self.svc,'control',1001,status,lookup=lookup)),{'status':'unavailable'});self.assertEqual(json.loads(handle(self.svc,'control',0,status,lookup=lookup))['status'],'disconnected')
        self.assertEqual(json.loads(handle(self.svc,'control',0,b'{"action":"status","extra":true}\n',lookup=lookup)),{'status':'unavailable'});self.assertEqual(json.loads(handle(self.svc,'control',0,b'{"action":"status","action":"begin"}\n',lookup=lookup)),{'status':'unavailable'})
        q=self.begin();state=q['state'][0];raw=('GET /calcom/oauth/callback?'+urlencode({'state':state,'code':CODE})+' HTTP/1.0\r\nHost: waypoint.403.wtf\r\n\r\n').encode()
        self.assertEqual(handle(self.svc,'callback',0,raw,lookup=lookup),callback_response());self.assertEqual(self.transport.calls,[])
        for invalid in (raw.replace(b'Host: waypoint.403.wtf',b'Host: other.invalid'),raw.replace(b'GET ',b'POST '),raw.replace(b'/calcom/oauth/callback',b'/calcom/other'),raw.replace(b'\r\n\r\n',b'\r\nContent-Length: 5\r\n\r\n'),raw.replace(b'?state=',b'?owner=other&state='),raw.replace(b'?state=',b'?state=repeat&state=')):
            self.assertEqual(handle(self.svc,'callback',1001,invalid,lookup=lookup),callback_response())
        self.assertEqual(self.transport.calls,[]);result=handle(self.svc,'callback',1001,raw,lookup=lookup);self.assertEqual(result,callback_response());self.assertNotIn(CODE.encode(),result);self.assertNotIn(state.encode(),result);self.assertIn(b'Cache-Control: no-store',result);self.assertIn(b'Referrer-Policy: no-referrer',result);self.assertTrue(result.startswith(b'HTTP/1.0 303 See Other'));self.assertIn(b'Location: '+RESULT_URL.encode()+b'\r\n',result);self.assertTrue(result.endswith(b'Content-Length: 0\r\n\r\n'));self.assertNotIn(b'?',result)
        self.assertEqual(handle(self.svc,'callback',1001,raw,lookup=lookup),callback_response());self.assertEqual(len(self.transport.calls),1)
class CallbackIngressFixtures(unittest.TestCase):
    """Isolated synthetic Nginx transport and deterministic policy checks."""
    @staticmethod
    def fragment():
        return (Path(__file__).resolve().parent/'deployment/nginx-callback.conf').read_text()

    def test_nginx_callback_policy_exact_normalization_and_no_incoming_headers(self):
        fragment=self.fragment()
        self.assertIn("location = /calcom/oauth/callback {",fragment)
        self.assertIn("location = /calcom/oauth/result {",fragment)
        self.assertIn("proxy_intercept_errors on;",fragment)
        self.assertIn("error_page 303 400 401 403 404 405 408 413 414 429 500 502 503 504 =303 "+RESULT_URL+";",fragment)
        self.assertIn("proxy_pass_request_headers off;",fragment)
        self.assertIn("proxy_pass_request_body off;",fragment)
        self.assertIn("proxy_set_header Host waypoint.403.wtf;",fragment)
        self.assertIn("proxy_set_header Connection close;",fragment)
        self.assertEqual(fragment.count("access_log off;"),2)
        self.assertEqual(fragment.count('add_header Cache-Control "no-store" always;'),2)
        self.assertEqual(fragment.count('add_header Referrer-Policy "no-referrer" always;'),2)

    @unittest.skipUnless(shutil.which("nginx") and os.geteuid()!=0,"Independent nonroot Nginx fixture binary required")
    def test_nginx_real_loopback_neutral_body_and_headers_no_provider(self):
        # No external network, credential, account, actual service or Nginx
        # config: only exact reviewed fragment plus synthetic socket path.
        # Use a short disposable path for AF_UNIX portability.
        with TemporaryDirectory(prefix="wpc-cb-",dir="/tmp") as folder:
            root=Path(folder)
            sock_path=root/"callback.sock"
            listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            listener.bind(str(sock_path));listener.listen(4);listener.settimeout(.2)
            stop=threading.Event();ready=threading.Event();seen=[];errors=[]
            def serve_fixture():
                ready.set()
                try:
                    while not stop.is_set():
                        try:conn,_=listener.accept()
                        except socket.timeout:continue
                        except OSError:
                            if stop.is_set():return
                            raise
                        with conn:
                            conn.settimeout(2);raw=b""
                            while not raw.endswith(b"\r\n\r\n") and len(raw)<8192:
                                part=conn.recv(4096)
                                if not part:break
                                raw+=part
                            seen.append((set(line.split(b":",1)[0].lower() for line in raw.split(b"\r\n")[1:] if b":" in line),
                                         parse_callback(raw)))
                            conn.sendall(callback_response())
                        return
                except Exception as e:
                    errors.append(type(e).__name__)
            worker=threading.Thread(target=serve_fixture,daemon=True)
            worker.start();self.assertTrue(ready.wait(1))
            with socket.socket() as probe:
                probe.bind(("127.0.0.1",0));port=probe.getsockname()[1]
            fragment=self.fragment().replace("/run/waypoint-calcom/callback.sock",str(sock_path))
            config=root/"nginx.conf"
            config.write_text(
                "worker_processes 1;\n"+"error_log "+str(root/"error.log")+" crit;\n"+
                "pid "+str(root/"nginx.pid")+";\nevents { worker_connections 32; }\nhttp {\n"+
                "client_body_temp_path "+str(root/"client_temp")+";\n"+
                "proxy_temp_path "+str(root/"proxy_temp")+";\n"+
                "fastcgi_temp_path "+str(root/"fastcgi_temp")+";\n"+
                "uwsgi_temp_path "+str(root/"uwsgi_temp")+";\n"+
                "scgi_temp_path "+str(root/"scgi_temp")+";\n"+
                "access_log "+str(root/"access.log")+";\nserver { listen 127.0.0.1:"+str(port)+
                "; server_name waypoint.403.wtf;\n"+fragment+"\n}\n}\n")
            nginx=shutil.which("nginx")
            command=[nginx,"-p",str(root),"-c",str(config)]
            process=None
            code="fixture-authorization-code";state="fixture-authorization-state"
            def request(path,headers=None):
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=4)
                try:
                    conn.request("GET",path,headers={"Host":"waypoint.403.wtf",**(headers or {})})
                    response=conn.getresponse()
                    h={k.lower():v for k,v in response.getheaders()}
                    data=response.read()
                    for secret in (code,state):
                        self.assertNotIn(secret.encode(),data)
                        self.assertNotIn(secret,h.get("location",""))
                    self.assertEqual(h.get("cache-control"),"no-store")
                    self.assertEqual(h.get("referrer-policy"),"no-referrer")
                    return response.status,h.get("location"),data
                finally:conn.close()
            try:
                subprocess.run(command+["-t"],check=True,capture_output=True,timeout=5)
                process=subprocess.Popen(command+["-g","daemon off;"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                for _ in range(30):
                    self.assertIsNone(process.poll())
                    try:
                        with socket.create_connection(("127.0.0.1",port),timeout=.15):break
                    except OSError:time.sleep(.1)
                else:self.fail("isolated Nginx never became ready")
                path="/calcom/oauth/callback?"+urlencode({"state":state,"code":code})
                normal=request(path,{"Cookie":"fictional=value","Authorization":"Bearer fictional",
                                     "Referer":"https://example.invalid/?value=fictional","X-Fictional":"fictional"})
                worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertFalse(errors)
                self.assertEqual(seen,[({b"host",b"connection"},{"state":state,"code":code,"denied":False})])
                listener.close()  # only synthetic upstream; exercise actual fallback
                failure=request(path)
                query=request("/calcom/oauth/result?"+urlencode({"code":code}))
                self.assertEqual(normal[:2],(303,RESULT_URL))
                self.assertGreater(len(normal[2]),0) # generic public Nginx redirect
                self.assertEqual(normal,failure)
                self.assertEqual(normal,query)
                status,location,body=request("/calcom/oauth/result")
                self.assertEqual((status,location),(200,None))
                self.assertIn(b"Return to Waypoint",body)
                self.assertEqual(len(seen),1) # no result/fallback provider service call
                for name in ("access.log","error.log"):
                    f=root/name
                    content=f.read_bytes() if f.exists() else b""
                    self.assertNotIn(code.encode(),content)
                    self.assertNotIn(state.encode(),content)
            finally:
                stop.set();listener.close();worker.join(1)
                if process is not None:
                    process.terminate()
                    try:process.wait(timeout=3)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=3)
if __name__=='__main__':unittest.main()
