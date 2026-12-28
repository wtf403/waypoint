import {useEffect,useId,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Input} from '@openai/apps-sdk-ui/components/Input';
import {fictionalLearningLibrary,learningTitle,learningUrl,linkHost,createLearningRequest,type LearningFolder,type LearningItem,type LearningItemKind,type LearningLibrary,type LearningSnapshot,type LearningCreateRequest,type LearningProposal} from './learning-contract';
import {findLearning} from './learning-search';
import {displayLearningDate,isDriveLink,notebookCoursesByDate,type NotebookCourse,type NotebookLearningProjection,type ReadSelectedNotebooks} from './learning-notebook';
import './learning.css';
const reviewProviderUI=import.meta.env.WAYPOINT_OPTIONAL_UI!=='off';

function Icon({name}:{name:'folder'|'course'|'link'|'notebook'|'drive'|'plus'|'chevron'|'back'}){
  const paths={
    folder:<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>,
    course:<><path d="m2 9 10-5 10 5-10 5Z"/><path d="M6 11v6c3.4 2.6 8.6 2.6 12 0v-6"/></>,
    notebook:<><rect x="5" y="3" width="15" height="18" rx="2"/><path d="M9 3v18M12 8h5M12 11h5M12 14h4"/></>,
    drive:<><path d="M4 3h10l6 6v12H4Z M14 3v6h6M8 13h8M8 17h6"/></>,
    link:<><path d="m10 13 4-4M8 15l-1 1a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0M16 9l1-1a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0" transform="rotate(-4 12 12)"/></>,
    plus:<path d="M12 5v14M5 12h14"/>,
    chevron:<path d="m10 6 6 6-6 6"/>,
    back:<path d="m14 6-6 6 6 6"/>,
  };
  return <svg className={'learning-icon learning-icon-'+name} aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}
