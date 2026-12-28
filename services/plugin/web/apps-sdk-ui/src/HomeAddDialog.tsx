import {useEffect,useRef,useState} from 'react';
import {Button} from '@openai/apps-sdk-ui/components/Button';
import {Input} from '@openai/apps-sdk-ui/components/Input';
import {Textarea} from '@openai/apps-sdk-ui/components/Textarea';
import {X} from '@openai/apps-sdk-ui/components/Icon';
export type AddSection='habits'|'goals'|'calendar'|'memory'|'learning';
export type AddDraft=Readonly<{title:string;detail:string;date:string;repeat:'none'|'daily'|'weekly';kind:'event'|'reminder'|'course'|'link';start:string;end:string;url:string}>;
export type FictionalAdd=(section:AddSection,draft:AddDraft)=>boolean;
const titles:Record<AddSection,string>={habits:'Add habit',goals:'Add goal',calendar:'Add to Today',memory:'Add memory',learning:'Add course or link'};
export const addLabel=(section:AddSection)=>titles[section];
const note:Record<AddSection,string>={habits:'Habit creation isn’t connected.',goals:'Goal creation isn’t connected.',calendar:'Calendar and Reminders writes aren’t connected.',memory:'Memory capture isn’t connected.',learning:'Learning creation isn’t connected.'};
const dateNow=()=>new Date().toISOString().slice(0,10);
function safeUrl(value:string){try{const u=new URL(value);return ['https:','http:'].includes(u.protocol)&&!!u.hostname&&!u.username&&!u.password}catch{return false}}
export function HomeAddDialog({section,onClose,onFictionalAdd,fictionalToday}:{section:AddSection;onClose:()=>void;onFictionalAdd?:FictionalAdd;fictionalToday?:string}){
 const dialog=useRef<HTMLDialogElement>(null);
 const [title,setTitle]=useState(''),[detail,setDetail]=useState(''),[date,setDate]=useState(fictionalToday??dateNow()),[repeat,setRepeat]=useState<AddDraft['repeat']>('none');
 const [kind,setKind]=useState<AddDraft['kind']>(section==='learning'?'course':'event'),[start,setStart]=useState(''),[end,setEnd]=useState(''),[url,setUrl]=useState(''),[error,setError]=useState('');
 const fictional=!!onFictionalAdd;
 useEffect(()=>{
   const el=dialog.current;if(!el)return;const prior=document.activeElement;
   if(!el.open)el.showModal();
   return()=>{if(el.open)el.close();if(prior instanceof HTMLElement&&prior.isConnected)prior.focus();};
 },[]);
 const valid=!!title.trim()&&title.trim().length<=(section==='memory'?180:120)&&
   (section!=='calendar'||kind==='reminder'||(!!start&&!!end&&end>start))&&
   (section!=='learning'||safeUrl(url.trim()))&&
   (section!=='habits'||!fictionalToday||date===fictionalToday);
 function commit(){
   // This callback is only injected by the isolated fictional test host. The
   // real Home has no writer; never send a mutation or pretend success.
   if(!onFictionalAdd||!valid)return;
   const ok=onFictionalAdd(section,{title:title.trim(),detail:detail.trim(),date,repeat,kind,start,end,url:url.trim()});
   if(ok)onClose();else setError('This local example couldn’t be added.');
 }
 return <dialog ref={dialog} className="home-add-dialog" aria-labelledby="home-add-title" onCancel={e=>{e.preventDefault();onClose();}}>
   <header className="home-add-heading"><h2 id="home-add-title">{titles[section]}</h2>
    <Button type="button" color="secondary" variant="ghost" uniform size="2xl" aria-label="Close" onClick={e=>{if(e.nativeEvent.isTrusted)onClose()}}><X width={18} height={18}/></Button></header>
   {!fictional&&<p className="home-add-note" role="status">{note[section]} This draft won’t be saved.</p>}
   {fictional&&<p className="home-add-note">Fictional local example{section==='habits'?' · adds today only':''}</p>}
   <div className="home-add-form" role="group" aria-label={titles[section]+' draft'} onKeyDown={e=>{if(e.nativeEvent.isTrusted&&e.key==='Enter'&&e.target instanceof HTMLInputElement){e.preventDefault();commit()}}}>
    {section==='calendar'&&<label>Type<select value={kind} onChange={e=>setKind(e.target.value as AddDraft['kind'])}><option value="event">Event</option><option value="reminder">Reminder</option></select></label>}
    {section==='learning'&&<label>Type<select value={kind} onChange={e=>setKind(e.target.value as AddDraft['kind'])}><option value="course">Course</option><option value="link">Link</option></select></label>}
    <label>{section==='memory'?'Memory':'Name'}
      {section==='memory'?<Textarea rows={3} size="lg" value={title} maxLength={180} onChange={e=>setTitle(e.target.value)} autoFocus placeholder="A short note"/>:
      <Input size="2xl" value={title} maxLength={120} onChange={e=>setTitle(e.target.value)} autoFocus={!['calendar','learning'].includes(section)} placeholder={section==='habits'?'e.g. Read 10 pages':section==='goals'?'e.g. Learn a new skill':'Enter a name'}/>}
    </label>
    {section==='habits'&&<><label>Date<Input size="2xl" type="date" value={date} onChange={e=>setDate(e.target.value)} readOnly={fictional}/></label><label>Repeat<select value={repeat} onChange={e=>setRepeat(e.target.value as AddDraft['repeat'])}><option value="none">None</option><option value="daily">Daily</option><option value="weekly">Weekly</option></select></label></>}
    {section==='goals'&&<label>First milestone (optional)<Input size="2xl" value={detail} maxLength={160} onChange={e=>setDetail(e.target.value)}/></label>}
    {section==='calendar'&&<div className="home-add-times"><label>{kind==='event'?'Starts':'Time (optional)'}<Input size="2xl" type="time" value={start} onChange={e=>setStart(e.target.value)}/></label>{kind==='event'&&<label>Ends<Input size="2xl" type="time" value={end} onChange={e=>setEnd(e.target.value)}/></label>}</div>}
    {section==='learning'&&<label>Link<Input size="2xl" type="url" value={url} onChange={e=>setUrl(e.target.value)} placeholder="https://example.com"/></label>}
    {error&&<p role="alert" className="home-add-note">{error}</p>}
    <footer className="home-add-actions"><Button type="button" color="secondary" variant="ghost" size="2xl" onClick={e=>{if(e.nativeEvent.isTrusted)onClose()}}>Cancel</Button><Button type="button" color="primary" size="2xl" disabled={!fictional||!valid} onClick={e=>{if(e.nativeEvent.isTrusted)commit()}}>{fictional?'Add example':'Save'}</Button></footer>
   </div>
 </dialog>;
}
