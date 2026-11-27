import { useEffect, useReducer, useRef, useState } from 'react';
import { Icon } from './Visuals.jsx';
import { FindingList, reviewStatuses } from './FindingList.jsx';
import {VersionHistory} from './VersionHistory.jsx';
import {WebsiteSettings, fetchWebsite, json, send} from './WebsiteSettings.jsx';

const departments = {
  RBI: { name: 'Reserve Bank of India', icon: 'bank', color: 'bg-[#e1efeb] text-[#225948]' },
  SEBI: { name: 'Securities and Exchange Board of India', icon: 'chart', color: 'bg-[#e8edf9] text-[#3b538e]' },
  IRDAI: { name: 'Insurance Regulatory and Development Authority of India', icon: 'shield', color: 'bg-[#faeddf] text-[#89521a]' },
};
const metrics = [
  ['pending', 'Pending'], ['approved', 'Approved'], ['rejected', 'Rejected'],
];

const isOverview = data => data?.totals && Object.keys(departments).every(code => data.departments?.[code]);
const isDiscoverySummary = data => data && (data.sensitive_fields === null || (Number.isSafeInteger(data.sensitive_fields) && data.sensitive_fields >= 0));
const isPolicyList = data => Array.isArray(data?.policies) && Number.isInteger(data.withheld_findings);
const isMonitor = data => Array.isArray(data?.sources) && Array.isArray(data.items) && Number.isSafeInteger(data.publications);

async function readJson(path, signal) {
  const response = await fetch(path, {cache: 'no-store', signal});
  if (!response.ok) throw Error();
  return response.json();
}

function useDashboardData(path, isValid, refreshMs = 10000, load = readJson) {
  const [state, setState] = useState({data: null, failed: false});
  const [attempt,refresh]=useReducer(count=>count+1,0);
  useEffect(() => {
    let active = true, timer, reading = false;
    const controller = new AbortController();
    async function read() {
      if (!active || reading || document.hidden) return;
      clearTimeout(timer);
      reading = true;
      try {
        const data = await load(path, AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]));
        if (!isValid(data)) throw Error();
        if (active) setState({data, failed: false});
      } catch {
        if (active) setState({data: null, failed: true});
      } finally {
        reading = false;
        if (active) timer = setTimeout(read, refreshMs);
      }
    }
    read();
    document.addEventListener('visibilitychange', read);
    window.addEventListener('online', read);
    window.addEventListener('focus', read);
    return () => { active = false; clearTimeout(timer); controller.abort(); document.removeEventListener('visibilitychange', read); window.removeEventListener('online', read); window.removeEventListener('focus', read); };
  }, [path, isValid, refreshMs, load, attempt]);
  return {...state,refresh};
}

function Count({value}) {
  return Number.isSafeInteger(value) ? value.toLocaleString() : <><span aria-hidden="true">—</span><span className="sr-only">Not available</span></>;
}

function SensitiveFields() {
  const {data, failed} = useDashboardData('/api/agents/discovery/summary', isDiscoverySummary);
  const note = failed ? 'Scan count unavailable' : !data ? 'Loading scan count…' : data.sensitive_fields === null ? 'No completed scan yet' : `Latest completed scan · v${data.version}${data.database ? ' · '+data.database : ''}`;
  return <div className="min-w-0 border-l-2 border-line pl-3">
    <dt className="text-xs font-medium text-muted"><a href="#discovery" className="text-plum underline underline-offset-2">Sensitive data fields</a></dt>
    <dd className="mt-1"><span className="text-2xl font-semibold leading-none tabular-nums"><Count value={data?.sensitive_fields}/></span><span className="mt-1 block text-xs text-muted">{note}</span></dd>
  </div>;
}

