import { useEffect, useRef, useState } from 'react';
import { Notice } from './Workbench.jsx';

export function EmailReply({finding, revision, register, inbox=false, requestId, decision, mailboxCapture}) {
  const [text,setText] = useState('');
  const [key,setKey] = useState('');
  const [receipt,setReceipt] = useState(null);
  const [error,setError] = useState('');
  const [busy,setBusy] = useState(false);
  const sending = useRef(false);
  const current = finding.status==='awaiting_review' && finding.revision===revision;
  const command = decision==='Accept'?'Approved':decision==='Decline'?'Rejected':null;
  const waiting = ['queued','waiting'].includes(receipt?.state);
  useEffect(()=>{
    if (!waiting) return;
    let stopped=false, timer;
    const controller=new AbortController();
    const check=async()=>{
      try {
        const response=await fetch(`/api/email-replies/${receipt.id}`,{cache:'no-store',signal:controller.signal});
        if (!response.ok) throw Error();
        const status=await response.json();
        if (stopped) return;
        setError('');setReceipt(previous=>({...previous,...status}));
        if (!['queued','waiting'].includes(status.state)) { await register.refresh(); return; }
      } catch { if (!stopped) setError('Cannot check delivery right now. No decision is confirmed.'); }
      if (!stopped) timer=setTimeout(check,2500);
    };
    check(); return ()=>{stopped=true;controller.abort();clearTimeout(timer);};
  },[receipt?.id,waiting,register.refresh]);
  const submit=async(event)=>{
    event.preventDefault();if(sending.current || !current || !register.ready)return;
    sending.current=true;setBusy(true);setError('');
    const delivery=event.nativeEvent.submitter?.value==='manual'?'manual':'demo';
    try {
      const body = command ? [command,text.trim()].filter(Boolean).join('\n') : text;
      const endpoint=mailboxCapture?`/api/inbox-requests/${requestId}/findings/${finding.id}/reply`:`/api/findings/${finding.id}/email-reply`;
      const auth=mailboxCapture?{'X-Mailpit-Message':mailboxCapture}:{'X-Officer-Key':key};
      const payload=mailboxCapture?{revision,text:body}:{revision,text:body,delivery,request_id:requestId};
      const response=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json',...auth},body:JSON.stringify(payload),signal:AbortSignal.timeout(12000)});
      const data=await response.json();
      if(!response.ok) throw Error(typeof data.detail==='string'?data.detail:'Could not authorize this email reply.');
      setReceipt(data);
    } catch(failure){setError(failure.message||'No receipt confirmed. Refresh the case before retrying.');}
    finally {setKey('');setBusy(false);sending.current=false;}
  };
  return <section className="panel space-y-3 p-5" aria-labelledby="email-reply-heading">
    <h2 id="email-reply-heading" className="text-xl font-semibold">{command?`${decision} this finding?`:'Reply by email'}</h2>
    <p className="text-sm text-muted">{command?`After confirmation, a reply marked “${command}” will be sent in this email thread.`:`Your reply applies to this finding only, revision ${revision}. The source clause stays unchanged.`}</p>
    {error && <Notice warning>{error}</Notice>}
    {receipt ? <><Notice warning={['blocked','expired'].includes(receipt.state)}>{receipt.state==='applied'?'Email decision recorded. The case and audit trail are updated.':receipt.state==='blocked'?receipt.detail||'The reply could not be applied.':receipt.state==='expired'?'The authorization expired. No decision was recorded.':'Waiting for the authorized reply in Mailpit. No decision is confirmed yet.'}</Notice>
      {waiting && receipt.body && <div className="space-y-2 text-sm"><p>Reply to the original approval request from <strong>{receipt.sender}</strong> to {receipt.recipient}. Paste this text above the quoted message within ten minutes. Keep the original thread.</p><pre className="whitespace-pre-wrap break-all rounded bg-lilac p-3">{receipt.body}</pre></div>}
      {current && ['blocked','expired'].includes(receipt.state) && <button type="button" className="btn-light" onClick={()=>setReceipt(null)}>Write another reply</button>}</> : !current ? <Notice warning>This revision is no longer pending. No email decision can be made from this link.</Notice> : <form onSubmit={submit} className="space-y-3">
      <label className="label">{command?'Review note (optional)':'Reply message'}<textarea className="field mt-1" required={!command} maxLength={command?5490:5500} rows={command?2:3} placeholder={command?'Add a reason for the audit trail':'Approved or Rejected\nOptional review note'} value={text} onChange={event=>setText(event.target.value)}/></label>
      {!command && <p className="text-xs text-muted">Use Approved or Rejected alone on the first line. For an edited finding, an approval note must start with “Evidence checked:” and explain what you checked.</p>}
      {mailboxCapture ? <p className="text-xs text-muted">This decision will be recorded under the department’s demo mailbox, not a named officer.</p> : <><label className="label">Officer key for email reply<input className="field mt-1" type="password" required autoComplete="off" value={key} onChange={event=>setKey(event.target.value)}/></label>
      <p className="text-xs text-muted">The key authorizes your reply and is never included in the email.</p></>}
      <div className="flex flex-wrap gap-2"><button className="btn-primary" value="demo" disabled={busy||!register.ready}>{command?(decision==='Accept'?'Confirm acceptance':'Confirm decline'):inbox?'Send reply':'Send reply via Mailpit'}</button>{!inbox && <button className="btn-light" value="manual" disabled={busy||!register.ready}>Get code for an email client</button>}</div>
    </form>}
  </section>;
}