// Local monochrome covers, not fetched previews or generated account imagery.
function Cover({kind}:{kind:'folder'|'course'|'link'|'drive'|'notebook'}){
  return <span className={'learning-cover learning-cover-'+kind} aria-hidden="true"><Icon name={kind}/></span>;
}
function FolderRow({folder,count,onOpen}:{folder:LearningFolder;count:number;onOpen:()=>void}){
  return <Button variant="ghost" color="secondary" className="learning-folder-row" onClick={onOpen}>
    <Cover kind="folder"/>
    <span className="learning-row-main"><strong>{folder.title}</strong><span>{count===1?'1 item':count+' items'}</span></span>
    <Icon name="chevron"/>
  </Button>;
}
function ItemRow({item,folder}:{item:LearningItem;folder?:string}){
  const drive=isDriveLink(item.url);
  return <li className="learning-source">
    <details><summary className="learning-item-row" aria-label={`Details for ${item.title}`}>
      <Cover kind={item.kind==='course'?'course':drive?'drive':'link'}/>
      <span className="learning-item-caption"><strong>{item.title}</strong><span>{folder?folder+' · ':''}{item.kind==='course'?'Course':drive?'Google Drive':'Link'}</span><span className="learning-host">{linkHost(item.url)}</span></span>
      <Icon name="chevron"/>
    </summary>
    <div className="learning-destination"><span>Source URL</span><code dir="ltr">{item.url}</code></div></details>
  </li>;
}
function NotebookCard({course}:{course:NotebookCourse}){
  const date=course.createdAt&&displayLearningDate(course.createdAt);
  return <li className="learning-notebook-card">
    <Cover kind="notebook"/>
    <div className="learning-notebook-caption"><strong>{course.title??'Untitled notebook'}</strong>
      <span>{course.sourceCount}{course.sourceCountTruncated?'+':''} {course.sourceCount===1&&!course.sourceCountTruncated?'source':'sources'}{date&&<> · <time dateTime={course.createdAt!}>{date}</time></>}</span>
      {course.openUrl&&<details className="learning-notebook-link"><summary>Notebook link</summary><code dir="ltr">{course.openUrl}</code></details>}
    </div>
  </li>;
}
function NotebookSnapshot({projection}:{projection?:NotebookLearningProjection}){
  const [,redraw]=useState(0);
  useEffect(()=>{
    if(projection?.status!=='ready')return;
    const timer=window.setTimeout(()=>redraw(v=>v+1),Math.max(0,Math.ceil(projection.expiresAt-performance.now())));
    return()=>window.clearTimeout(timer);
  },[projection]);
  const ready=projection?.status==='ready'&&projection.expiresAt>performance.now()?projection:undefined;
  return <section className="learning-notebooks" aria-label="NotebookLM">
    <div className="learning-section-title"><h3>NotebookLM</h3>{!ready&&<span className="learning-muted" role="status">{projection?.status==='unavailable'||projection?.status==='ready'?'Unavailable':'Not connected'}</span>}</div>
    {ready&&<>{ready.courses.length?<ul className="learning-notebook-grid" aria-label="Notebooks by creation date">{notebookCoursesByDate(ready.courses).map(c=><NotebookCard key={c.id} course={c}/>)}</ul>:<p className="learning-no-items">No selected notebooks.</p>}</>}
  </section>;
}
function NotebookSection({projection,readNotebook}:{projection?:NotebookLearningProjection;readNotebook?:ReadSelectedNotebooks}){
  const [selection,setSelection]=useState<NotebookLearningProjection>(),[loading,setLoading]=useState(false);
  const [,redraw]=useState(0);const generation=useRef(0);
  const value=selection??projection;
  useEffect(()=>()=>{generation.current++},[]);
  useEffect(()=>{
    if(value?.status!=='ready')return;
    const timer=window.setTimeout(()=>{if(selection?.status==='ready')setSelection({status:'unavailable'});else redraw(v=>v+1)},Math.max(0,Math.ceil(value.expiresAt-performance.now())));
    return()=>window.clearTimeout(timer);
  },[value,selection]);
  const ready=value?.status==='ready'&&value.expiresAt>performance.now()?value:undefined;
  const show=async()=>{
    if(!reviewProviderUI||!readNotebook||loading)return;
    const gen=++generation.current;setSelection(undefined);setLoading(true);
    let reply:NotebookLearningProjection={status:'unavailable'};
    try{reply=await readNotebook()}catch{}
    if(gen===generation.current){setSelection(reply);setLoading(false)}
  };
  return <section className="learning-notebooks" aria-label="NotebookLM">
    <div className="learning-section-title"><h3>NotebookLM</h3>{!ready&&<span className="learning-muted" role="status">{loading?'Loading…':value?.status==='unavailable'||value?.status==='ready'?'Unavailable':'Not connected'}</span>}</div>
    {reviewProviderUI&&!ready&&readNotebook&&<Button type="button" variant="ghost" color="secondary" className="learning-notebook-read" disabled={loading}
      onClick={e=>{if(e.nativeEvent.isTrusted)void show()}}>{loading?'Loading notebooks…':value?.status==='unavailable'||value?.status==='ready'?'Try again':'Show selected notebooks'}</Button>}
    {ready&&<>{ready.courses.length?<ul className="learning-notebook-grid" aria-label="Notebooks by creation date">{notebookCoursesByDate(ready.courses).map(c=><NotebookCard key={c.id} course={c}/>)}</ul>:<p className="learning-no-items">No selected notebooks.</p>}</>}
  </section>;
}
type FormMode='folder'|'item';
function CreateForm({mode,demo,onCancel,onCreate}:{mode:FormMode;demo:boolean;onCancel:()=>void;onCreate:(name:string,url?:string,kind?:LearningItemKind)=>string|null}){
  const id=useId(),[name,setName]=useState(''),[url,setUrl]=useState(''),[kind,setKind]=useState<LearningItemKind>('link'),[error,setError]=useState('');
  const submit=()=>{
    const n=learningTitle(name,mode==='folder'?80:120);
    if(n===null){setError('Enter a name.');return;}
    const u=mode==='item'?learningUrl(url):undefined;
    if(mode==='item'&&u===null){setError('Enter a full HTTPS link.');return;}
    const issue=onCreate(n,u??undefined,mode==='item'?kind:undefined);
    if(issue)setError(issue);
  };
  return <form className="learning-form" aria-label={mode==='folder'?(demo?'Create example folder':'Create folder'):(demo?'Add example item':'Add course or link')} noValidate onSubmit={event=>event.preventDefault()} onKeyDown={event=>{
    if(event.key==='Enter'&&event.target instanceof HTMLInputElement&&event.nativeEvent.isTrusted){event.preventDefault();submit();}
  }}>
    {mode==='item'&&<div className="learning-kind-controls" role="group" aria-label="Item type">
      {(['link','course'] as const).map(k=><Button key={k} type="button" variant={kind===k?'soft':'ghost'} color="secondary"
        aria-pressed={kind===k} onClick={()=>setKind(k)}>{k==='link'?'Link':'Course'}</Button>)}
    </div>}
    <label htmlFor={id+'name'}>{mode==='folder'?'Folder name':'Title'}</label>
    <Input id={id+'name'} size="2xl" value={name} maxLength={mode==='folder'?80:120}
      placeholder={mode==='folder'?'e.g. Algorithms':'e.g. Course notes'} autoComplete="off"
      onChange={e=>{setName(e.target.value);setError('')}}/>
    {mode==='item'&&<>
      <label htmlFor={id+'url'}>URL <span className="learning-field-hint">· course or Google Drive link</span></label>
      <Input id={id+'url'} size="2xl" type="url" inputMode="url" value={url} maxLength={2048}
        placeholder="https://…" autoComplete="off" onChange={e=>{setUrl(e.target.value);setError('')}}/>
    </>}
    {error&&<p role="alert" className="learning-error">{error}</p>}
    <div className="learning-form-actions">
      <Button type="button" variant="ghost" color="secondary" onClick={onCancel}>Cancel</Button>
      <Button type="button" variant="solid" color="primary" onClick={event=>{if(event.nativeEvent.isTrusted)submit()}}>{demo?(mode==='folder'?'Create in example':'Add to example'):'Review creation'}</Button>
    </div>
  </form>;
}

