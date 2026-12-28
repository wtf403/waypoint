import {useState,useRef,useEffect,type DragEvent} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Input} from '@openai/apps-sdk-ui/components/Input';
import {Textarea} from '@openai/apps-sdk-ui/components/Textarea';
import {Brain,Document,MagnifyingGlassSearch,Plus,Paperclip,X} from '@openai/apps-sdk-ui/components/Icon';
import {validSelection,validDisplayRow,validRecentMemory,filterMemoryRows,rowDate,
  prepareMemoryText,acceptedMemoryFile,prepareMemoryFile,linkCapture,CAPTURE_MAX_BYTES,
  type ReadSelection,type RecentMemory,type ReadRecent,type DisplayPreviewRow,type MemoryDraft} from './memory-selected';
import type {Result} from './contracts';
import './memory.css';

export type MemoryPreview=DisplayPreviewRow;
// Existing selected-ID metadata cannot grant date/text access. Preserve that
// independently gated reader; never derive rows from Result, IDs or the model.
function admittedPreviews(snapshot:Result['memory'],previews?:readonly MemoryPreview[]){
  if(!snapshot || !previews || previews.length > 5)return undefined;
  const seen=new Set<string>();
  for(const row of previews){
    if(!validDisplayRow(row)||!snapshot.ids.includes(row.id)||seen.has(row.id))return undefined;
    if('createdAt'in row&&row.createdAt!==null&&Date.parse(row.createdAt)>Date.now()+1000)return undefined;
    seen.add(row.id);
  }
  return previews;
}
const errorCopy='Use one text note, a UTF-8 .txt/.md file up to 2 KB, or an HTTPS link without a query or fragment.';
type CaptureState={input:string;file:MemoryDraft|null;open:boolean;error:string;busy:boolean};
const blankCapture:CaptureState={input:'',file:null,open:false,error:'',busy:false};

