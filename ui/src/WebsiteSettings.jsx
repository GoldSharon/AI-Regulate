import {useState} from 'react';

export async function send(path, options={}) {
  const response = await fetch(path,{cache:'no-store',signal:AbortSignal.timeout(65000),...options});
  const data = await response.json().catch(()=>null);
  if (!response.ok || !data) throw Error(typeof data?.detail==='string'?data.detail:`Request unsuccessful (HTTP ${response.status}).`);
  return data;
}
export const json = value => ({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
export const initialWebsite = {name:'',url:'',automatic:false,interval_minutes:60};
export function fetchWebsite(source) {return send(`/api/agents/websites/${encodeURIComponent(source)}/fetch`,{method:'POST'});}

export function WebsiteSettings({initial=initialWebsite,value,onChange,busy,onSave,onCancel}) {
  const [draft,setDraft]=useState(()=>({name:initial.name,url:initial.url,automatic:initial.automatic,interval_minutes:initial.interval_minutes??60}));
  const website=value??draft, setWebsite=onChange??setDraft;
  return <form className="mt-4 max-w-2xl space-y-3" onSubmit={event=>{event.preventDefault();onSave(website);}}>
    <label className="label">Website name<input className="field mt-1" required maxLength="100" value={website.name} onChange={event=>setWebsite({...website,name:event.target.value})}/></label>
    <label className="label">Regulator website URL<input className="field mt-1" type="url" required readOnly={!!initial.source} maxLength="2048" value={website.url} onChange={event=>setWebsite({...website,url:event.target.value})}/></label>
    <label className="label">Fetch mode<select className="field mt-1" value={website.automatic?'auto':'manual'} onChange={event=>setWebsite({...website,automatic:event.target.value==='auto'})}><option value="manual">Manual only</option><option value="auto">Automatic monitoring + manual fetch</option></select></label>
    {website.automatic && <label className="label">Check interval (minutes)<input type="number" className="field mt-1" min="5" max="10080" required value={website.interval_minutes} onChange={event=>setWebsite({...website,interval_minutes:event.target.value===''?'':Number(event.target.value)})}/></label>}
    <div className="flex gap-2"><button className="btn-primary" disabled={busy}>Save website</button>{onCancel && <button type="button" className="btn-light" disabled={busy} onClick={onCancel}>Cancel</button>}</div>
  </form>;
}
