import { useState } from 'react';
import { Icon } from './Visuals.jsx';
import { documents, readable, sources, sourceTitle } from './model.js';
import { readError } from './api.js';

export const timeText = (at) =>
  at
    ? new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(at)
    : 'Not yet synced';

export function Badge({ children, tone = 'neutral' }) {
  const palette = {
    neutral: 'bg-paper text-muted',
    green: 'bg-[#e7f2e9] text-[#2c583d]',
    amber: 'bg-[#fff1d8] text-[#795011]',
    violet: 'bg-lilac text-plum',
  };
  return (
    <span
      className={`inline-flex max-w-full items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${palette[tone]}`}
    >
      <span className="size-1.5 shrink-0 rounded-full bg-current" />
      <span className="break-data first-letter:uppercase">{children}</span>
    </span>
  );
}

export function statusTone(status) {
  if (['awaiting_review', 'needs_evidence', 'failed'].includes(status)) return 'amber';
  if (['approved', 'reviewed'].includes(status)) return 'green';
  return ['queued', 'investigating'].includes(status) ? 'violet' : 'neutral';
}

export function Notice({ children, warning = false }) {
  return (
    <div
      role={warning ? 'alert' : 'status'}
      className={`flex items-start gap-2.5 rounded-lg border px-4 py-3 text-sm ${warning ? 'border-[#e7d7b6] bg-[#fff8e9] text-[#664a17]' : 'border-line bg-lilac text-plum'}`}
    >
      <Icon name={warning ? 'alert' : 'check'} size={17} className="mt-0.5" />
      <div className="min-w-0 break-data">{children}</div>
    </div>
  );
}

export function Intake({ register, busy, onQueue }) {
  const [document, setDocument] = useState(documents[0]);
  return (
    <section
      aria-labelledby="intake-title"
      className="panel p-5 sm:p-6"
    >
      <div>
        <div className="section-tag">Source library</div>
        <h2 id="intake-title" tabIndex="-1" className="mt-2 w-fit scroll-mt-8 text-2xl font-semibold leading-tight">
          Queue a document
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-muted">
          Start an investigation from a historical RBI circular or a fictional test instrument.
        </p>
        <form
          className="mt-5 space-y-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (register.ready && !busy) onQueue(document);
          }}
        >
          <label htmlFor="intake-source" className="label">Source document</label>
          <div className="relative flex min-w-0 items-center">
            <Icon name="file" size={16} className="pointer-events-none absolute left-3 text-violet" />
            <select
              id="intake-source"
              value={document}
              onChange={(event) => setDocument(event.target.value)}
              className="field appearance-none pl-9 pr-8"
            >
              {['Historical RBI circulars', 'Fictional instruments'].map((group) => (
                <optgroup key={group} label={group}>{documents.filter((id) => sources[id].type === group).map((id) => (
                  <option key={id} value={id}>{sourceTitle(id)}{sources[id].withdrawn ? ' (withdrawn)' : ''}</option>
                ))}</optgroup>
              ))}
            </select>
            <Icon name="down" size={14} className="pointer-events-none absolute right-2.5" />
          </div>
          <p className="pb-2 font-mono text-xs text-muted">{document} · {sources[document].edition}</p>
          {sources[document].withdrawn && <p className="pb-2 text-xs text-[#795011]">Withdrawn source. Use for historical analysis only.</p>}
          <button
            className="btn-primary w-full justify-between"
            disabled={!register.ready || busy}
          >
            {busy === 'queue' ? 'Queuing…' : 'Queue case'}
            <Icon name="arrow" size={16} />
          </button>
        </form>
        {!register.ready && (
          <p className="mt-2 text-xs text-muted">
            {register.loading ? 'Checking the case register…' : 'Refresh the register to enable intake.'}
          </p>
        )}
      </div>
    </section>
  );
}

