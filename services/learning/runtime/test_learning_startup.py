"""Only synthetic startup policy/metadata and an isolated fictional owner store."""
from contextlib import closing,redirect_stderr
from dataclasses import replace
from io import StringIO
import json
import hashlib
import sqlite3
import os
from pathlib import Path
import runpy
import stat
import sys
from tempfile import TemporaryDirectory
from types import ModuleType,SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch
import learning_startup as startup
from learning_readonly import bind_learning_readonly, optional_learning_readonly
from learning_store import READ,WRITE,VerifiedOwnerContext,configured_learning,LearningError

POLICY={'schemaVersion':1,'mode':'read-only-v1','storagePath':str(startup.DB_PATH)}
RAW=json.dumps(POLICY,separators=(',',':')).encode()

def module(name,**fields):
    m=ModuleType(name);m.__dict__.update(fields);return m

class StartupTest(TestCase):
    def test_absent_default_off_does_not_probe_storage(self):
        validate=Mock(side_effect=AssertionError('unexpected storage access'))
        self.assertIsNone(startup.configured_learning_path(read_policy=lambda:None,validate_storage=validate))
        validate.assert_not_called()

    def test_exact_reviewed_policy_selects_only_fixed_path(self):
        validate=Mock(return_value=True)
        self.assertEqual(startup.configured_learning_path(read_policy=lambda:RAW,validate_storage=validate),startup.DB_PATH)
        validate.assert_called_once_with(startup.DB_PATH)

    def test_invalid_policy_never_calls_storage(self):
        variants=[b'{}', b'', b'\xff', b'x'*(startup.POLICY_LIMIT+1),
          RAW.replace(b'"schemaVersion":1',b'"schemaVersion":true'),
          RAW.replace(b'"schemaVersion":1',b'"schemaVersion":1,"schemaVersion":1'),
          RAW.replace(b'read-only-v1',b'write-v1'),
          RAW.replace(str(startup.DB_PATH).encode(),b'/var/lib/waypoint-progress/progress.sqlite'),
          RAW[:-1]+b',"extra":true}',RAW[:-1]+b',"storagePath":"/tmp/x"}',b'[]']
        for raw in variants:
            with self.subTest(raw_index=variants.index(raw)):
                validate=Mock(return_value=True)
                with self.assertRaisesRegex(startup.LearningStartupError,'^Learning startup unavailable$'):
                    startup.configured_learning_path(read_policy=lambda:raw,validate_storage=validate)
                validate.assert_not_called()

    def test_missing_untrusted_or_uncertain_storage_rejected(self):
        for exc in (FileNotFoundError('fixture private path'),PermissionError('fixture private path'),startup.LearningStartupError()):
            with self.assertRaisesRegex(startup.LearningStartupError,'^Learning startup unavailable$'):
                startup.configured_learning_path(read_policy=lambda:RAW,validate_storage=Mock(side_effect=exc))
        for result in (False,None,1):
            with self.assertRaises(startup.LearningStartupError):
                startup.configured_learning_path(read_policy=lambda:RAW,validate_storage=Mock(return_value=result))

    def test_root_policy_metadata_is_exact(self):
        group=1234;directory=SimpleNamespace(st_mode=stat.S_IFDIR|0o750,st_uid=0,st_gid=group)
        file=SimpleNamespace(st_mode=stat.S_IFREG|0o640,st_uid=0,st_gid=group,st_nlink=1,st_size=len(RAW))
        self.assertTrue(startup._policy_dir_ok(directory,group));self.assertTrue(startup._policy_file_ok(file,group))
        for field,value in [('st_mode',stat.S_IFDIR|0o770),('st_uid',1),('st_gid',2)]:
            self.assertFalse(startup._policy_dir_ok(SimpleNamespace(**{**vars(directory),field:value}),group))
        for field,value in [('st_mode',stat.S_IFLNK|0o777),('st_mode',stat.S_IFREG|0o644),('st_uid',1),('st_gid',2),('st_nlink',2),('st_size',0),('st_size',513)]:
            self.assertFalse(startup._policy_file_ok(SimpleNamespace(**{**vars(file),field:value}),group))

    def test_fixed_descriptor_walk_absence_and_valid_fixture(self):
        group=1234;root=SimpleNamespace(st_mode=stat.S_IFDIR|0o755,st_uid=0,st_gid=0)
        directory=SimpleNamespace(st_mode=stat.S_IFDIR|0o750,st_uid=0,st_gid=group)
        file=SimpleNamespace(st_mode=stat.S_IFREG|0o640,st_uid=0,st_gid=group,st_nlink=1,st_size=len(RAW),st_dev=1,st_ino=2,st_mtime_ns=3,st_ctime_ns=4)
        for absent in ('directory','file',None):
            with self.subTest(absent=absent):
                ops=[10,FileNotFoundError()] if absent=='directory' else [10,11,FileNotFoundError()] if absent=='file' else [10,11,12]
                with patch.object(startup.os,'geteuid',return_value=123),patch.object(startup.os,'getegid',return_value=group),patch.object(startup.os,'open',side_effect=ops) as opened,patch.object(startup.os,'fstat',side_effect=lambda fd:{10:root,11:directory,12:file}[fd]),patch.object(startup.os,'read',return_value=RAW) as read,patch.object(startup.os,'close') as close:
                    self.assertEqual(startup._read_policy(),None if absent else RAW)
                    self.assertEqual(opened.call_args_list[0].args,('/etc',startup._DIR_FLAGS))
                    self.assertEqual(opened.call_args_list[1].kwargs,{'dir_fd':10})
                    if absent!='directory':self.assertEqual(opened.call_args_list[2].args,('read-only.json',startup._FILE_FLAGS));self.assertEqual(opened.call_args_list[2].kwargs,{'dir_fd':11})
                    self.assertEqual(read.call_count,0 if absent else 1)
                    self.assertEqual(close.call_count,1 if absent=='directory' else 2 if absent=='file' else 3)

    def test_existing_private_storage_metadata_and_owner_read_binding(self):
        with TemporaryDirectory() as name:
            directory=Path(name).resolve();directory.chmod(0o700)
            target=directory/'learning.sqlite';target.touch(mode=0o600)
            self.assertTrue(startup._validate_storage(target))
            target.chmod(0o640)
            with self.assertRaises(startup.LearningStartupError):startup._validate_storage(target)
            target.chmod(0o600);alias=directory/'alias';alias.symlink_to(target)
            with self.assertRaises(startup.LearningStartupError):startup._validate_storage(alias)
            with self.assertRaises(startup.LearningStartupError):startup._validate_storage(directory/'absent.sqlite')
            # Do not invoke a production path or live auth context. Use the
            # existing real store/binding with fictional owner A and B only.
            a=VerifiedOwnerContext('fake-owner-a','fake-session-a',frozenset((READ,WRITE)),True,True,True,False,'mcp-bearer')
            b=replace(a,owner_ref='fake-owner-b',session_ref='fake-session-b')
            store=configured_learning(target,trusted_owner_context_available=True)
            for owner,title in ((a,'Fictional A'),(b,'Fictional B')):
                req='request-'+owner.owner_ref;payload={'title':title};prepared=store.prepare(owner,'create_folder',payload,req);store.commit(owner,'create_folder',payload,req,prepared['confirmation'])
            current=[replace(a,scopes=frozenset((READ,)),explicit_user_submit=False)]
            binding=bind_learning_readonly(target,verified_context_supplier=lambda:current[0])
            self.assertEqual([row['title'] for row in binding.list()['folders']],['Fictional A'])
            current[0]=replace(b,scopes=frozenset((READ,)),explicit_user_submit=False)
            self.assertEqual([row['title'] for row in binding.list()['folders']],['Fictional B'])
            self.assertFalse(hasattr(binding,'prepare'));self.assertFalse(hasattr(binding,'commit'))
            current[0]=None;self.assertEqual(binding.list()['status'],'unavailable')

    def test_existing_only_sqlite_mount_integrity_and_generic_optional_hold(self):
        # Essential integrity diagnostic: no user DB, credential, provider or
        # network. Writer construction is solely to seed a fictional fixture.
        with TemporaryDirectory() as name:
            directory=Path(name).resolve();directory.chmod(0o700)
            ctx=VerifiedOwnerContext('fake-a','fake-session',frozenset((READ,WRITE)),True,True,True,False,'mcp-bearer')
            readonly=replace(ctx,scopes=frozenset((READ,)),explicit_user_submit=False)
            current=[readonly]
            target=directory/'fictional?#.sqlite'
            store=configured_learning(target,trusted_owner_context_available=True)
            payload={'title':'Fictional course folder'};req='fictional-request';prep=store.prepare(ctx,'create_folder',payload,req);store.commit(ctx,'create_folder',payload,req,prep['confirmation'])
            other=replace(ctx,owner_ref='fake-b',session_ref='fake-other-session');payload={'title':'Fictional other owner'};req='fictional-other-request';prep=store.prepare(other,'create_folder',payload,req);store.commit(other,'create_folder',payload,req,prep['confirmation'])
            def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
            before=digest(target);files_before={x.name for x in directory.iterdir()};trace=[]
            actual_connect=sqlite3.connect
            def connect(*args,**kwargs):
                self.assertEqual(args,(target.as_uri()+'?mode=ro',));self.assertIs(kwargs['uri'],True)
                db=actual_connect(*args,**kwargs);db.set_trace_callback(trace.append);return db
            with patch('learning_readonly.sqlite3.connect',side_effect=connect) as read_connect:
                binding=bind_learning_readonly(target,verified_context_supplier=lambda:current[0])
                self.assertEqual(read_connect.call_count,1)
                self.assertTrue(any('sqlite_schema' in sql for sql in trace));self.assertFalse(any('FROM learning_folders' in sql or 'FROM learning_items' in sql for sql in trace))
                current[0]=None;self.assertEqual(binding.list()['reason'],'unauthorized');self.assertEqual(read_connect.call_count,1)
                current[0]=ctx;self.assertEqual(binding.list()['reason'],'unauthorized');self.assertEqual(read_connect.call_count,1)
                current[0]=readonly;self.assertEqual([f['title'] for f in binding.list()['folders']],['Fictional course folder']);self.assertEqual(read_connect.call_count,2)
                current[0]=replace(other,scopes=frozenset((READ,)),explicit_user_submit=False);self.assertEqual([f['title'] for f in binding.list()['folders']],['Fictional other owner']);self.assertEqual(read_connect.call_count,3)
                self.assertFalse(hasattr(binding,'prepare'));self.assertFalse(hasattr(binding,'commit'))
                self.assertFalse(any(sql.lstrip().upper().startswith(('CREATE ','INSERT ','UPDATE ','DELETE ','ALTER ','DROP ')) for sql in trace))
            self.assertEqual(digest(target),before);self.assertEqual({x.name for x in directory.iterdir()},files_before)
            absent=directory/'absent.sqlite';empty=directory/'empty.sqlite';empty.touch(mode=0o600)
            unrelated=directory/'unrelated.sqlite';unrelated.touch(mode=0o600)
            with closing(actual_connect(unrelated)) as db:db.execute('CREATE TABLE unrelated (id INTEGER)');db.commit()
            wal=directory/'wal-format.sqlite';bytes_=bytearray(target.read_bytes());bytes_[18:20]=b'\x02\x02';wal.write_bytes(bytes_);wal.chmod(0o600)
            invalid=[empty,unrelated,wal];hashes={f:digest(f) for f in invalid}
            for file in [absent,*invalid]:
                self.assertIsNone(optional_learning_readonly(file,verified_context_supplier=lambda:readonly))
            self.assertFalse(absent.exists());self.assertTrue(all(digest(f)==hashes[f] for f in invalid))
            sidecar=target.with_name(target.name+'-journal');sidecar.touch(mode=0o600)
            self.assertIsNone(optional_learning_readonly(target,verified_context_supplier=lambda:readonly));self.assertTrue(sidecar.exists());sidecar.unlink()
            with closing(actual_connect(target)) as locked:
                locked.execute('BEGIN EXCLUSIVE')
                self.assertIsNone(optional_learning_readonly(target,verified_context_supplier=lambda:readonly))
                locked.rollback()
            self.assertEqual(digest(target),before)

    def test_entrypoint_handles_off_valid_and_invalid_without_listening(self):
        here=Path(__file__).resolve();entry=here.with_name('serve_systemd.py')
        if not entry.is_file():entry=here.parents[2]/'sync/runtime/serve_systemd.py'
        self.assertTrue(entry.is_file())
        for selected in (None,startup.DB_PATH,startup.LearningStartupError()):
            with self.subTest(selected=type(selected).__name__):
                fakebuild=Mock(return_value=object());fakerun=Mock();fakepath=Mock(side_effect=selected if isinstance(selected,Exception) else None,return_value=None if isinstance(selected,Exception) else selected)
                stubs={'uvicorn':module('uvicorn',run=fakerun),'server':module('server',build=fakebuild),'systemd_credentials':module('systemd_credentials',app_token=Mock(return_value='fictional-internal-token')),'reminders_socket':module('reminders_socket',configured_scope=Mock(return_value=None)),'learning_startup':module('learning_startup',configured_learning_path=fakepath,LearningStartupError=startup.LearningStartupError)}
                log=StringIO()
                with patch.dict(sys.modules,stubs),redirect_stderr(log):runpy.run_path(str(entry),run_name='__main__')
                fakepath.assert_called_once_with();fakebuild.assert_called_once();fakerun.assert_called_once()
                args,kwargs=fakebuild.call_args
                self.assertEqual(args,(b'fictional-internal-token',));self.assertEqual(kwargs['learning_path'],None if isinstance(selected,Exception) else selected)
                self.assertEqual(kwargs['progress_path'],'/var/lib/waypoint-progress/progress.sqlite');self.assertFalse(kwargs['authorized_reminders_socket']);self.assertIsNone(kwargs['selected_reminders_scope'])
                self.assertEqual(log.getvalue(),'Waypoint Learning read-only startup unavailable; disabled.\n' if isinstance(selected,Exception) else '')
