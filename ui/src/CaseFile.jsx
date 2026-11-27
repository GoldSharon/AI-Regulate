import { useRef, useState } from 'react';
import { Icon } from './Visuals.jsx';
import { Badge, Notice, statusTone } from './Workbench.jsx';
import {
  attestation,
  evidenceLabel,
  list,
  present,
  readable,
  reviewPayload,
  scoreText,
  validRevision,
  validateReview,
  valueOr,
  wasEdited,
} from './model.js';

import { EmailReply } from './EmailReply.jsx';

function CardTitle({ icon, children }) {
  return (
    <h2 className="flex items-center gap-2.5 text-lg font-semibold">
      <Icon name={icon} size={19} className="text-violet" />
      {children}
    </h2>
  );
}

function Evidence({ finding }) {
  const label = evidenceLabel(finding);
  const checked = finding.verification?.citations_valid;
  return (
    <section className="panel p-5 sm:p-6">
      <CardTitle icon="book">Source evidence</CardTitle>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge tone={label === 'Citation check passed' ? 'green' : 'amber'}>{label}</Badge>
        <Badge tone={finding.severity==='high'?'amber':'neutral'}>Finding severity: {finding.severity || 'not assessed'}</Badge>
        {label === 'Partial citation details' && (
          <span className="text-xs text-muted">
            Backend citation check: {checked === true ? 'passed' : checked === false ? 'failed' : 'unknown'}
          </span>
        )}
      </div>
      {present(finding.verification?.judge) && (
        <p className="break-data mt-3 text-sm text-muted">
          Interpretation check: {readable(finding.verification.judge)}.
        </p>
      )}
      {list(finding.citations).map((citation, index) => (
        <figure key={index} className="mt-4 rounded-r-md border-l-[3px] border-[#7eaacf] bg-paper p-4">
          <figcaption className="break-data text-sm font-semibold">
            {valueOr(citation.document, 'Document not supplied')}{' '}
            <span className="font-normal text-muted">/ {valueOr(citation.locator, 'Locator not supplied')}</span>
          </figcaption>
          <blockquote className="break-data mt-2 max-w-prose font-serif text-[17px] leading-relaxed">
            {valueOr(citation.quote, 'Quote not supplied.')}
          </blockquote>
          <p className="break-data mt-1 font-mono text-xs text-muted">
            {valueOr(citation.id, 'Citation ID not supplied')}
          </p>
        </figure>
      ))}
    </section>
  );
}

