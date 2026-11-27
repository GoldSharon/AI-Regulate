import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { InboxReply } from './InboxReply.jsx';
import { CaseFile } from './CaseFile.jsx';
import { VersionHistory } from './VersionHistory.jsx';
import { Dashboard } from './Dashboard.jsx';
import { RuleChanges } from './RuleChanges.jsx';
import { SourceCenter } from './SourceCenter.jsx';
import { TicketDesk } from './TicketDesk.jsx';
import { QualityDashboard } from './Quality.jsx';
import { ObligationLedger } from './ObligationLedger.jsx';
import { CaseRegister, Intake, Notice, SessionStatus, timeText } from './Workbench.jsx';
import { DossierDrawing, Icon } from './Visuals.jsx';
import { Sidebar } from './Sidebar.jsx';
import { agentPages, AgentDesk } from './AgentDesk.jsx';
import { reviewOverview, sourceTitle, sources } from './model.js';
import { queueDocument, readError, reviewFinding, writeError } from './api.js';
import { useRegister } from './useRegister.js';
import './styles.css';

const sectionTargets = { '#register': 'register-title', '#intake': 'intake-title', '#sources/websites':'registered-websites' };

function focusRoute(route) {
  const target = document.getElementById(sectionTargets[route]);
  if (target) {
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: 'start' });
  } else {
    document.querySelector('main h1')?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

function WorkbenchCover({ register, heading }) {
  const counts = reviewOverview(register.cases);
  return (
    <section aria-labelledby="desk-title" className="panel mb-6">
      <div className="folio-cover flex items-center justify-between gap-4 px-5 py-6 sm:px-8 sm:py-7">
        <div className="min-w-0">
          <p className="eyebrow flex items-center gap-2 text-[#c5d9e7]"><span className="h-0.5 w-5 bg-signal" />Regulatory operations</p>
          <h1 id="desk-title" ref={heading} tabIndex="-1" className="mt-3 w-fit text-4xl font-semibold leading-none tracking-[-.045em] sm:text-5xl">Officer workbench</h1>
          <p className="mt-3 max-w-xl text-sm leading-relaxed text-[#d3e2ec] sm:text-base">Review agent findings against their source clauses before signing off.</p>
          {counts.next && <a className="btn mt-4 border-signal bg-signal text-navy hover:bg-[#ffc899] focus-visible:outline-white" href={`#case/${counts.next.caseId}/finding/${counts.next.findingId}`}>Open next review <Icon name="arrow" size={16} /></a>}
        </div>
        <div className="blueprint absolute inset-y-0 right-0 -z-10 hidden w-2/5 sm:block" aria-hidden="true" />
        <div className="mr-3 hidden shrink-0 sm:block lg:mr-16"><DossierDrawing /></div>
      </div>
      <dl aria-label="Case register snapshot" className="grid grid-cols-3 divide-x divide-line overflow-hidden rounded-b-xl bg-white">
        {[
          ['clock', 'Awaiting sign-off', counts.pending, 'Findings needing an officer', 'bg-[#fff1df] text-[#924c12]'],
          ['folder', 'Cases in register', counts.cases, 'Source investigations', 'bg-lilac text-plum'],
          ['shield', 'Completed reviews', counts.signed, 'Approved or rejected findings', 'bg-[#e5f3ed] text-[#2f634e]'],
        ].map(([icon, label, count, detail, tone]) => (
          <div key={label} className="metric grid grid-rows-[1fr_auto] content-center sm:block sm:pl-[76px]">
            <dt className="text-xs font-semibold leading-tight sm:text-sm"><span className={`absolute left-6 top-1/2 hidden size-10 -translate-y-1/2 place-items-center rounded-lg sm:grid ${tone}`}><Icon name={icon} size={19} /></span>{label}</dt>
            <dd className="mt-2 flex flex-wrap items-baseline gap-x-2 sm:mt-1"><span className="text-2xl font-semibold leading-none tracking-tight tabular-nums">{count ?? <><span aria-hidden="true">—</span><span className="sr-only">Unknown</span></>}</span><span className="sr-only text-xs text-muted sm:not-sr-only">{detail}</span></dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Guide() {
  return (
    <section className="panel p-5 sm:p-7">
      <h2 className="text-xl font-semibold">From intake to sign-off</h2>
      <ol className="mt-5 grid gap-6 md:grid-cols-3">
        {[
          [
            'Queue a document',
            'Choose a historical RBI PDF or a fictional amendment fixture. A queue receipt does not mean the investigation is complete.',
          ],
          [
            'Inspect the record',
            'Refresh the case register, open a case and compare its findings with the quoted sources. An unknown trust score is not zero.',
          ],
          [
            'Record a decision',
            'Approve, edit or reject a finding at its displayed revision. Edited findings need a new review and an evidence attestation.',
          ],
        ].map(([heading, text], index) => (
          <li key={heading} className="border-t border-line pt-4">
            <span className="eyebrow text-violet">Step 0{index + 1}</span>
            <h3 className="mt-2 text-lg font-semibold">{heading}</h3>
            <p className="mt-2 text-sm leading-relaxed text-muted">{text}</p>
          </li>
        ))}
      </ol>
      <div className="mt-6 border-t border-line pt-4 text-sm leading-relaxed text-muted">
        Verified covered and changed findings can be signed off. Only gaps dispatch an owner task. This console displays
        backend records; it does not run or certify the processing pipeline.
      </div>
    </section>
  );
}

function App() {
  const [route, setRoute] = useState(location.hash);
  const department = /^#dept\/(RBI|SEBI|IRDAI)$/.exec(route)?.[1];
  const dashboard = ['', '#', '#dashboard'].includes(route) || Boolean(department);
  const changes = /^#changes(?:\/(RBI|SEBI|IRDAI))?(?:\/([a-f0-9-]{36}))?$/.exec(route);
  const register = useRegister(!dashboard && !changes && !agentPages[route]);
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState(null);
  const [registerQuery,setRegisterQuery] = useState('');
  const writing = useRef(false);
  const heading = useRef(null);
  const firstRoute = useRef(true);
  const guide = route === '#guide';
  const sourceCenter = route === '#sources' || route === '#sources/websites';
  const ticketDesk = route === '#tickets';
  const desk = agentPages[route];
  const [caseId, segment, findingId, method, pinnedRevision] = route.startsWith('#case/') ? route.slice(6).split('/') : [];
  const item = register.cases?.find((value) => value.id === caseId);
  const title = changes ? (changes[2] ? 'Rule comparison' : 'Rule changes') : ticketDesk ? 'Tickets & alerts' : dashboard ? (department ? department+' dashboard' : 'Compliance dashboard') : sourceCenter ? 'Add Source' : desk?.title || (guide ? 'Lab guide' : caseId ? item?.title || sourceTitle(item?.document) || 'Case file' : 'Officer workbench');
  useEffect(() => {
    const navigate = () => {
      setRoute(location.hash);
      setNotice(null);
    };
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);
  useLayoutEffect(() => {
    if (!firstRoute.current || sectionTargets[route]) focusRoute(route);
    firstRoute.current = false;
  }, [route]);
  useEffect(() => {
    document.title = `${title} · Clausework Lab`;
  }, [title]);
  const mutate = async (type, operation) => {
    if (!register.ready || writing.current) return;
    writing.current = true;
    setBusy(type);
    setNotice(null);
    try {
      const message = await operation();
      setNotice({ message });
      register.invalidate();
      await register.refresh();
    } catch (error) {
      if (![400, 401, 403, 422].includes(error.status)) register.invalidate();
      setNotice({ message: writeError(error), warning: true });
    } finally {
      writing.current = false;
      setBusy('');
    }
  };
  const onQueue = (source) =>
    mutate('queue', async () => {
      const receipt = await queueDocument(source);
      return `Queue receipt for ${source}: ${receipt.id} · ${receipt.status}. Refresh later to check progress.`;
    });
  const submitReview = (id, key, payload) =>
    mutate('review', async () => {
      await reviewFinding(id, key, payload);
      return payload.decision === 'edit'
        ? `Edit saved for ${id}. The new revision requires re-review; it was not approved.`
        : `Decision recorded for ${id}: ${payload.decision}.`;
    });
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[216px_minmax(0,1fr)] xl:grid-cols-[232px_minmax(0,1fr)]">
      <a
        href="#main-content"
        onClick={(event) => {
          event.preventDefault();
          heading.current?.focus();
        }}
        className="fixed left-4 top-3 z-20 -translate-y-[160%] rounded bg-white p-3 focus:translate-y-0"
      >
        Skip to content
      </a>
      <Sidebar route={route} focusRoute={focusRoute} />
      <div className="flex min-w-0 flex-col lg:min-h-screen">
      <main id="main-content" className="frame flex-1 pb-10 pt-4 sm:pt-5">
        {changes ? <RuleChanges key={route} heading={heading} department={changes[1]} id={changes[2]}/> : dashboard ? <Dashboard key={department || 'overview'} heading={heading} department={department}/> : <>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2"><div className="flex items-center gap-2 font-mono text-xs font-medium text-muted">
          <Icon name="stack" size={14} />
          <span>Workspace</span>
          <span aria-hidden="true">/</span>
          {caseId ? (
            <a href="#workbench" className="inline-flex min-h-11 items-center text-plum underline">
              Workbench
            </a>
          ) : (
            <span>{dashboard?'Overview':sourceCenter?'Sources':desk ? 'Agent desk' : guide ? 'Reference' : 'Officer review'}</span>
          )}
          {caseId && (
            <>
              <span>/</span>
              <span>Case file</span>
            </>
          )}
        </div>
        {!guide && !desk && !ticketDesk && <button className="btn-light" disabled={register.loading || Boolean(busy)} onClick={register.refresh}>
          <Icon name="refresh" size={15} className={register.loading ? 'motion-safe:animate-spin' : ''} />{register.loading ? 'Refreshing…' : 'Refresh cases'}
        </button>}</div>
        {ticketDesk ? null : route==='#assistant' ? <header className="mb-4"><p className="section-tag">Employee Q&amp;A</p><h1 ref={heading} tabIndex="-1" className="mt-1 w-fit text-3xl font-semibold tracking-tight sm:text-4xl">Policy assistant</h1><p className="mt-1 text-sm text-muted">Answers come from approved policies. This chat cannot grant an exception.</p></header> : (!caseId && !guide && !desk && !sourceCenter) ? <WorkbenchCover register={register} heading={heading} /> : <div className="mb-6 rounded-xl border-l-4 border-plum bg-white p-5 sm:p-7">
          <div className="min-w-0">
            <p className="section-tag mb-2">{sourceCenter?'Regulatory intake':desk ? desk.label : guide ? 'Reference desk' : `${item?.document ?? 'Case file'}${sources[item?.document]?.edition ? ' · ' + sources[item.document].edition : ''}`}</p>
            <h1
              ref={heading}
              tabIndex="-1"
              className="break-data w-fit text-[34px] font-semibold leading-[1.15] tracking-[-.045em] sm:text-[42px]"
            >
              {title}
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-muted sm:text-[15px]">
              {sourceCenter?'Add a document for investigation or monitor a regulator website for new publications.':desk ? desk.description : guide
                ? 'How to review historical circulars against the demonstration controls.'
                : segment === 'versions' ? 'Inspect the evidence and decisions as they were recorded. Sign-off is available only on the live case.' : caseId
                  ? 'Compare the interpretation with its evidence, then record your decision for this revision.'
                  : 'Queue source documents, inspect case evidence and record review decisions.'}
            </p>
          </div>
        </div>}
        {notice && (
          <div className="mb-4">
            <Notice warning={notice.warning}>{notice.message}</Notice>
          </div>
        )}
        {!guide && !desk && !ticketDesk && register.stale && (
          <div className="mb-4">
            <Notice warning>
              Stale snapshot · Last synced {timeText(register.at)}.{' '}
              {register.error
                ? readError(register.error)
                : register.offline
                  ? 'Your browser is offline.'
                  : 'Refresh to get the current revision.'}{' '}
              Writes are paused.
            </Notice>
          </div>
        )}
        <div hidden={route!=='#assistant'}><AgentDesk route="#assistant"/></div>
        {route==='#assistant' ? null : ticketDesk ? <TicketDesk heading={heading}/> : sourceCenter ? <SourceCenter register={register}/> : desk ? <AgentDesk key={route} route={route} /> : guide ? (
          <Guide />
        ) : caseId && segment === 'versions' ? (
          <VersionHistory key={route} caseId={caseId} initial={findingId} base={`/api/cases/${encodeURIComponent(caseId)}/versions`}/>
        ) : caseId ? (
          item ? (
            <CaseFile key={route} caseItem={item} initialFinding={segment === 'finding' ? findingId : ''} replyRevision={method==='reply' ? Number(pinnedRevision) : null} {...{ register, busy, submitReview }} />
          ) : (
            <div className="panel p-6">
              <h2 className="text-lg font-semibold">
                {register.loading
                  ? 'Loading case file'
                  : register.cases !== null && !register.stale
                    ? 'Case not found'
                    : 'Case file unavailable'}
              </h2>
              <p className="mt-2 text-sm text-muted">
                {register.error
                  ? readError(register.error)
                  : 'Use the register to check which cases are currently available.'}
              </p>
              <a href="#workbench" className="btn-light mt-4">
                <Icon name="back" size={15} />
                Back to register
              </a>
            </div>
          )
        ) : (
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(290px,.43fr)]">
            <CaseRegister
              query={registerQuery} setQuery={setRegisterQuery}
              register={register}
              busy={Boolean(busy)}
              openCase={(id) => {
                location.hash = `case/${id}`;
              }}
            />
            <aside aria-label="Intake and connection" className="grid min-w-0 items-start gap-4 md:grid-cols-2 xl:grid-cols-1">
              <Intake {...{ register, busy, onQueue }} /><SessionStatus register={register} />
            </aside>
            {register.cases && <div className="min-w-0 space-y-4 xl:col-span-2"><ObligationLedger cases={register.cases}/><QualityDashboard/></div>}
          </div>
        )}
        </>}
      </main>
      {!dashboard && <footer className="frame">
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line py-5 text-xs text-muted">
          <span className="flex items-center gap-2">
            <Icon name="stack" size={15} />
            <strong className="font-semibold">Clausework Lab</strong>
            <span aria-hidden="true">/</span>Historical regulatory demo
          </span>
          <span className="eyebrow">Officer review console</span>
        </div>
      </footer>}
      </div>
    </div>
  );
}

createRoot(document.getElementById('root')).render(location.pathname==='/inbox-reply' ? <InboxReply/> : <App />);
