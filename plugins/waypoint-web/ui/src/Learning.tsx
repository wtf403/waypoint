import {useEffect,useId,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Input} from '@openai/apps-sdk-ui/components/Input';
import {fictionalLearningLibrary,learningTitle,learningUrl,linkHost,type LearningFolder,type LearningItem,type LearningItemKind,type LearningLibrary,type LearningSnapshot} from './learning-contract';
import {RecordedStudyPlans,StudyDraft} from './LearningStudyPlan';
import './learning.css';

function Icon({name}:{name:'folder'|'course'|'link'|'plus'|'chevron'|'back'}){
  const paths={
    folder:<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>,
    course:<><path d="m2 9 10-5 10 5-10 5Z"/><path d="M6 11v6c3.4 2.6 8.6 2.6 12 0v-6"/></>,
    link:<><path d="m10 13 4-4M8 15l-1 1a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0M16 9l1-1a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0" transform="rotate(-4 12 12)"/></>,
    plus:<path d="M12 5v14M5 12h14"/>,
    chevron:<path d="m10 6 6 6-6 6"/>,
    back:<path d="m14 6-6 6 6 6"/>,
  };
  return <svg className={'learning-icon learning-icon-'+name} aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}
function FolderRow({folder,count,onOpen}:{folder:LearningFolder;count:number;onOpen:()=>void}){
  return <Button variant="ghost" color="secondary" className="learning-folder-row" onClick={onOpen}>
    <span className="learning-row-symbol"><Icon name="folder"/></span>
    <span className="learning-row-main"><strong>{folder.title}</strong><span>{count===1?'1 item':count+' items'}</span></span>
    <Icon name="chevron"/>
  </Button>;
}
function ItemRow({item}:{item:LearningItem}){
  return <li className="learning-item-row">
    <span className="learning-row-symbol"><Icon name={item.kind}/></span>
    <span className="learning-row-main"><strong>{item.title}</strong><span>{item.kind==='course'?'Course':'Link'} · {linkHost(item.url)}</span></span>
  </li>;
}
type FormMode='folder'|'item';
function CreateForm({mode,onCancel,onCreate}:{mode:FormMode;onCancel:()=>void;onCreate:(name:string,url?:string,kind?:LearningItemKind)=>string|null}){
  const id=useId(),[name,setName]=useState(''),[url,setUrl]=useState(''),[kind,setKind]=useState<LearningItemKind>('link'),[error,setError]=useState('');
  const submit=()=>{
    const n=learningTitle(name,mode==='folder'?80:120);
    if(n===null){setError('Enter a name.');return;}
    const u=mode==='item'?learningUrl(url):undefined;
    if(mode==='item'&&u===null){setError('Enter a full HTTPS link.');return;}
    const issue=onCreate(n,u??undefined,mode==='item'?kind:undefined);
    if(issue)setError(issue);
  };
  return <form className="learning-form" aria-label={mode==='folder'?'Create example folder':'Add example item'} noValidate onSubmit={event=>event.preventDefault()} onKeyDown={event=>{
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
      <label htmlFor={id+'url'}>URL</label>
      <Input id={id+'url'} size="2xl" type="url" inputMode="url" value={url} maxLength={2048}
        placeholder="https://…" autoComplete="off" onChange={e=>{setUrl(e.target.value);setError('')}}/>
    </>}
    {error&&<p role="alert" className="learning-error">{error}</p>}
    <div className="learning-form-actions">
      <Button type="button" variant="ghost" color="secondary" onClick={onCancel}>Cancel</Button>
      <Button type="button" variant="solid" color="primary" onClick={event=>{if(event.nativeEvent.isTrusted)submit()}}>{mode==='folder'?'Create in example':'Add to example'}</Button>
    </div>
  </form>;
}

// Current production integration passes no snapshot. The optional prop is a
// read-only future seam for a previously authenticated and decoded response.
// All create/edit behavior is strictly local to the explicitly started example.
export function Learning({snapshot}: {snapshot?:LearningSnapshot}={}){
  const [demo,setDemo]=useState(false),[library,setLibrary]=useState<LearningLibrary>(fictionalLearningLibrary);
  const [selected,setSelected]=useState<string|null>(null),[form,setForm]=useState<FormMode|null>(null);
  const [,redraw]=useState(0),next=useRef(0);
  const live=snapshot&&snapshot.expiresAt>performance.now()?snapshot:undefined;
  useEffect(()=>{
    if(!live)return;
    const timer=window.setTimeout(()=>redraw(v=>v+1),Math.max(0,Math.ceil(live.expiresAt-performance.now())));
    return()=>window.clearTimeout(timer);
  },[live?.expiresAt]);
  const data=demo?library:live;
  const folder=data?.folders.find(f=>f.id===selected);
  const items=folder?data!.items.filter(i=>i.folderId===folder.id):[];
  const showExample=()=>{setLibrary(fictionalLearningLibrary());setSelected(null);setForm(null);setDemo(true);};
  const leaveExample=()=>{setDemo(false);setSelected(null);setForm(null);setLibrary(fictionalLearningLibrary());};
  const createFolder=(title:string)=>{
    if(!demo)return 'The library is read-only.';
    if(library.folders.some(f=>f.title.toLocaleLowerCase()===title.toLocaleLowerCase()))return 'A folder with this name already exists.';
    if(library.folders.length>=100)return 'Example folder limit reached.';
    const folderId='example-new-folder-'+(++next.current);
    setLibrary(v=>({...v,folders:[...v.folders,{id:folderId,title,version:0}]}));
    setForm(null);return null;
  };
  const createItem=(title:string,url?:string,kind?:LearningItemKind)=>{
    if(!demo||!folder||!url||!kind)return 'Choose an example folder.';
    if(library.items.length>=500)return 'Example item limit reached.';
    const itemId='example-new-item-'+(++next.current);
    setLibrary(v=>({...v,items:[...v.items,{id:itemId,folderId:folder.id,title,url,kind,version:0}]}));
    setForm(null);return null;
  };
  return <section className="learning-view" aria-label="Learning">
    <header className="learning-head"><h2>Learning</h2>{demo&&<Button variant="ghost" color="secondary" className="learning-exit" onClick={leaveExample}>Exit example</Button>}</header>
    {!data?<div className="learning-empty">
      <span className="learning-empty-icon"><Icon name="folder"/></span>
      <h3>Your learning library</h3>
      <p>Organize courses and links into folders.</p>
      <p className="learning-empty-status" role="status">{snapshot?'Library expired.':'Library isn’t connected.'}</p>
      <Button variant="outline" color="secondary" onClick={showExample}>Show fictional example</Button>
    </div>:<>
      {demo&&<p className="learning-demo-note" role="status">Fictional example · changes aren’t saved</p>}
      {folder?<section className="learning-folder">
        <Button variant="ghost" color="secondary" className="learning-back" onClick={()=>{setSelected(null);setForm(null)}}><Icon name="back"/>All folders</Button>
        <div className="learning-section-title"><span className="learning-folder-name"><Icon name="folder"/><h3>{folder.title}</h3></span>
          {demo&&<Button variant="ghost" color="secondary" className="learning-add" onClick={()=>setForm(v=>v==='item'?null:'item')}><Icon name="plus"/>Add link</Button>}
        </div>
        {demo&&form==='item'&&<CreateForm mode="item" onCancel={()=>setForm(null)} onCreate={createItem}/>}
        {items.length?<ul className="learning-items">{items.map(i=><ItemRow key={i.id} item={i}/>)}</ul>:<p className="learning-no-items">No courses or links yet.</p>}
        {!demo&&<RecordedStudyPlans plans={live?.plans?.filter(p=>p.folderId===folder.id)} items={items}/>}
      </section>:<section className="learning-folders">
        <div className="learning-section-title"><h3>Folders</h3>{demo&&<Button variant="ghost" color="secondary" className="learning-add"
          onClick={()=>setForm(v=>v==='folder'?null:'folder')}><Icon name="plus"/>New folder</Button>}</div>
        {demo&&form==='folder'&&<CreateForm mode="folder" onCancel={()=>setForm(null)} onCreate={createFolder}/>}
        {data.folders.length?<div className="learning-folder-list">{data.folders.map(f=><FolderRow key={f.id} folder={f}
          count={data.items.filter(i=>i.folderId===f.id).length} onOpen={()=>{setSelected(f.id);setForm(null)}}/>)}</div>:<p className="learning-no-items">No folders yet.</p>}
      </section>}
      {!demo&&<p className="learning-readonly">Read-only</p>}
    </>}
    {!demo&&<StudyDraft/>}
  </section>;
}
