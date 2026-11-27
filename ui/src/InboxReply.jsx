import { useCallback, useEffect, useState } from 'react';
import { EmailReply } from './EmailReply.jsx';

export function InboxReply() {
  const params = new URLSearchParams(location.search);
  const request = params.get('request');
  const choice = params.get('decision');
  const capture = new URLSearchParams(location.hash.slice(1)).get('message');
  const decision = choice==='accept'?'Accept':choice==='decline'?'Decline':null;
  const [data,setData] = useState(null);
  const [selected,setSelected] = useState('');
  const [error,setError] = useState('');
  const refresh = useCallback(async()=>{
    try {
      if (!/^[a-f0-9-]{36}$/.test(request||'')) throw Error('Invalid approval request.');
      const response=await fetch(`/api/inbox-requests/${request}`,{cache:'no-store',signal:AbortSignal.timeout(12000)});
      if (!response.ok) throw Error(response.status===404?'This message is not a delivered approval request.':'Could not load this request. Try again.');
      const record=await response.json();
      setData(record);setError('');setSelected(previous=>previous || (record.findings.length===1?record.findings[0].id:''));
    } catch(failure){setError(failure.message);}
  },[request]);
  useEffect(()=>{document.title='Reply to approval request · Clausework';refresh();},[refresh]);
  const finding=data?.findings.find(item=>item.id===selected);
  return <main className="space-y-4 p-4 text-ink sm:p-6">
    {error && <div role="alert">{error} <button className="btn-light" onClick={refresh}>Retry</button></div>}
    {!data && !error && <p role="status">Loading approval request…</p>}
    {data && <><header><p className="section-tag">Department approval</p><h1 className="mt-1 break-words text-xl font-semibold">{data.title}</h1><p className="mt-2 break-all text-sm text-muted">Reply from: {data.sender}</p>{data.reply_to && <p className="break-all text-sm text-muted">To: {data.reply_to}</p>}</header>
      {data.findings.length>1 && <label className="label">Finding to reply to<select className="field mt-1" value={selected} onChange={event=>setSelected(event.target.value)}><option value="">Choose one finding</option>{data.findings.map(item=><option key={item.id} value={item.id}>Finding {item.number} · {item.status==='awaiting_review'?'Pending':item.status}</option>)}</select></label>}
      {!data.findings.length && <p>No findings in this request.</p>}
      {finding && <><section className="space-y-2"><h2 className="font-semibold">Finding {finding.number} · Revision {finding.revision}</h2><p className="text-sm">{finding.answer}</p>
        <details><summary className="cursor-pointer font-semibold">Cited clauses</summary>{finding.citations?.map((citation,index)=><blockquote key={index} className="my-2 border-l-2 border-line pl-3 text-sm">{citation.quote}<cite className="mt-1 block not-italic text-muted">{citation.document} · {citation.locator}</cite></blockquote>)}</details></section>
        {finding.changed_since_mail && finding.status==='awaiting_review' ? <p>This finding was edited after the email was sent. <a className="font-semibold underline" target="_blank" rel="noreferrer" href={`/#case/${data.case_id}/finding/${finding.id}`}>Review the current finding in Clausework</a>.</p> : <EmailReply key={finding.id} finding={finding} revision={finding.revision} register={{ready:!error,refresh}} requestId={request} decision={decision} mailboxCapture={data.mailbox_signoff && decision && /^[A-Za-z0-9]{16,64}$/.test(capture||'') ? capture : null} inbox/>}</>}
    </>}
  </main>;
}
