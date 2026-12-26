import {useEffect,useState} from 'react';
import type {Result} from './contracts';
import {allowedSelection,MEMORY_MAX_SELECTED} from './memory-contract';
import './memory.css';

export function Memory({result,onPreview,onClearPreview}: {result:Result;onPreview?:(ids:readonly string[])=>void;onClearPreview?:()=>void}) {
  const snapshot=result.status==='ready'?result.memory:undefined;
  const [selected,setSelected]=useState<readonly string[]>([]);
  useEffect(()=>setSelected([]),[snapshot?.receivedAt]);
  const previewEnabled=!!snapshot&&typeof snapshot.expiresAt==='number'&&snapshot.expiresAt>performance.now()&&!!onPreview;
  const loading=result.memoryPreviewStatus==='loading';
  const rows=previewEnabled&&result.memoryPreviewStatus==='ready'?result.memoryPreviews:undefined;
  const status=snapshot?'connected':result.status==='loading'?'loading':result.status==='unavailable'?'unavailable':'disconnected';
  const toggle=(id:string)=>{onClearPreview?.();setSelected(previous=>previous.includes(id)?previous.filter(x=>x!==id):previous.length<MEMORY_MAX_SELECTED?[...previous,id]:previous)};
  return <section className="memory-view" aria-label="Memories">
    <header className="memory-heading"><h2 className="section-title">Memories</h2><span className="memory-provider" role="status" data-status={status} aria-label={`Mem0: ${status}`}><span className="memory-status-dot" aria-hidden="true"/>Mem0</span></header>
    {previewEnabled&&snapshot.ids.length>0?<>
      <p className="memory-empty">Choose only the authorized records you want to preview.</p>
      <div className="memory-selection" aria-label="Authorized record selection">
        {snapshot.ids.map((id,index)=><button type="button" className="memory-select-row" key={id} aria-pressed={selected.includes(id)} disabled={loading||(!selected.includes(id)&&selected.length>=MEMORY_MAX_SELECTED)} onClick={event=>{if(event.nativeEvent.isTrusted)toggle(id)}}>Record {index+1}<span>{selected.includes(id)?'Selected':'Select'}</span></button>)}
      </div>
      <button type="button" className="memory-preview-action" disabled={loading||!allowedSelection(snapshot,selected)} onClick={event=>{if(event.nativeEvent.isTrusted&&allowedSelection(snapshot,selected))onPreview?.(selected)}}>{loading?'Loading…':'Preview selected'}</button>
      {result.memoryPreviewStatus==='unavailable'&&<p className="memory-empty" role="status">Preview unavailable. Select records to retry.</p>}
      {rows?.length? <ul className="memory-preview-list" aria-label="Selected memory previews">{rows.map(row=><li key={row.id} className="memory-preview-row">{row.text}</li>)}</ul>:null}
    </>:snapshot?<div className="memory-empty" role="status">{snapshot.ids.length?<><p>Preview unavailable</p><span>{snapshot.ids.length} authorized metadata {snapshot.ids.length===1?'record':'records'} received</span></>:<p>No authorized records received.</p>}</div>
      :<p className="memory-empty" role="status">{status==='loading'?'Loading…':status==='unavailable'?'Unavailable':'Not connected'}</p>}
  </section>;
}