function Summary({values, showSensitiveFields}) {
  return <section className="panel overflow-hidden" aria-label="Summary">
    <dl className={'grid gap-3 p-4 sm:p-5 '+(showSensitiveFields ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-3')}>{metrics.map(([key,label]) => <div key={key} className="min-w-0 border-l-2 border-line pl-3"><dt className="text-xs font-medium text-muted">{label}</dt><dd className="mt-1 text-2xl font-semibold leading-none tabular-nums"><Count value={values?.[key]}/></dd></div>)}{showSensitiveFields && <SensitiveFields/>}</dl>
  </section>;
}

function DepartmentCard({code, values}) {
  const {name, icon, color} = departments[code];
  return <article className="panel relative flex flex-col p-5 hover:border-violet focus-within:outline focus-within:outline-2 focus-within:outline-violet">
    <div className="flex items-center gap-3"><span className={'grid size-10 place-items-center rounded-lg '+color}><Icon name={icon} size={21}/></span><h3 className="text-2xl font-semibold"><a href={'#dept/'+code} aria-label={'Open '+code+' dashboard'} className="after:absolute after:inset-0 after:rounded-xl">{code}</a></h3><Icon name="arrow" size={17} className="ml-auto text-muted"/></div>
    <p className="mt-3 min-h-10 text-sm text-muted">{name}</p>
    <dl className="mt-3 divide-y divide-line border-t border-line">{metrics.map(([key,label]) => <div key={key} className="flex items-center justify-between gap-2 py-2.5"><dt className="text-sm text-muted">{label}</dt><dd className="font-semibold tabular-nums"><Count value={values?.[key]}/></dd></div>)}</dl>
  </article>;
}

function PublicationLinks({site, items}) {
  const [limit, setLimit] = useState(20);
  if (!items.length) return <p className="text-sm text-muted">{site.error ? 'The last check failed. No publications have been recorded yet.' : 'No publications recorded yet.'}</p>;
  return <><ul aria-label={`${site.name} publications`} className="divide-y divide-line">{items.slice(0, limit).map(item => <li key={item.url}>
    <a href={item.url} target="_blank" rel="noreferrer" className="flex min-h-11 items-center gap-3 py-2 text-sm font-medium text-plum hover:underline"><Icon name="file" size={16} className="shrink-0"/><span className="break-data">{item.title}</span></a>
  </li>)}</ul>{items.length > limit && <button type="button" className="btn-light mt-2" onClick={()=>setLimit(count=>count+20)}>Show more publications</button>}</>;
}

async function readFeedArchive(source, signal) {
  const base = '/api/agents/feed/versions';
  const query = '?' + new URLSearchParams({source});
  const versions = await readJson(base + query, signal);
  if (!Array.isArray(versions)) throw Error();
  if (!versions.length) return [];
  const record = await readJson(`${base}/${versions[0].version}${query}`, signal);
  return record.snapshot.items.filter(item=>item.source===source).sort((first, second)=>second.first_seen.localeCompare(first.first_seen));
}

function ArchivedPublications({site}) {
  const {data, failed} = useDashboardData(site.source, Array.isArray, 60000, readFeedArchive);
  return data ? <PublicationLinks site={site} items={data}/> : <p role="status" className="text-sm text-muted">{failed ? 'Couldn’t load publications. We’ll try again shortly.' : 'Loading publications…'}</p>;
}

function MonitoredWebsites() {
  const {data,failed,refresh}=useDashboardData('/api/agents/monitor',isMonitor,10000);
  const [detail,setDetail]=useState('');
  const [pending,setPending]=useState('');
  const [message,setMessage]=useState('');
  const locked=useRef(false);
  const sites=data?.sources??[];
  const scanning=sites.filter(site=>site.scanning || pending===`fetch-${site.source}`);
  const automatic=sites.filter(site=>site.automatic).length;
  const act=async(key,operation)=>{
    if(locked.current)return;
    locked.current=true;setPending(key);setMessage('');
    try{setMessage(await operation());}catch(error){setMessage(error.message||'Request could not be confirmed. Refresh sources before retrying.');}
    finally{locked.current=false;setPending('');refresh();}
  };
  const toggle=key=>setDetail(current=>current===key?'':key);
  return <section className="panel p-5 sm:p-6" aria-labelledby="monitored-heading">
    <div className="flex flex-wrap items-center justify-between gap-3"><h2 id="monitored-heading" className="text-xl font-semibold">Actively Scanned Website</h2><button type="button" className="btn-light" onClick={refresh}><Icon name="refresh" size={16}/>Refresh sources</button></div>
    {data && <div className="mt-2 space-y-1 text-sm text-muted"><p>{sites.length} registered · {automatic} on automatic monitoring</p><p role="status" className="break-data">{scanning.length ? `Scanning now: ${scanning.map(site=>site.name).join(', ')}` : 'No scan in progress.'}</p></div>}
    {message && <p role="status" className="mt-3 text-sm font-medium">{message}</p>}
    {!sites.length ? <p role="status" className="pt-4 text-sm text-muted">{failed ? 'Couldn’t load monitored websites. We’ll try again shortly.' : !data ? 'Loading websites…' : 'No websites registered yet.'}</p> : <ul className="mt-3 divide-y divide-line border-t border-line">{sites.slice(0,2).map(site=>{
      const fetchKey=`fetch-${site.source}`, edit=`settings-${site.source}`, history=`history-${site.source}`, publications=`publications-${site.source}`;
      const lastCheck=site.checked_at ? new Date(site.checked_at).toLocaleString() : null;
      return <li key={site.source} className="py-4 last:pb-0">
        <a className="break-data font-semibold text-plum underline underline-offset-2" href={site.url} target="_blank" rel="noreferrer">{site.name||site.source}</a>
        <p className="mt-1 text-sm text-muted">{site.automatic?`Automatic · every ${site.interval_minutes} min`:'Manual only'} · {site.error?<span className="font-medium text-[#854600]">Last check failed{lastCheck && ` · ${lastCheck}`}</span>:lastCheck?`Last checked ${lastCheck}`:'Not yet checked'}</p>
        <div className="mt-2 flex flex-wrap gap-2"><button className="btn-light" disabled={!!pending||site.scanning} onClick={()=>act(fetchKey,async()=>{
          const result=await fetchWebsite(site.source);
          return result.status==='failed'?`${site.name}: ${result.error}`:result.status==='in_progress'?`${site.name}: scan already in progress.`:`${site.name}: ${result.observed} notices observed · ${result.baseline?'initial baseline recorded':`${result.new} new`}.`;
        })}>{site.scanning||pending===fetchKey?'Scanning…':'Fetch now'}</button>
        <button className="btn-light" aria-expanded={detail===edit} disabled={!!pending} onClick={()=>toggle(edit)}>Edit settings</button>
        <button className="btn-light" aria-expanded={detail===history} disabled={!site.checked_at} onClick={()=>toggle(history)}>Check history</button>
        <button className="btn-light" aria-label={`Publications for ${site.name}`} aria-expanded={detail===publications} onClick={()=>toggle(publications)}>Publications</button></div>
        {detail===edit && <WebsiteSettings initial={site} busy={!!pending} onCancel={()=>setDetail('')} onSave={values=>act(edit,async()=>{const saved=await send('/api/agents/websites',json(values));setDetail('');return `${saved.name}: settings saved.`;})}/>}
        {detail===history && <div className="mt-3"><VersionHistory base="/api/agents/feed/versions" source={site.source}/></div>}
        {detail===publications && <div className="mt-3">{data.publications>data.items.length?<ArchivedPublications site={site}/>:<PublicationLinks site={site} items={data.items.filter(item=>item.source===site.source)}/>}</div>}
      </li>;
    })}</ul>}
    {sites.length>2 && <a href="#sources/websites" className="mt-4 inline-flex min-h-11 items-center gap-2 font-semibold text-plum underline underline-offset-2">More websites ({sites.length-2})<Icon name="arrow" size={16}/></a>}
  </section>;
}

function DepartmentFindings({department, sources}) {
  const {data, failed} = useDashboardData(`/api/rule-changes?department=${department}`, Array.isArray);
  const [status, setStatus] = useState('all');
  const rows = status === 'all' ? data : data?.filter(row => row.status === status);
  return <section className="panel" aria-labelledby="department-findings">
    <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line p-5">
      <div><h2 id="department-findings" className="text-xl font-semibold">{department} findings</h2><p className="mt-1 text-sm text-muted">Select a finding to see its cited clauses and review details.</p></div>
      <label className="label">Status<select className="field mt-1" value={status} onChange={event=>setStatus(event.target.value)}>
        <option value="all">All</option>{Object.entries(reviewStatuses).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select></label>
    </div>
    {rows?.length ? <FindingList rows={rows} department={department}/> : <p className="p-5 text-sm text-muted" role="status">{!data ? (failed ? 'Couldn’t load findings. We’ll try again shortly.' : 'Loading findings…') : status !== 'all' ? `No ${reviewStatuses[status].toLowerCase()} findings for ${department}.` : sources === 0 ? `No sources have been assigned to ${department} yet.` : `No findings for ${department} yet.`}</p>}
  </section>;
}

function DepartmentPolicies({department}) {
  const {data, failed} = useDashboardData(`/api/departments/${department}/policies`, isPolicyList, 60000);
  return <section className="panel" aria-labelledby="department-policies">
    <div className="border-b border-line p-5"><h2 id="department-policies" className="text-xl font-semibold">{department} policies</h2><p className="mt-1 text-sm text-muted">Approved internal policy clauses referenced in {department} reviews.</p></div>
    {!data ? <p className="p-5 text-sm text-muted" role="status">{failed ? 'Couldn’t load policies. We’ll try again shortly.' : 'Loading policies…'}</p> : <>
      {data.withheld_findings > 0 && <p className="px-5 pt-4 text-sm text-muted" role="status">This list may be incomplete because some citations could not be verified.</p>}
      {data.policies.length === 0 ? <p className="p-5 text-sm text-muted">No verified policy links for {department} yet.</p> : <ul className="divide-y divide-line">{data.policies.map(policy => <li key={`${policy.document}/${policy.id}/${policy.source_sha256}`} className="break-data p-5">
        <h3 className="font-semibold">{policy.id} · {policy.title || policy.handbook}</h3>
        <blockquote className="my-3 border-l-2 border-line pl-3 text-sm leading-relaxed">{policy.text}</blockquote>
        <p className="text-xs text-muted">Policy source: {policy.handbook} · {policy.document} · {policy.locator}</p>
      </li>)}</ul>}
    </>}
  </section>;
}

export function Dashboard({heading, department}) {
  const {data, failed} = useDashboardData('/api/departments/overview', isOverview);
  const [showPolicies, setShowPolicies] = useState(false);
  const unit = departments[department];
  const values = unit ? data?.departments[department] : data?.totals;
  return <div className="space-y-6 py-3 sm:space-y-7 sm:py-5">
    <header className="flex flex-wrap items-end justify-between gap-4"><div className="min-w-0"><p className="mb-2 text-xs font-semibold uppercase tracking-widest text-muted">{unit ? <a href="#dashboard" className="inline-flex min-h-8 items-center text-plum underline">All departments</a> : 'Workspace overview'}</p><h1 ref={heading} tabIndex="-1" className="w-fit text-3xl font-semibold tracking-tight sm:text-4xl">{unit ? department+' dashboard' : 'Compliance dashboard'}</h1><p className="mt-2 text-sm text-muted">{unit ? unit.name : 'Track the review status of findings by department.'}</p></div>
      {unit ? <button type="button" className="btn-primary" aria-controls="department-register" onClick={()=>setShowPolicies(open=>!open)}><Icon name={showPolicies ? 'back' : 'book'} size={16}/>{showPolicies ? 'Back' : 'List policies'}</button> : <a href="#sources" className="btn-primary"><Icon name="file" size={16}/>Add a source</a>}
    </header>
    {!data && <p role="status" className="text-sm text-muted">{failed ? 'We couldn’t load these counts. We’ll try again shortly.' : 'Loading department totals…'}</p>}
    <Summary values={values} showSensitiveFields={!unit}/>
    {unit && <div id="department-register"><div hidden={showPolicies}><DepartmentFindings department={department} sources={values?.sources}/></div>{showPolicies && <DepartmentPolicies department={department}/>}</div>}
    {!unit && <section aria-labelledby="department-heading"><h2 id="department-heading" className="mb-3 text-xl font-semibold">Departments</h2><div className="grid gap-4 md:grid-cols-3">{Object.keys(departments).map(code => <DepartmentCard key={code} code={code} values={data?.departments[code]}/>)}</div></section>}
    {!unit && <MonitoredWebsites/>}
    <div className="space-y-1 border-t border-line pt-4 text-xs leading-relaxed text-muted">{!unit && data?.unassigned_findings>0 && <p>Findings with no assigned department are included in the overall totals only.</p>}{!data && <p>A dash means the count isn’t available yet.</p>}</div>
  </div>;
}