function History({ finding }) {
  const history = list(finding.history);
  return (
    <section className="panel p-5 sm:p-6">
      <CardTitle icon="clock">Review history</CardTitle>
      {!history.length ? (
        <p className="mt-3 text-sm text-muted">
          {Array.isArray(finding.history) && !finding.history.length
            ? 'No officer decisions recorded.'
            : 'Review history not reported.'}
        </p>
      ) : (
        <ol className="mt-3 divide-y divide-line">
          {history.map((entry, index) => (
            <li key={index} className="py-3">
              <p className="break-data text-sm">
                <strong className="capitalize">{readable(entry.decision)}</strong> ·{' '}
                {valueOr(entry.actor, 'Actor not reported')} ·{' '}
                <span className="font-mono text-xs">
                  Rev {validRevision(entry.revision) ? entry.revision : 'unknown'}
                </span>
              </p>
              <p className="break-data mt-1 text-sm text-muted">{valueOr(entry.note, 'No note reported.')}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function ReviewForm({ finding, register, busy, submitReview }) {
  const [decision, setDecision] = useState('approve');
  const [note, setNote] = useState('');
  const [answer, setAnswer] = useState(valueOr(finding.answer, ''));
  const [action, setAction] = useState(valueOr(finding.action, ''));
  const [severity,setSeverity] = useState(finding.severity || '');
  const [problem, setProblem] = useState('');
  const password = useRef(null);
  const terminal = ['approved', 'rejected'].includes(finding.status);
  const incomplete = decision === 'approve' && evidenceLabel(finding) !== 'Citation check passed';
  const disabled =
    terminal ||
    incomplete ||
    !register.ready ||
    Boolean(busy) ||
    !validRevision(finding.revision) ||
    !present(finding.id);
  const edited = wasEdited(finding);
  const submit = async (event) => {
    event.preventDefault();
    if (disabled) return;
    const key = password.current.value;
    const nextAnswer = decision === 'edit' ? answer : valueOr(finding.answer, '');
    const nextAction = decision === 'edit' ? action : valueOr(finding.action, '');
    const error = validateReview(finding, decision, note, nextAnswer, nextAction, key, severity);
    setProblem(error);
    if (error) return;
    password.current.value = '';
    await submitReview(finding.id, key, reviewPayload(decision, finding.revision, note, nextAnswer, nextAction, severity!==finding.severity ? severity : undefined));
  };
  return (
    <section className="panel p-5 sm:p-6">
      <CardTitle icon="shield">Officer decision</CardTitle>
      {!terminal && <p className="mt-2 text-sm leading-relaxed text-muted">Check the source evidence before recording a decision. The agent cannot sign off.</p>}
      {terminal ? (
        <p className="mt-3 text-sm text-muted">
          This revision is {finding.status}. Its review history is available in the case file.
          {finding.status==='approved' && finding.severity==='high' && <> <a href="#tickets" className="font-semibold text-plum underline">View tickets and email status</a>.</>}
        </p>
      ) : (
        <form className="mt-5 space-y-4" onSubmit={submit} autoComplete="off">
          <fieldset disabled={Boolean(busy)}>
            <legend className="label">Decision</legend>
            <div className="grid grid-cols-3 gap-1 rounded-lg bg-paper p-1">
              {['approve', 'edit', 'reject'].map((value) => (
                <label key={value} className="relative min-w-0">
                  <input
                    className="peer sr-only"
                    type="radio"
                    name="decision"
                    value={value}
                    checked={decision === value}
                    onChange={() => {
                      setDecision(value);
                      setProblem('');
                    }}
                  />
                  <span className="flex min-h-11 cursor-pointer items-center justify-center rounded-md border border-transparent px-1 text-sm font-semibold capitalize text-muted peer-checked:border-violet peer-checked:bg-white peer-checked:text-plum peer-focus-visible:outline peer-focus-visible:outline-[3px] peer-focus-visible:outline-violet">
                    {value}
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          {decision === 'edit' && (
            <>
              <Notice>Saving an edit creates a revision for another review. It does not approve the finding.</Notice>
              <div><label className="label" htmlFor="review-severity">Finding severity</label><select id="review-severity" className="field mt-1" value={severity} onChange={event=>setSeverity(event.target.value)}>{!severity && <option value="">Not assessed</option>}{['informational','low','medium','high'].map(value=><option key={value} value={value}>{value}</option>)}</select></div>
              <div>
                <label className="label" htmlFor="review-answer">
                  Revised answer
                </label>
                <textarea
                  id="review-answer"
                  className="field"
                  rows="4"
                  value={answer}
                  onChange={(event) => setAnswer(event.target.value)}
                />
              </div>
              <div>
                <label className="label" htmlFor="review-action">
                  Proposed action
                </label>
                <textarea
                  id="review-action"
                  className="field"
                  rows="2"
                  value={action}
                  onChange={(event) => setAction(event.target.value)}
                />
              </div>
            </>
          )}
          {edited && decision === 'approve' && (
            <Notice warning>
              Edited finding: check the cited evidence yourself. Start your approval note with{' '}
              <strong>{attestation}</strong> and describe what you checked. This also applies to non-gaps.
            </Notice>
          )}
          {decision==='approve' && finding.severity==='high' && <Notice warning>Approval opens a high-severity ticket and queues email to the officer-managed list. If no recipients are configured, the alert is held. Editing or rejecting will not send email.</Notice>}
          {decision === 'approve' && finding.severity!=='high' && ['covered', 'changed'].includes(finding.kind) && (
            <p className="text-sm leading-relaxed text-muted">
              Signing off this {finding.kind} finding records your decision without dispatching an owner task.
            </p>
          )}
          <div>
            <label className="label" htmlFor="review-note">
              Review note
            </label>
            <textarea
              id="review-note"
              className="field"
              rows="3"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
          <div>
            <label className="label" htmlFor="officer-key">
              Officer key
            </label>
            <input
              id="officer-key"
              type="password"
              className="field"
              ref={password}
              autoComplete="off"
              spellCheck="false"
              aria-describedby="key-help"
            />
            <p id="key-help" className="mt-1.5 text-xs text-muted">
              Used for this submission only. Never stored.
            </p>
          </div>
          {problem && <Notice warning>{problem}</Notice>}
          {incomplete && (
            <p className="text-sm text-muted">
              Approval needs complete citations and a successful citation check. Obtain verified evidence first.
            </p>
          )}
          {!register.ready && <p className="text-sm text-muted">Refresh the register before submitting a decision.</p>}
          {(!present(finding.id) || !validRevision(finding.revision)) && (
            <p className="text-sm text-muted">Review unavailable: missing finding ID or revision.</p>
          )}
          <button className="btn-primary w-full" disabled={disabled}>
            {busy === 'review'
              ? 'Submitting…'
              : decision === 'edit'
                ? 'Save edit for re-review'
                : decision === 'approve'
                  ? 'Approve finding'
                  : 'Reject finding'}
            <Icon name="arrow" size={16} />
          </button>
        </form>
      )}
    </section>
  );
}

function Steps({ caseItem }) {
  const steps = list(caseItem.steps);
  return (
    <details className="panel p-5 sm:p-6">
      <summary className="py-1 font-semibold">Recorded steps{Array.isArray(caseItem.steps) && ` · ${steps.length}`}</summary>
      {steps.length ? (
        <ol className="mt-3 space-y-3">
          {steps.map((step, index) => (
            <li key={index} className="flex items-start gap-3">
              <span className="mt-0.5 font-mono text-xs text-violet">{String(index + 1).padStart(2, '0')}</span>
              <div className="min-w-0">
                <p className="break-data text-sm font-semibold">{valueOr(step.tool)}</p>
                <p className="break-data mt-0.5 text-sm text-muted">{valueOr(step.outcome)}</p>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-3 text-sm text-muted">
          {Array.isArray(caseItem.steps) && !caseItem.steps.length
            ? 'No steps recorded yet.'
            : 'Step data not reported.'}
        </p>
      )}
    </details>
  );
}

export function CaseFile({ caseItem, initialFinding, replyRevision=null, register, busy, submitReview, archived = false }) {
  const findings = list(caseItem.findings);
  const [selected, setSelected] = useState(initialFinding || '');
  const finding = selected ? findings.find((item, index) => (item.id || String(index)) === selected) : findings[0];
  if (selected && !finding) return (
    <section className="panel p-6">
      <CardTitle icon="alert">Finding unavailable</CardTitle>
      <p className="mt-2 text-sm text-muted">The selected finding is not in this snapshot. No other finding has been selected for sign-off.</p>
      <a className="btn-light mt-4" href={`#case/${caseItem.id}`} onClick={() => setSelected('')}>View case file</a>
    </section>
  );
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <Badge tone={statusTone(caseItem.status)}>{readable(caseItem.status)}</Badge>
        <span className="break-data font-mono text-xs text-muted">{caseItem.id}</span>
        {caseItem.document?.startsWith('PDF-') && <a href={`/api/documents/${encodeURIComponent(caseItem.document)}`} className="btn-light">Download source PDF</a>}
        {!archived && <a className="btn-light sm:ml-auto" href={`#case/${caseItem.id}/versions`}><Icon name="clock" size={16}/>Version history</a>}
      </div>
      {present(caseItem.note) && <Notice>{caseItem.note}</Notice>}
      {list(caseItem.inventory).length > 0 && (
        <details className="panel p-5">
          <summary className="cursor-pointer font-semibold">Clause inventory · {caseItem.inventory.length} source units</summary>
          <p className="mt-2 text-sm text-muted">Every parsed body clause receives a disposition. An unclear clause or unmapped duty still needs officer attention.</p>
          <ul className="mt-3 space-y-3 text-sm">{caseItem.inventory.map((row) => (
            <li key={row.clause} className="break-data"><strong>{row.clause}</strong> · {readable(row.label)} · {row.locator}
              <p>{row.reason}</p>{list(row.duties).map((duty) => <p key={duty.id}>{duty.summary} — {readable(duty.mapping)}</p>)}
            </li>
          ))}</ul>
        </details>
      )}
      {findings.length > 1 && (
        <div className="panel flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <div><div className="section-tag">Finding navigator</div><p className="mt-1 text-sm text-muted">Finding {findings.indexOf(finding) + 1} of {findings.length}</p></div>
          <div className="w-full sm:w-auto sm:max-w-[65%]">
          <label className="label" htmlFor="finding-choice">
            Select finding
          </label>
          <select
            id="finding-choice"
            className="field"
            value={finding.id || String(findings.indexOf(finding))}
            onChange={(event) => setSelected(event.target.value)}
          >
            {findings.map((item, index) => (
              <option key={index} value={item.id || String(index)}>
                {index + 1}. {readable(item.kind || item.status)} · {valueOr(item.owner, readable(item.status))} · {item.severity || 'Not assessed'}
              </option>
            ))}
          </select>
          </div>
        </div>
      )}
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(300px,1fr)]">
        <div className="min-w-0 space-y-4">
          {finding ? (
            <>
              <section className="panel p-5 sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle icon="file">Finding detail</CardTitle>
                  <Badge tone={statusTone(finding.status)}>{readable(finding.status)}</Badge>
                </div>
                <p className="break-data mt-3 font-mono text-xs text-muted">
                  {valueOr(finding.id, 'ID not reported')} · Rev{' '}
                  {validRevision(finding.revision) ? finding.revision : 'unknown'}
                </p>
                <h3 className="section-tag mt-5">Agent interpretation</h3>
                {!archived && present(finding.id) && <a className="inline-flex min-h-10 items-center text-sm font-semibold text-plum underline" href={`#changes/${finding.id}`}>Compare with existing rules</a>}
                <p className="break-data mt-1.5 text-base leading-relaxed">
                  {valueOr(finding.answer, 'Answer not supplied.')}
                </p>
                <h3 className="eyebrow mt-4 text-muted">Proposed action</h3>
                <p className="break-data mt-1.5 text-sm leading-relaxed">
                  {valueOr(finding.action, 'No action supplied.')}
                </p>
                <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-line pt-4 sm:grid-cols-3">
                  {[
                    ['Severity', readable(finding.severity)],
                    ['Owner', valueOr(finding.owner)],
                    ['Deadline', valueOr(finding.deadline)],
                    ['Trust score', scoreText(finding.trust?.score)],
                    ...(present(finding.kind) ? [['Kind', readable(finding.kind)]] : []),
                    ...(present(finding.actor) ? [['Actor', finding.actor]] : []),
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="eyebrow text-muted">{label}</dt>
                      <dd className="break-data mt-1 text-sm">{value}</dd>
                    </div>
                  ))}
                </dl>
                <p className="mt-4 border-t border-line pt-3 text-xs leading-relaxed text-muted">Trust scores are advisory, not a measure of legal correctness. Unknown means no score is available.</p>
              </section>
              <Evidence finding={finding} />
              <History finding={finding} />
            </>
          ) : (
            <section className="panel p-6">
              <CardTitle icon="file">Findings</CardTitle>
              <p className="mt-3 text-sm text-muted">
                {Array.isArray(caseItem.findings) && !caseItem.findings.length
                  ? 'No findings recorded yet. Refresh later to check for updates.'
                  : 'Finding data not reported.'}
              </p>
            </section>
          )}
        </div>
        <div className="min-w-0 space-y-4">
          {finding && !archived && caseItem.email_review_available && (replyRevision!==null && finding.id===initialFinding ? <EmailReply key={finding.id} finding={finding} revision={replyRevision} register={register}/> : finding.status==='awaiting_review' && <a className="btn-light" href={`#case/${caseItem.id}/finding/${finding.id}/reply/${finding.revision}`}>Reply by email</a>)}
          {finding && !archived && !(replyRevision!==null && finding.id===initialFinding) && (
            <ReviewForm
              key={`${finding.id || findings.indexOf(finding)}:${finding.revision}:${finding.status}`}
              {...{ finding, register, busy, submitReview }}
            />
          )}
          <Steps caseItem={caseItem} />
        </div>
      </div>
    </div>
  );
}
