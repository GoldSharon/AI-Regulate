import {useEffect, useRef, useState} from 'react';
import {reviewBreakdown, reviewStates} from './reviewMetrics.js';
import {Icon} from './Visuals.jsx';

const filters=[{key:'total',name:'Total findings',color:'#164f99'},...reviewStates];
const dimensions=[['team','Department / owner'],['unit','Institution / business unit'],['issuer','Issuing regulator']];
const statusName = key => filters.find(option=>option.key===key)?.name || 'Other status';

function FindingDetails({data, selection, setSelection, close}) {
  const dialog=useRef(null);
  const [limit,setLimit]=useState(20);
  useEffect(()=>{const node=dialog.current, opener=document.activeElement;node.showModal();return ()=>{node.close();if(opener?.isConnected)opener.focus({preventScroll:true});};},[]);
  const group=data.groups.find(item=>item.key===selection.group);
  const rows=data.rows.filter(row=>(selection.group===null || row.group===selection.group) && (selection.status==='total' || row.status===selection.status));
  const title=group?.label || (selection.group===null?'All groups':'Group no longer in register');
  return <dialog ref={dialog} aria-labelledby="finding-drill-title" onCancel={event=>{event.preventDefault();close();}} onClick={event=>{if(event.target===event.currentTarget)close();}} className="w-[min(48rem,94vw)] max-w-none max-h-[88dvh] rounded-xl border border-line p-0 text-ink shadow-xl backdrop:bg-navy/55">
    <div className="p-4 sm:p-6"><div className="flex items-start justify-between gap-4"><div><p className="section-tag">Finding details</p><h2 id="finding-drill-title" className="break-data mt-1 text-2xl font-semibold">{title}</h2></div><button onClick={close} className="btn-light" aria-label="Close finding details"><Icon name="close" size={16}/></button></div>
    <label className="label mt-4">Review status<select className="field mt-1 max-w-xs" value={selection.status} onChange={event=>{setLimit(20);setSelection({...selection,status:event.target.value});}}>{filters.map(item=><option value={item.key} key={item.key}>{item.name}</option>)}</select></label>
    <p role="status" className="my-3 text-sm text-muted">{rows.length} matching {rows.length===1?'finding':'findings'}</p>
    {!rows.length && <p className="rounded-lg bg-paper p-3 text-sm">No findings match this selection.</p>}
    <ul className="divide-y divide-line">{rows.slice(0,limit).map(({finding,source,status,owner,issuer,unit})=><li key={source.id+':'+finding.id} className="py-3"><p className="break-data text-xs font-semibold text-muted">{source.title} · {statusName(status)}</p><a className="break-data my-1 inline-block py-1 font-semibold text-plum underline" href={`#case/${encodeURIComponent(source.id)}/finding/${encodeURIComponent(finding.id)}`} onClick={close}>{finding.answer || 'Open finding'}</a><p className="break-data text-xs leading-relaxed text-muted">Owner: {owner} · Institution: {unit} · Issuer: {issuer}<br/>Severity: {finding.severity || 'Not assessed'} · Due: {finding.deadline || 'Not established'}</p></li>)}</ul>
    {limit<rows.length && <button className="btn-light" onClick={()=>setLimit(limit+20)}>Show more findings</button>}
    {group && !group.counts.total && group.cases.size>0 && <div className="mt-3"><h3 className="text-sm font-semibold">Source cases with no findings yet</h3>{[...group.cases.values()].map(source=><a key={source.id} className="block py-2 text-sm text-plum underline" href={`#case/${encodeURIComponent(source.id)}`} onClick={close}>{source.title}</a>)}</div>}</div>
  </dialog>;
}

export function ReviewAnalytics({cases}) {
  const [dimension,setDimension]=useState('team');
  const [selection,setSelection]=useState(null);
  const data=reviewBreakdown(cases,dimension), max=Math.max(1,...(data?.groups.map(group=>group.counts.total)||[]));
  const states=reviewStates.filter(item=>item.key!=='other' || data?.totals.other);
  return <section aria-labelledby="review-analytics-title" className="panel p-4 sm:p-6"><p className="section-tag">Review performance</p><h2 id="review-analytics-title" className="mt-1 text-2xl font-semibold">Findings and sign-off</h2><p className="mt-1 text-sm text-muted">Each finding counts once. Signed off means officer-approved, not remediated.</p>
    <div className="mt-4 grid grid-cols-2 gap-2 lg:grid-cols-4">{filters.slice(0,4).map(item=><button type="button" key={item.key} disabled={!data} onClick={()=>setSelection({group:null,status:item.key})} className="rounded-lg border border-line px-3 py-3 text-left hover:border-plum hover:bg-paper disabled:cursor-default" aria-label={`View ${item.name.toLowerCase()}: ${data?.totals[item.key] ?? 'unavailable'}`}><span className="flex items-center gap-2 text-xs font-semibold text-muted"><span className="size-2 shrink-0 rounded-full" style={{backgroundColor:item.color}}/>{item.name}</span><span className="mt-1 flex items-end justify-between"><strong className="text-3xl font-semibold tabular-nums">{data?.totals[item.key] ?? '—'}</strong><Icon name="chevron" size={15}/></span></button>)}</div>
    <div className="mt-6 flex flex-wrap items-end justify-between gap-3"><div><h3 className="font-semibold">Review workload by group</h3><p className="text-xs text-muted">Select a bar to inspect the underlying findings.</p></div><label className="text-xs font-semibold text-muted">Group by<select className="field mt-1 block" value={dimension} onChange={event=>setDimension(event.target.value)}>{dimensions.map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label></div>
    <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">{states.map(state=><span className="flex items-center gap-1.5" key={state.key}><span className="size-2 rounded-sm" style={{backgroundColor:state.color}}/>{state.name}</span>)}</div>
    <ul className="mt-2 max-h-[28rem] divide-y divide-line overflow-y-auto">{data?.groups.map(group=><li key={group.key}><button type="button" className="grid w-full gap-2 rounded-md px-1.5 py-3 text-left hover:bg-paper sm:grid-cols-[minmax(8rem,1fr)_minmax(0,2fr)_auto] sm:items-center" onClick={()=>setSelection({group:group.key,status:'total'})} aria-label={`View ${group.label}: ${group.counts.total} findings`}><span className="break-data text-sm font-semibold">{group.label}</span><span><span aria-hidden="true" className="flex h-3 w-full overflow-hidden rounded-sm bg-[#e7edf2]">{states.map(state=><span key={state.key} style={{width:`${group.counts[state.key]*100/max}%`,backgroundColor:state.color}}/>)}</span><span className="mt-1 block text-xs text-muted">{states.map(state=>`${group.counts[state.key]} ${state.name.toLowerCase()}`).join(' · ')}</span></span><span className="flex items-center gap-1 text-sm font-semibold tabular-nums">{group.counts.total} total <Icon name="chevron" size={14}/></span></button></li>)}</ul>
    {!data ? <p className="mt-3 text-sm text-muted">The full findings register is unavailable.</p> : !data.groups.length && <p className="mt-3 text-sm text-muted">No groups to chart yet.</p>}
    {selection && data && <FindingDetails data={data} selection={selection} setSelection={setSelection} close={()=>setSelection(null)}/>}
  </section>;
}
