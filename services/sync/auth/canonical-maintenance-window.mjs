// Fixed nonsecret root-operator maintenance window. Source-only integration.
// No lock acquisition, config writes, admin endpoint, public client data or
// secret projection: the existing root operator holds the authoritative lock.
import {createHash} from 'node:crypto';
import {constants,openSync,closeSync,fstatSync,lstatSync,readSync,readFileSync,readdirSync,realpathSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {performance} from 'node:perf_hooks';
const BASE='e8f741312d11de8099267aff8cd7f0e13251deb18dcd211384287e73c07cdcd1';
const DEPS='731cefb4c07180915a04bbfb3e3dc4533cdd5f59a97d7a76ade301e6e4cc89dc';
export const WINDOW_FORMAT='waypoint-canonical-owner-window-v1';
const LOCK='/run/lock/waypoint-source-deploy.lock', CRED_DIR='/run/credentials/waypoint-auth.service';
const WINDOW='canonical-maintenance-window.json';
const ROOT='/opt/waypoint-native-auth-releases/';
const LIMIT_MS=15*60*1000;
const DENIED='Canonical owner maintenance window unavailable';
function require(ok){if(!ok)throw Error(DENIED);}
const hex=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
const decimal=value=>typeof value==='string'&&/^(?:0|[1-9][0-9]{0,24})$/.test(value);
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const equalKeys=(obj,keys)=>obj&&Object.getPrototypeOf(obj)===Object.prototype&&Object.keys(obj).sort().join('\0')===[...keys].sort().join('\0');
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const sorted=value=>Array.isArray(value)?value.map(sorted):value&&typeof value==='object'?Object.fromEntries(Object.keys(value).sort().map(k=>[k,sorted(value[k])])):value;
export const canonicalWindowBytes=value=>Buffer.from(JSON.stringify(sorted(value))+'\n');
// Fixed production source inventory; independent review/tests/docs are not installed.
export const MAINTENANCE_SOURCE_FILES=Object.freeze([
 'browser.bundle.js','canonical-introspector-provisioning.mjs','canonical-maintenance-owner-action.mjs',
 'canonical-maintenance-window.mjs','cimd-consent-lifecycle.mjs','enrollment.mjs','http-adapter.mjs','issuer.mjs',
 'mcp-gateway.mjs','native-apple-activation.mjs','native-apple-approve-link.py','native-apple-client.mjs',
 'native-apple-composition.mjs','native-apple-policy.mjs','native-apple-route.mjs','native-apple-store.mjs',
 'native-widget-verifier.mjs','package-lock.json','package.json','pages.mjs','service.mjs','widget-gateway.mjs','widget-reader.mjs'
].sort());
export function sourceManifestDigest(dir,ownerUid=0){
  const d=lstatSync(dir);require(realpathSync(dir)===dir&&d.isDirectory()&&d.uid===ownerUid&&!(d.mode&0o022));
  const names=readdirSync(dir).sort();
  require(names.join('\0')===[...MAINTENANCE_SOURCE_FILES,'node_modules'].sort().join('\0'));
  const modules=lstatSync(join(dir,'node_modules'));require(modules.isDirectory()&&modules.uid===ownerUid&&!(modules.mode&0o022));
  const entries=[];
  for(const name of MAINTENANCE_SOURCE_FILES){
    const path=join(dir,name);const before=lstatSync(path);
    require(before.isFile()&&before.uid===ownerUid&&!(before.mode&0o022)&&before.nlink===1&&before.size>0&&before.size<=1048576);
    const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK|constants.O_CLOEXEC);
    try{const s=fstatSync(fd);require(s.isFile()&&s.dev===before.dev&&s.ino===before.ino&&s.size===before.size&&s.uid===ownerUid&&!(s.mode&0o022));
      const raw=readFileSync(fd);require(raw.length===s.size);entries.push(sha(raw)+'  '+name+'\n');
    }finally{closeSync(fd);}
  }
  return sha(Buffer.from(entries.join('')));
}
function readRootCredential(name,limit){
  require(name===WINDOW||name==='config.json');
  const parent=lstatSync(CRED_DIR);require(realpathSync(CRED_DIR)===CRED_DIR&&parent.isDirectory()&&parent.uid===0&&(parent.mode&0o777)===0o550);
  const path=join(CRED_DIR,name);const before=lstatSync(path);
  require(before.isFile()&&before.uid===0&&(before.mode&0o777)===0o440&&before.size>0&&before.size<=limit);
  const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK|constants.O_CLOEXEC);
  try{const st=fstatSync(fd);require(st.isFile()&&st.dev===before.dev&&st.ino===before.ino&&st.uid===0&&(st.mode&0o777)===0o440&&st.size===before.size);
    const raw=readFileSync(fd);require(raw.length===st.size);return raw;
  }finally{closeSync(fd);}
}
export function offConfigProjection(raw,effective){
  require(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=8192);
  const value=JSON.parse(raw.toString('utf8'));require(value&&Object.getPrototypeOf(value)===Object.prototype);
  // Existing reviewed root operator strict duplicate-key check is mandatory
  // on backing+loaded bytes. No raw settings ever leave this projection.
  for(const o of [value,effective]){
    require(o&&Object.getPrototypeOf(o)===Object.prototype);
    for(const k of ['canonicalMcpEnabled','canonicalChatgptCimdEnabled','localEnrollment','codexEnrollment'])require(!own(o,k)||o[k]===false);
    for(const k of ['canonicalMcpClientId','canonicalMcpRedirectURI','canonicalCimdIntrospectionClientId','canonicalCimdIntrospectionClientSecret'])require(!own(o,k));
  }
  return Object.freeze({protectedConfigSha256:sha(raw),canonicalMcpEnabled:own(value,'canonicalMcpEnabled')?'false':'absent',
    canonicalChatgptCimdEnabled:own(value,'canonicalChatgptCimdEnabled')?'false':'absent'});
}
export function kernelLockPresent(text,device,inode,pid){
  require(typeof text==='string'&&text.length<=1048576&&decimal(device)&&decimal(inode)&&Number.isSafeInteger(pid)&&pid>0);
  const dev=BigInt(device),ino=BigInt(inode);
  // Linux dev_t encoding; proc locks displays hexadecimal major/minor.
  const major=((dev>>8n)&0xfffn)|((dev>>32n)&0xfffff000n);
  const minor=(dev&0xffn)|((dev>>12n)&0xffffff00n);
  let found=0,valid=false;
  for(const line of text.split('\n')){
    const fields=line.trim().split(/\s+/),a=fields.find(x=>/^[0-9a-fA-F]+:[0-9a-fA-F]+:[0-9]+$/.test(x));
    if(!a)continue;
    const [m,n,i]=a.split(':');if(BigInt('0x'+m)!==major||BigInt('0x'+n)!==minor||BigInt(i)!==ino)continue;
    found++;
    if(fields.length===8&&fields[1]==='FLOCK'&&fields[2]==='ADVISORY'&&fields[3]==='WRITE'&&fields[4]===String(pid)&&fields[5]===a&&fields[6]==='0'&&fields[7]==='EOF')valid=true;
  }
  return found===1&&valid;
}
function fixedLockPresent(lock){
  const parent=lstatSync(dirname(LOCK));require(realpathSync(dirname(LOCK))===dirname(LOCK)&&parent.isDirectory()&&parent.uid===0&&(parent.mode&0o7777)===0o1777);
  const s=lstatSync(LOCK,{bigint:true});require(s.isFile()&&s.uid===0n&&(s.mode&0o777n)===0o600n&&s.nlink===1n&&String(s.dev)===lock.device&&String(s.ino)===lock.inode);
  const pid=lstatSync('/proc/'+lock.ownerPid);require(pid.isDirectory()&&pid.uid===0);
  // Match nonsecret process start ticks as well as lock owner PID, so a
  // reused PID cannot accidentally extend an expired/dead operator window.
  const statText=readFileSync('/proc/'+lock.ownerPid+'/stat','utf8');
  require(statText.length<=8192);const end=statText.lastIndexOf(')');
  require(end>0&&statText.slice(0,statText.indexOf(' '))===String(lock.ownerPid)&&
    statText.slice(end+1).trim().split(/\s+/)[19]===lock.ownerStartTicks);
  const fd=openSync('/proc/locks',constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_CLOEXEC);
  let text;try{const buf=Buffer.alloc(1048577);let total=0;
    for(;;){const n=readSync(fd,buf,total,buf.length-total,null);if(n===0)break;total+=n;require(total<buf.length);}
    text=buf.subarray(0,total).toString('ascii');}finally{closeSync(fd);}
  const after=lstatSync(LOCK,{bigint:true});return after.dev===s.dev&&after.ino===s.ino&&kernelLockPresent(text,lock.device,lock.inode,lock.ownerPid);
}
function checkedProjection(raw){
  require(Buffer.isBuffer(raw)&&raw.length>0&&raw.length<=8192);
  const v=JSON.parse(raw.toString('utf8'));require(canonicalWindowBytes(v).equals(raw));
  require(equalKeys(v,['format','baseOffProfile','maintenanceSourceSha256','dependencyTreeSha256','protectedConfigSha256','windowId',
    'operation','reviewedReceiptSha256','issuedAtMs','expiresAtMs','lock','noOtherPendingConfirmed'])&&v.format===WINDOW_FORMAT&&v.baseOffProfile===BASE&&
    v.dependencyTreeSha256===DEPS&&hex(v.maintenanceSourceSha256)&&hex(v.protectedConfigSha256)&&
    typeof v.windowId==='string'&&/^[a-f0-9]{32}$/.test(v.windowId)&&v.noOtherPendingConfirmed===true&&
    ((v.operation==='provision'&&v.reviewedReceiptSha256===null)||(v.operation==='proposal'&&hex(v.reviewedReceiptSha256)))&&
    Number.isSafeInteger(v.issuedAtMs)&&Number.isSafeInteger(v.expiresAtMs)&&v.expiresAtMs>v.issuedAtMs&&(v.expiresAtMs-v.issuedAtMs)<=LIMIT_MS&&
    equalKeys(v.lock,['device','inode','ownerPid','ownerStartTicks'])&&decimal(v.lock.device)&&decimal(v.lock.inode)&&decimal(v.lock.ownerStartTicks)&&
    Number.isSafeInteger(v.lock.ownerPid)&&v.lock.ownerPid>0);
  return Object.freeze({...v,lock:Object.freeze({...v.lock})});
}
// Data-only testable controller; production entry below supplies only fixed
// trusted observations, never request/user-input/time/guard callbacks.
export function createWindowController({raw,observeRaw,observeConfig,observeSource,observeLock,now=Date.now,mono=()=>performance.now()}){
  const v=checkedProjection(raw);const rawSha=sha(raw),initial=now(),monoInitial=mono();
  require(initial>=v.issuedAtMs&&initial<v.expiresAtMs&&Number.isFinite(monoInitial));
  const monoDeadline=monoInitial+(v.expiresAtMs-initial);let consumed=false;
  function guard(){
    require(!consumed);
    const wall=now(),elapsed=mono();
    require(Number.isFinite(wall)&&Number.isFinite(elapsed)&&wall>=v.issuedAtMs&&wall<v.expiresAtMs&&elapsed>=monoInitial&&elapsed<monoDeadline);
    require(sha(observeRaw())===rawSha&&observeSource()===v.maintenanceSourceSha256&&observeLock(v.lock)===true);
    const p=observeConfig();
    require(p.protectedConfigSha256===v.protectedConfigSha256&&['absent','false'].includes(p.canonicalMcpEnabled)&&['absent','false'].includes(p.canonicalChatgptCimdEnabled));
    return Object.freeze({sourceProfile:BASE,protectedConfigSha256:p.protectedConfigSha256,canonicalMcpEnabled:p.canonicalMcpEnabled,
      canonicalChatgptCimdEnabled:p.canonicalChatgptCimdEnabled,maintenanceLockHeld:true,noOtherPendingConfirmed:true});
  }
  guard();
  return Object.freeze({operation:v.operation,reviewedReceiptSha256:v.reviewedReceiptSha256,windowId:v.windowId,guard,
    consume(){consumed=true;},isOpen(){try{guard();return true;}catch{return false;}}});
}
// Fixed actual service-only entry. Absent credential is ordinary OFF/closed.
// Never grant authority from a boolean or arbitrary input/request.
export function openCanonicalMaintenanceWindow(effective){
  const raw=readRootCredential(WINDOW,8192),v=checkedProjection(raw);
  const directory=dirname(fileURLToPath(import.meta.url));require(directory===ROOT+v.maintenanceSourceSha256.slice(0,12)+'/auth');
  for(const p of [dirname(directory),ROOT.slice(0,-1)]){const s=lstatSync(p);require(realpathSync(p)===p&&s.isDirectory()&&s.uid===0&&!(s.mode&0o022));}
  return createWindowController({raw,observeRaw:()=>readRootCredential(WINDOW,8192),
    observeConfig:()=>offConfigProjection(readRootCredential('config.json',8192),effective),
    observeSource:()=>sourceManifestDigest(directory),observeLock:fixedLockPresent});
}