export function SessionStatus({ register }) {
  const state = register.loading
    ? 'Checking'
    : register.offline
      ? 'Offline'
      : register.error
        ? 'Error'
        : register.stale
          ? 'Stale'
          : 'Connected';
  return (
    <section className="panel p-5 sm:p-6" aria-labelledby="session-title">
      <div className="flex items-center gap-2.5">
        <span className="grid size-8 place-items-center rounded-lg bg-lilac text-plum">
          <Icon name="activity" />
        </span>
        <h2 id="session-title" className="text-lg font-semibold">
          Session status
        </h2>
      </div>
      <dl className="mt-3 divide-y divide-line text-[13px]">
        {[
          [
            'Case service',
            <Badge tone={state === 'Connected' ? 'green' : state === 'Checking' ? 'neutral' : 'amber'}>{state}</Badge>,
          ],
          ['Last successful sync', <span className="font-mono text-xs">{timeText(register.at)}</span>],
          ['Refresh mode', 'Manual'],
        ].map(([label, value]) => (
          <div key={label} className="flex min-h-[43px] flex-wrap items-center justify-between gap-x-2 gap-y-1 py-2">
            <dt className="text-muted">{label}</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function RegisterState({ icon, title, description, control }) {
  return (
    <div className="flex flex-col items-center px-5 py-9 text-center" role="status" aria-live="polite">
      <span className="mb-3 grid size-11 place-items-center rounded-xl border border-line bg-lilac text-plum">
        <Icon name={icon} size={21} />
      </span>
      <h3 className="text-base font-semibold">{title}</h3>
      <p className="mt-1 max-w-md text-sm leading-relaxed text-muted">{description}</p>
      {control}
    </div>
  );
}

export function CaseRegister({ register, openCase, busy, query, setQuery }) {
  const [status, setStatus] = useState('');
  const cases = register.cases ?? [];
  const statuses = [...new Set(cases.map((item) => item.status))].sort();
  const matches = cases.filter(
    (item) =>
      (!status || status === item.status) &&
      `${item.title || sourceTitle(item.document)} ${item.document} ${item.id}`.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const columns =
    'sm:grid sm:grid-cols-[minmax(0,1fr)_minmax(108px,.42fr)_62px_16px] sm:items-center sm:gap-3';
  const clear = () => {
    setQuery('');
    setStatus('');
  };
  return (
    <section className="panel" aria-labelledby="register-title">
      <div className="space-y-4 p-5 sm:px-6">
        <div className="section-tag">Review queue</div>
        <div className="flex items-center gap-2.5">
          <h2 id="register-title" tabIndex="-1" className="w-fit scroll-mt-8 text-2xl font-semibold leading-none">
            Case register
          </h2>
          {register.cases !== null && (
            <span
              className="rounded border border-line bg-paper px-1.5 py-0.5 font-mono text-xs text-muted"
              aria-label={`${cases.length} cases in snapshot`}
            >
              {cases.length}
            </span>
          )}
        </div>
        <div className="flex w-full flex-wrap gap-2">
          <div className="relative flex min-w-0 grow items-center">
            <Icon name="search" size={16} className="pointer-events-none absolute left-3 text-muted" />
            <input
              aria-label="Search by document or case ID"
              className="field pl-9"
              type="search"
              placeholder="Search title, source or case ID…"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
          <div className="relative flex min-w-0 items-center">
            <Icon name="filter" size={15} className="pointer-events-none absolute left-3 text-muted" />
            <select
              aria-label="Filter by case status"
              className="field appearance-none pl-9 pr-8"
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="">All statuses</option>
              {[...new Set([...statuses, ...(status ? [status] : [])])].map((value) => (
                <option key={value} value={value}>
                  {readable(value)}
                </option>
              ))}
            </select>
            <Icon name="down" size={13} className="pointer-events-none absolute right-2.5 text-muted" />
          </div>
        </div>
      </div>
      <div
        className={`eyebrow hidden border-y border-line bg-paper px-6 py-2.5 text-muted ${columns}`}
        aria-hidden="true"
      >
        <span>Document</span>
        <span>Status</span>
        <span>Findings</span>
        <span />
      </div>
      {register.cases === null ? (
        register.loading ? (
          <RegisterState
            icon="clock"
            title="Loading case register"
            description="Requesting cases from the case service."
          />
        ) : (
          <RegisterState
            icon={register.offline ? 'offline' : 'alert'}
            title={register.offline ? 'Case service offline' : 'Case register unavailable'}
            description={readError(register.error || { kind: 'offline' })}
            control={
              <button className="btn-light mt-4" disabled={busy} onClick={register.refresh}>
                <Icon name="refresh" size={15} />
                Try again
              </button>
            }
          />
        )
      ) : !cases.length ? (
        <RegisterState
          icon="folder"
          title="No cases yet"
          description="Queue a source document to open the first case."
        />
      ) : !matches.length ? (
        <RegisterState
          icon="search"
          title="No matching cases"
          description="Try a different document, case ID or status."
          control={
            <button className="btn-light mt-3" onClick={clear}>
              Clear filters
            </button>
          }
        />
      ) : (
        <ul className="divide-y divide-line">
          {matches.map((item) => (
            <li key={item.id}>
              <button
                onClick={() => openCase(item.id)}
                className={`grid w-full grid-cols-[minmax(0,1fr)_auto] gap-2 rounded-lg px-5 py-4 text-left text-sm hover:bg-lilac focus-visible:-outline-offset-4 sm:px-6 ${columns}`}
              >
                <span className="col-span-2 flex min-w-0 items-center gap-3 sm:col-span-1">
                  <span className="grid size-9 shrink-0 place-items-center rounded-md border border-line bg-paper text-plum"><Icon name="file" size={17} /></span>
                  <span className="min-w-0"><strong className="break-data block font-semibold leading-snug">{item.title || sourceTitle(item.document)}</strong><span className="break-data mt-1 block font-mono text-xs text-muted">{item.document}{sources[item.document]?.withdrawn && ' · Withdrawn'}</span></span>
                </span>
                <span className="col-start-1 sm:col-auto">
                  <Badge tone={statusTone(item.status)}>{readable(item.status)}</Badge>
                </span>
                <span className="self-center text-muted sm:font-mono">
                  <span className="sm:hidden">Findings: </span>
                  {Array.isArray(item.findings) ? item.findings.length : 'Unknown'}
                </span>
                <Icon name="chevron" size={15} className="hidden justify-self-end text-muted sm:block" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
