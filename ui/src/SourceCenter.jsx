import { useEffect, useRef, useState } from 'react';
import { Notice } from './Workbench.jsx';
import { VersionHistory } from './VersionHistory.jsx';
import {WebsiteSettings, initialWebsite, json, send, fetchWebsite} from './WebsiteSettings.jsx';

export function SourceCenter({register}) {
  const [mode,setMode] = useState('PDF document');
  const [delivery,setDelivery] = useState('file');
  const [title,setTitle] = useState('');
  const [issued,setIssued] = useState('');
  const [unit,setUnit] = useState('');
  const [department,setDepartment] = useState('');
  const [file,setFile] = useState(null);
  const [pdfUrl,setPdfUrl] = useState('');
  const [website,setWebsite] = useState(initialWebsite);
  const [snapshot,setSnapshot] = useState(null);
  const [loadError,setLoadError] = useState('');
  const [attempt,reload] = useState(0);
  const [pending,setPending] = useState('');
  const [notice,setNotice] = useState(null);
  const [history,setHistory] = useState('');
  const lock = useRef(false);
  const titleField = useRef(null);
  useEffect(()=>{const controller = new AbortController();setLoadError('');
    send('/api/agents/monitor',{signal:controller.signal}).then(setSnapshot).catch(error=>{if(!controller.signal.aborted)setLoadError(error.message);});
    return ()=>controller.abort();},[attempt]);
  const act = async (key, action) => {
    if (lock.current) return;
    lock.current=true;setPending(key);setNotice(null);
    try {setNotice(await action());}catch(error){setNotice({error:true,text:error.message || 'Request could not be confirmed. Refresh before retrying.'});}
    finally {lock.current=false;setPending('');}
  };
  const savePdf = event => {event.preventDefault(); act('pdf',async()=>{
    if(delivery==='file' && (!file || file.size>5*1024*1024)) throw Error('Choose a text PDF no larger than 5 MiB.');
    const metadata = {title,issued,department,...(unit.trim() && {reporting_unit:unit.trim()})};
    const receipt = delivery==='file' ? await send(`/api/documents?${new URLSearchParams(metadata)}`,{method:'POST',headers:{'Content-Type':'application/pdf'},body:file}) : await send('/api/documents/from-website',json({...metadata,url:pdfUrl}));
    const mail = receipt.notification;
    await register.refresh();return {text:`Case receipt · ${receipt.status}. Upload email for ${mail.recipient}: ${mail.status === 'accepted' ? 'accepted by Mailpit' : mail.status}. Officer sign-off is still required.`,href:`#case/${receipt.id}`,inbox:receipt.inbox_url};});};
  const saveWebsite = values => act('website',async()=>{const saved=await send('/api/agents/websites',json(values));reload(value=>value+1);return {text:`${saved.name} saved · ${saved.automatic ? `automatic checks every ${saved.interval_minutes} minutes` : 'manual fetch only'}.`};});
  const fetchNow = site => act(site.source,async()=>{const outcome=await fetchWebsite(site.source);reload(value=>value+1);
    return {error:outcome.status==='failed',text:outcome.status==='failed'?`${site.name}: ${outcome.error}`:outcome.status==='in_progress'?'A check is already running. Refresh the sources shortly.':`${site.name}: ${outcome.observed} notices observed · ${outcome.baseline?'initial baseline recorded':`${outcome.new} new`}.`};});
  const prepare = item => {setMode('PDF document');setDelivery('url');setPdfUrl(item.url);setTitle(item.title.slice(0,160));setIssued('');setDepartment('');setNotice(null);setTimeout(()=>titleField.current?.focus(),0);};
  const changeMode = value => {setMode(value);setNotice(null);};
  return <div className="space-y-5"><div className="panel p-5 sm:p-6"><p className="section-tag">Add a source</p><div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Source type">{['PDF document','Regulator website'].map(label=><button key={label} className={mode===label?'btn-primary':'btn-light'} aria-pressed={mode===label} onClick={()=>changeMode(label)} disabled={!!pending}>{label}</button>)}</div>
    {mode==='PDF document' && <form className="mt-5 max-w-2xl space-y-3" onSubmit={savePdf}><h2 className="text-xl font-semibold">Queue a circular</h2><p className="text-sm text-muted">Upload a text PDF or import a direct PDF link from an official regulator. Source bytes and quoted passages are retained.</p>
      <label className="label">Document location<select className="field mt-1" value={delivery} onChange={event=>setDelivery(event.target.value)}><option value="file">Upload a PDF</option><option value="url">Official PDF URL</option></select></label>
      {delivery==='file'?<label className="label">PDF file (max 5 MiB)<input className="field mt-1" type="file" accept=".pdf,application/pdf" required onChange={event=>{const chosen=event.target.files[0];setFile(chosen);if(chosen&&!title)setTitle(chosen.name.replace(/\.pdf$/i,'').slice(0,160));}}/></label>:<label className="label">Official PDF URL<input required type="url" className="field mt-1" value={pdfUrl} onChange={event=>setPdfUrl(event.target.value)}/></label>}
      <div className="grid gap-3 sm:grid-cols-[2fr_1fr]"><label className="label">Document title<input ref={titleField} className="field mt-1" required maxLength="160" value={title} onChange={event=>setTitle(event.target.value)}/></label><label className="label">Issue date<input className="field mt-1" required type="date" value={issued} onChange={event=>setIssued(event.target.value)}/></label></div>
      <label className="label">Receiving department<select className="field mt-1" required value={department} onChange={event=>setDepartment(event.target.value)} aria-describedby="department-mail-help"><option value="" disabled>Choose a department</option>{['RBI','SEBI','IRDAI'].map(code=><option key={code} value={code}>{code}</option>)}</select></label>
      <p id="department-mail-help" className="text-xs text-muted">{department ? `Upload receipt: ${department.toLowerCase()}@example.test. When findings are ready, ${department.toLowerCase()}-approver@example.test receives a separate review link in Mailpit.` : 'Choose a department to see its intake and approver addresses. No external email is sent.'}</p>
      <label className="label">Institution / business unit (optional)<input className="field mt-1" value={unit} onChange={event=>setUnit(event.target.value)} maxLength="100" placeholder="e.g. SBI"/><span className="mt-1 block text-xs font-normal text-muted">Groups findings on the dashboard; this is not the issuing regulator.</span></label>
      <button className="btn-primary" disabled={!register.ready||!!pending}>{pending==='pdf'?'Queuing PDF…':'Add PDF and queue case'}</button></form>}
    {mode==='Regulator website' && <div className="mt-5"><h2 className="text-xl font-semibold">Register a website</h2><p className="text-sm text-muted">Use an official RBI, SEBI or IRDAI publication listing or RSS/Atom feed. The first successful fetch establishes a baseline; later additions appear as new.</p><WebsiteSettings value={website} onChange={setWebsite} busy={!!pending} onSave={saveWebsite}/></div>}
    {notice && <div className="mt-4"><Notice warning={notice.error}>{notice.text} {notice.href && <a className="font-semibold underline" href={notice.href}>Open case</a>} {notice.inbox && <a className="ml-2 font-semibold underline" target="_blank" rel="noreferrer" href={notice.inbox}>Open upload inbox</a>}</Notice></div>}</div>
    <section className="panel flex flex-wrap items-center justify-between gap-3 p-5"><div><h2 className="text-xl font-semibold">After intake: compare rules</h2><p className="mt-1 text-sm text-muted">Once an investigation produces findings, compare its new clauses with the existing policy baseline.</p></div><a href="#changes" className="btn-light">Compare rules</a></section>
    <section className="panel p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-2"><h2 id="registered-websites" tabIndex="-1" className="text-xl font-semibold">Registered websites</h2><button className="btn-light" onClick={()=>reload(value=>value+1)}>Refresh sources</button></div>
      {loadError && <Notice warning>Website status unavailable. {loadError}</Notice>}{!snapshot&&!loadError&&<p role="status">Loading sources…</p>}
      {snapshot?.sources?.map(site=><div key={site.source} className="mt-3 border-t border-line pt-3"><a className="break-data font-semibold text-plum underline underline-offset-2" href={site.url} target="_blank" rel="noreferrer">{site.name || site.source}</a><p className="break-data text-xs text-muted">{site.url}</p><p className="my-1 text-sm">{site.automatic?`Automatic · every ${site.interval_minutes} min`:'Manual only'} · {site.error?'Last check failed':site.checked_at?'Last checked '+new Date(site.checked_at).toLocaleString():'Not yet checked'}</p><div className="flex flex-wrap gap-2"><button className="btn-light" disabled={!!pending} onClick={()=>fetchNow(site)}>{pending===site.source?'Fetching…':'Fetch now'}</button><button className="btn-light" disabled={!!pending} onClick={()=>{changeMode('Regulator website');setWebsite({url:site.url,name:site.name,automatic:site.automatic,interval_minutes:site.interval_minutes});window.scrollTo(0,0);}}>Edit settings</button>{site.checked_at&&<button className="btn-light" onClick={()=>setHistory(history===site.source?'':site.source)}>Check history</button>}</div>
        {history===site.source && <div className="mt-3"><VersionHistory base="/api/agents/feed/versions" source={site.source}/></div>}</div>)}</section>
    {snapshot && <section className="panel p-5 sm:p-6"><h2 className="text-xl font-semibold">Discovered publications</h2><p className="mt-1 text-sm text-muted">Discovery does not approve an obligation. Open a notice to find its circular, or prepare a directly linked PDF for intake.</p><details className="mt-2"><summary className="cursor-pointer py-2 font-semibold">Latest notices · {snapshot.items.length}</summary><ul className="divide-y divide-line">{snapshot.items.map(item=><li className="py-3" key={item.source+item.url}><a className="break-data text-sm font-semibold text-plum underline" href={item.url} target="_blank" rel="noreferrer">{item.title}</a><p className="text-xs text-muted">{snapshot.sources.find(site=>site.source===item.source)?.name || item.source} · {item.baseline?'Baseline':'New publication'}</p>{/\.pdf(?:\?|$)/i.test(item.url)&&<button className="btn-light mt-1" onClick={()=>prepare(item)}>Prepare PDF intake</button>}</li>)}</ul></details></section>}
  </div>;
}