// The real path is opt-in at the matched deployment only; no writes until a
// registered owner-scoped prepare tool and the separate confirmation page exist.
// A trusted click is a UI guard, not user identity or cryptographic authorization.
type LearningWriter = {
  prepare:(request:LearningCreateRequest)=>Promise<LearningProposal>;
  open:(requestId:string,url:string)=>Promise<boolean>;
};
type Attempt={request:LearningCreateRequest;reply?:LearningProposal;opened?:boolean;openError?:boolean;opening?:boolean};
export function Learning({snapshot,status,writer,notebook,readNotebook}: {snapshot?:LearningSnapshot;status?:string;writer?:LearningWriter;notebook?:NotebookLearningProjection;readNotebook?:ReadSelectedNotebooks}={}){
  const [demo,setDemo]=useState(false),[library,setLibrary]=useState<LearningLibrary>(fictionalLearningLibrary);
  const [query,setQuery]=useState('');
  const [selected,setSelected]=useState<string|null>(null),[form,setForm]=useState<FormMode|null>(null);
  const [attempt,setAttempt]=useState<Attempt|null>(null),current=useRef<Attempt|null>(null),generation=useRef(0);
  const [,redraw]=useState(0),next=useRef(0);
  const live=snapshot&&snapshot.expiresAt>performance.now()?snapshot:undefined;
  const data=demo?library:live;
  const writable=!demo&&!!live&&!!writer;
  const commitAttempt=(value:Attempt|null)=>{current.current=value;setAttempt(value)};
  useEffect(()=>()=>{generation.current++;current.current=null},[]);
  useEffect(()=>{
    generation.current++;current.current=null;setAttempt(null);setForm(null);
    if(!live)return;
    const timer=window.setTimeout(()=>{generation.current++;current.current=null;setAttempt(null);setForm(null);redraw(v=>v+1)},Math.max(0,Math.ceil(live.expiresAt-performance.now())));
    return()=>window.clearTimeout(timer);
  },[live?.expiresAt]);
  useEffect(()=>{
    if(attempt?.reply?.status!=='confirmation_required')return;
    const timer=window.setTimeout(()=>redraw(v=>v+1),Math.max(0,Math.ceil(attempt.reply.expiresAt-performance.now())));
    return()=>window.clearTimeout(timer);
  },[attempt?.reply]);
  const folder=data?.folders.find(f=>f.id===selected);
  const matches=data&&!folder?findLearning(data,query):null;
  const folders=matches?.folders??data?.folders??[];
  const items=folder?data!.items.filter(i=>i.folderId===folder.id):matches?.items??data?.items??[];
  const observed=live&&!demo?displayLearningDate(live.observedAt):null;
  const showExample=()=>{generation.current++;commitAttempt(null);setLibrary(fictionalLearningLibrary());setSelected(null);setForm(null);setQuery('');setDemo(true);};
  const leaveExample=()=>{setQuery('');setDemo(false);setSelected(null);setForm(null);setLibrary(fictionalLearningLibrary());};
  const prepare=async(request:LearningCreateRequest)=>{
    if(!writable||!writer)return;
    const gen=++generation.current;
    commitAttempt({request});
    let reply:LearningProposal;
    try{reply=await writer.prepare(request)}catch{reply={status:'unavailable'}}
    if(gen===generation.current)commitAttempt({request,reply});
  };
  const start=(request:LearningCreateRequest)=>{
    if(!writable||current.current)return 'Creation is unavailable.';
    setForm(null);void prepare(request);return null;
  };
  const open=async()=>{
    const a=current.current;
    if(!writer||!a||a.opening||a.reply?.status!=='confirmation_required'||a.reply.expiresAt<=performance.now())return;
    const gen=generation.current;commitAttempt({...a,opening:true});
    let ok=false;try{ok=await writer.open(a.request.requestId,a.reply.confirmationUrl)}catch{}
    if(gen===generation.current)commitAttempt({...a,opened:ok,openError:!ok,opening:false});
  };
  const createFolder=(title:string)=>{
    if(!demo)return start(createLearningRequest(title));
    if(library.folders.some(f=>f.title.toLocaleLowerCase()===title.toLocaleLowerCase()))return 'A folder with this name already exists.';
    if(library.folders.length>=100)return 'Example folder limit reached.';
    const folderId='example-new-folder-'+(++next.current);
    setLibrary(v=>({...v,folders:[...v.folders,{id:folderId,title,version:0}]}));
    setForm(null);return null;
  };
  const createItem=(title:string,url?:string,kind?:LearningItemKind)=>{
    if(!folder||!url||!kind)return 'Choose a folder.';
    if(!demo)return start(createLearningRequest(title,folder.id,url,kind));
    if(library.items.length>=500)return 'Example item limit reached.';
    const itemId='example-new-item-'+(++next.current);
    setLibrary(v=>({...v,items:[...v.items,{id:itemId,folderId:folder.id,title,url,kind,version:0}]}));
    setForm(null);return null;
  };
  const creationEnabled=demo||(writable&&!attempt);
  const readyProposal=attempt?.reply?.status==='confirmation_required'&&attempt.reply.expiresAt>performance.now();
  return <section className="learning-view" aria-label="Learning">
    <header className="learning-head"><div><h2>Learning</h2>{observed&&<time className="learning-muted" dateTime={live!.observedAt}>Library as of {observed}</time>}</div>{demo&&<Button variant="ghost" color="secondary" className="learning-exit" onClick={leaveExample}>Exit example</Button>}</header>
    {!data?<div className="learning-empty">
      <Cover kind="folder"/>
      <h3>Your library</h3>
      <p className="learning-empty-status" role="status">{status==='loading'?'Loading library…':snapshot?'Library expired.':status==='unavailable'?'Library unavailable.':'Library isn’t connected.'}</p>
      <Button variant="ghost" color="secondary" onClick={showExample}>Show fictional example</Button>
    </div>:<>
      {demo&&<p className="learning-demo-note" role="status">Fictional example · changes aren’t saved</p>}
      {folder?<section className="learning-folder">
        <Button variant="ghost" color="secondary" className="learning-back" onClick={()=>{setSelected(null);setForm(null)}}><Icon name="back"/>All folders</Button>
        <div className="learning-section-title"><span className="learning-folder-name"><Icon name="folder"/><h3>{folder.title}</h3></span>
          {creationEnabled&&<Button variant="ghost" color="secondary" className="learning-add" onClick={()=>setForm(v=>v==='item'?null:'item')}><Icon name="plus"/>{demo?'Add link':'Add item'}</Button>}
        </div>
        {creationEnabled&&form==='item'&&<CreateForm demo={demo} mode="item" onCancel={()=>setForm(null)} onCreate={createItem}/>}
        {items.length?<ul className="learning-items">{items.map(i=><ItemRow key={i.id} item={i}/>)}</ul>:<p className="learning-no-items">No courses or links yet.</p>}
      </section>:<section className="learning-folders">
        <div className="learning-section-title"><h3>Folders</h3>{creationEnabled&&<Button variant="ghost" color="secondary" className="learning-add"
          onClick={()=>setForm(v=>v==='folder'?null:'folder')}><Icon name="plus"/>New folder</Button>}</div>
        {creationEnabled&&form==='folder'&&<CreateForm demo={demo} mode="folder" onCancel={()=>setForm(null)} onCreate={createFolder}/>}
        {data.folders.length>0&&<Input type="search" aria-label="Find a folder or source" placeholder="Find a folder or source" size="2xl" maxLength={120} value={query} autoComplete="off" onChange={e=>setQuery(e.target.value)} />}
        {folders.length?<div className="learning-folder-list">{folders.map(f=><FolderRow key={f.id} folder={f}
          count={data.items.filter(i=>i.folderId===f.id).length} onOpen={()=>{setSelected(f.id);setForm(null)}}/>)}</div>:!matches&&<p className="learning-no-items">No folders yet.</p>}
        {matches&&<span className="sr-only" role="status">{matches.folders.length} folders, {matches.items.length} sources found.</span>}
        {items.length>0&&<section className="learning-library-courses" aria-label={matches?'Matching sources':'Courses and links'}><div className="learning-section-title"><h3>{matches?'Matching sources':'Courses & links'}</h3></div><ul className="learning-items" aria-label={matches?'Matching sources':'Courses and links'}>{items.map(i=><ItemRow key={i.id} item={i} folder={data.folders.find(f=>f.id===i.folderId)?.title}/>)}</ul></section>}
        {matches&&!items.length&&!folders.length&&<p className="learning-no-items">No matches.</p>}
      </section>}
      {!demo&&!writable&&<p className="learning-readonly">Read-only · Creation isn’t enabled.</p>}
      {!demo&&writable&&attempt&&<div className="learning-form learning-proposal" role="status">
        <strong>{attempt.request.payload.title}</strong>
        {!attempt.reply?<p>Preparing your request…</p>:attempt.reply.status==='already_committed'?<p>Saved. Open Learning again to load your updated library.</p>:
          attempt.reply.status==='confirmation_required'&&readyProposal?<p>{attempt.opened?'Complete the confirmation in Waypoint, then check this request.':attempt.openError?'Couldn’t open confirmation. Try again.':'Review and confirm in Waypoint to save.'}</p>:
          <p>{attempt.reply.status==='confirmation_required'?'Review expired. Check the same request.':'Creation isn’t available yet. Check this same request; nothing has been confirmed here.'}</p>}
        {attempt.reply&&<div className="learning-form-actions">
          <Button type="button" variant="ghost" color="secondary" disabled={attempt.opening} onClick={()=>{generation.current++;commitAttempt(null)}}>Close</Button>
          {attempt.reply.status!=='already_committed'&&<Button type="button" variant="outline" color="secondary" disabled={attempt.opening}
            onClick={e=>{if(e.nativeEvent.isTrusted&&current.current?.reply&&!current.current.opening)void prepare(current.current.request)}}>Check request</Button>}
          {readyProposal&&<Button type="button" variant="solid" color="primary" disabled={attempt.opening}
            onClick={e=>{if(e.nativeEvent.isTrusted)void open()}}>{attempt.opened?'Open review':'Continue to review'}</Button>}
        </div>}
      </div>}
    </>}
    {!demo&&!folder&&(reviewProviderUI?<NotebookSection projection={notebook} readNotebook={readNotebook}/>:<NotebookSnapshot projection={notebook}/>)}
  </section>;
}