export function Memory({result,previews,readSelected,recent,readRecent}:{
  result:Result;previews?:readonly MemoryPreview[];readSelected?:ReadSelection;
  recent?:RecentMemory;readRecent?:ReadRecent
}){
  const snapshot = result.status === 'ready' ? result.memory : undefined;
  const [fetched,setFetched]=useState<{snapshot:Result['memory'];rows:readonly MemoryPreview[]}|null>(null);
  const [loadedRecent,setLoadedRecent]=useState<RecentMemory|null>(null);
  const [pending,setPending]=useState(false),[unavailable,setUnavailable]=useState(false);
  const [visible,setVisible]=useState(true),[query,setQuery]=useState('');
  const [capture,setCapture]=useState<CaptureState>(blankCapture),[dragging,setDragging]=useState(false);
  const epoch=useRef(0),busy=useRef(false),fileEpoch=useRef(0);
  const fileInput=useRef<HTMLInputElement|null>(null),editor=useRef<HTMLTextAreaElement|null>(null);
  const addButton=useRef<HTMLButtonElement|null>(null);
  const clearPreviews=(keepVisible=false)=>{
    epoch.current++;busy.current=false;
    setVisible(keepVisible);setPending(false);setFetched(null);setLoadedRecent(null);setUnavailable(false);setQuery('');
  };
  const wipe=(keepVisible=false)=>{
    clearPreviews(keepVisible);fileEpoch.current++;setCapture(blankCapture);setDragging(false);
  };
  useEffect(()=>{
    wipe(document.visibilityState==='visible');
    const hide=()=>{if(document.visibilityState!=='visible')wipe()};
    document.addEventListener('visibilitychange',hide);
    return()=>{epoch.current++;fileEpoch.current++;document.removeEventListener('visibilitychange',hide)};
  },[snapshot,result.status,recent]);
  const recentValue=visible&&result.status==='ready'&&validRecentMemory(loadedRecent??recent)?(loadedRecent??recent) as RecentMemory:undefined;
  const oldRows=visible?admittedPreviews(snapshot,fetched&&fetched.snapshot===snapshot?fetched.rows:previews):undefined;
  const rows=recentValue?.rows??oldRows;
  useEffect(()=>{
    if(!rows)return;
    const remaining=recentValue?Math.max(1,30000-(Date.now()-Date.parse(recentValue.observedAt))):30000;
    const timer=window.setTimeout(()=>clearPreviews(),remaining);return()=>window.clearTimeout(timer);
  },[rows,recentValue]);
  const filtered=rows?filterMemoryRows(rows,query):[];
  const canReadOld=!!readSelected&&!!snapshot&&validSelection(snapshot.ids);
  const canReadRecent=!!readRecent&&result.status==='ready';
  const read=async()=>{
    if(busy.current||(!canReadOld&&!canReadRecent))return;
    const e=++epoch.current;busy.current=true;setPending(true);setUnavailable(false);
    setFetched(null);setLoadedRecent(null);setQuery('');setVisible(true);
    try{
      if(canReadRecent&&readRecent){
        const next=await readRecent();
        if(epoch.current===e&&document.visibilityState==='visible'){
          if(next&&validRecentMemory(next))setLoadedRecent(next);else setUnavailable(true);
        }
      }else if(canReadOld&&snapshot&&readSelected){
        const next=await readSelected(snapshot.ids);
        if(epoch.current===e&&document.visibilityState==='visible'){
          if(next&&admittedPreviews(snapshot,next))setFetched({snapshot,rows:next});else setUnavailable(true);
        }
      }
    }catch{if(epoch.current===e)setUnavailable(true)}
    finally{if(epoch.current===e){busy.current=false;setPending(false)}}
  };
  const openedDraft=capture.file??prepareMemoryText(capture.input);
  const openCapture=()=>{
    fileEpoch.current++;
    setCapture(p=>({...p,open:true,busy:false,error:''}));
    requestAnimationFrame(()=>editor.current?.focus());
  };
  const closeCapture=()=>{
    fileEpoch.current++;setCapture(blankCapture);setDragging(false);
    requestAnimationFrame(()=>addButton.current?.focus());
  };
  const loadFile=async(file:File)=>{
    const e=++fileEpoch.current;setCapture({input:'',file:null,open:true,error:'',busy:true});
    if(!acceptedMemoryFile(file)){setCapture({...blankCapture,open:true,error:errorCopy});return}
    try{
      const data=new Uint8Array(await file.arrayBuffer());
      const draft=prepareMemoryFile(file,data);
      if(fileEpoch.current!==e||document.visibilityState!=='visible')return;
      setCapture(draft?{input:draft.text,file:draft,open:true,error:'',busy:false}:{...blankCapture,open:true,error:errorCopy});
    }catch{if(fileEpoch.current===e)setCapture({...blankCapture,open:true,error:errorCopy})}
  };
  const stageText=(text:string,asLink=false)=>{
    fileEpoch.current++;const draft=asLink?linkCapture(text.trim()):prepareMemoryText(text);
    setCapture(draft?{input:text,file:null,open:true,error:'',busy:false}:{...blankCapture,open:true,error:errorCopy});
  };
  const onDrop=(event:DragEvent<HTMLElement>)=>{
    event.preventDefault();setDragging(false);
    if(!event.nativeEvent.isTrusted)return;
    const dt=event.dataTransfer,files=Array.from(dt.files);
    const uri=dt.getData('text/uri-list').trim(),plain=dt.getData('text/plain');
    if(files.length===1&&!uri&&!plain){void loadFile(files[0]);return}
    if(!files.length){
      // One URI only. Browsers often provide the same link in both MIME
      // representations. Never parse HTML or treat URL as fetched material.
      if(uri&&!/[\r\n]/.test(uri)&&(!plain.trim()||plain.trim()===uri)){stageText(uri,true);return}
      if(!uri&&plain){stageText(plain);return}
    }
    fileEpoch.current++;setCapture({...blankCapture,open:true,error:errorCopy});
  };
  const status=rows?'connected':snapshot?'metadata':result.status==='loading'?'loading':result.status==='unavailable'?'unavailable':'disconnected';
  const visibleCount=rows?.length??0;
  const canRead=canReadRecent||canReadOld;
  return(
    <section className="memory-view" aria-label="Memories">
      <header className="memory-heading">
        <h2 className="section-title"><Brain aria-hidden="true" className="memory-heading-icon"/>Memory</h2>
        <span className="memory-provider" role="status" data-status={status} aria-label={`Mem0: ${status}`}>
          <span className="memory-status-dot" aria-hidden="true"/>Mem0
        </span>
      </header>
      <div className="memory-search">
        <Input variant="soft" size="2xl" type="search" aria-label="Search shown memories"
          placeholder="Search shown memories" startAdornment={<MagnifyingGlassSearch aria-hidden="true" className="memory-search-icon"/>}
          value={query} autoComplete="off" maxLength={120} disabled={!visibleCount}
          onChange={e=>setQuery(e.target.value)}/>
      </div>
      <div className="memory-history">
        {rows?(
          <>
            <div className="memory-list-heading">
              <span>{recentValue?`Last ${recentValue.windowDays} days`:'Selected previews'}</span>
              <span role="status">{query.trim()?`${filtered.length} of ${visibleCount}`:`${visibleCount} ${visibleCount===1?'memory':'memories'}`}</span>
            </div>
            {filtered.length?(
              <ul className="memory-preview-list" aria-label="Memory previews">
                {filtered.map(row=>(
                  <li key={row.id} className="memory-preview-row">
                    <Document className="memory-row-icon" aria-hidden="true"/>
                    {'createdAt'in row&&row.createdAt?<time className="memory-row-date" dateTime={row.createdAt}>{rowDate(row)}</time>:<span className="memory-row-date">Date unknown</span>}
                    <span className="memory-row-text">{row.text}</span>
                  </li>
                ))}
              </ul>
            ):<p className="memory-empty" role="status">{visibleCount?'No matches in the shown memories.':recentValue?'No dated memories in this window.':'No previews selected.'}</p>}
          </>
        ):(
          <div className="memory-empty" role="status">
            <p>{status==='loading'?'Loading…':status==='unavailable'?'Memories unavailable.':snapshot?.ids.length?`${snapshot.ids.length} selected · previews not loaded`:snapshot?'No memories selected.':'Memory previews aren’t connected yet.'}</p>
            {canRead&&<Button className="memory-show" type="button" variant="ghost" color="secondary"
              disabled={pending} onClick={e=>{if(e.nativeEvent.isTrusted)void read()}}>{pending?'Loading…':canReadRecent?'Show recent memories':'Show selected previews'}</Button>}
            {unavailable&&<span>Previews unavailable. Try again explicitly.</span>}
          </div>
        )}
      </div>
      <div className="memory-capture" data-dragging={dragging?true:undefined} onDragOver={e=>{
        e.preventDefault();if(e.nativeEvent.isTrusted){setDragging(true);e.dataTransfer.dropEffect='copy'}
      }} onDragLeave={e=>{if(!(e.relatedTarget instanceof Node)||!e.currentTarget.contains(e.relatedTarget))setDragging(false)}} onDrop={onDrop}>
        {!capture.open?(
          <button ref={addButton} className="memory-drop-target" type="button" onClick={e=>{if(e.nativeEvent.isTrusted)openCapture()}}>
            <Plus aria-hidden="true" className="memory-add-icon"/>
            <span className="memory-drop-copy"><strong>Add a memory</strong><span>Drop text, a .txt/.md file or a link · draft only</span></span>
          </button>
        ):(
          <div className="memory-draft" role="group" aria-label="Local memory draft">
            <div className="memory-draft-heading"><strong>New memory</strong>
              <Button type="button" variant="ghost" color="secondary" size="lg" aria-label="Discard memory draft" onClick={e=>{if(e.nativeEvent.isTrusted)closeCapture()}}><X aria-hidden="true"/></Button>
            </div>
            <Textarea ref={editor} variant="soft" size="lg" rows={3} maxLength={CAPTURE_MAX_BYTES} aria-label="Memory draft text"
              placeholder="Write a note or paste an HTTPS link" value={capture.input}
              spellCheck={false} allowAutofillExtensions={false}
              onChange={e=>{fileEpoch.current++;setCapture({...blankCapture,open:true,input:e.target.value})}}/>
            <div className="memory-draft-info" aria-live="polite">
              {capture.busy?'Reading selected text file…':capture.error?capture.error:
                capture.input&&!openedDraft?errorCopy:
                openedDraft?.kind==='link_reference'?'Link reference only · content not fetched':
                openedDraft?.kind==='text_file'?`${openedDraft.sourceLabel} · local text only`:
                'Local draft · not saved'}
            </div>
            <input ref={fileInput} type="file" accept=".txt,.md,text/plain,text/markdown" hidden tabIndex={-1}
              onChange={e=>{const f=e.currentTarget.files?.[0];e.currentTarget.value='';if(e.nativeEvent.isTrusted&&f)void loadFile(f)}}/>
            <div className="memory-draft-actions">
              <Button type="button" size="lg" variant="ghost" color="secondary" onClick={e=>{if(e.nativeEvent.isTrusted)fileInput.current?.click()}}><Paperclip aria-hidden="true"/>Text file</Button>
              <div className="memory-draft-save">
                <span id="memory-capture-status">Saving not connected</span>
                <Button size="lg" variant="solid" color="primary" type="button" disabled aria-describedby="memory-capture-status">Save</Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
