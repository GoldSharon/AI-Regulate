import { useEffect, useState } from 'react';

const percent = value => Number.isFinite(value) ? `${Math.round(value * 100)}%` : 'Not scored';
const names = {'ragas.faithfulness':'Ragas faithfulness', 'deepeval.answer_relevancy':'DeepEval answer relevancy'};

export function AnswerEvidence({ result }) {
  const quality = result.quality;
  return <div className="mt-4 space-y-4">
    {result.citations.map(citation => <section key={citation.id} className="rounded-md border-l-4 border-plum bg-paper p-4" aria-label="Policy citation">
      <p className="section-tag">Source · approved internal policy</p><h3 className="mt-1 font-semibold">{citation.title || citation.document}</h3>
      <p className="mt-1 text-sm">{citation.document} · {citation.locator}</p>
      {citation.source_url && <a href={citation.source_url} target="_blank" rel="noreferrer" className="my-1 inline-flex min-h-11 items-center text-sm font-semibold text-plum underline">Open original handbook · line {citation.line}<span className="sr-only"> (opens in new tab)</span></a>}
      <details><summary className="cursor-pointer py-2 text-sm">Verbatim passage and source details</summary><blockquote className="my-2 border-l-2 border-line pl-3 text-sm">{citation.quote}</blockquote>
      <p className="break-data text-xs text-muted">Edition {citation.version} · Effective {citation.effective || 'not recorded'} · SHA-256: {citation.source_sha256 || 'not recorded'}</p></details></section>)}
    <details className="border-t border-line"><summary className="w-fit cursor-pointer py-2.5 text-sm font-semibold text-plum">Response metrics</summary><section aria-label="Answer quality" className="pb-2">
      {!quality ? <p className="text-sm text-muted">No evaluation was recorded for this reply.</p> : quality.status === 'not_applicable' ? <p className="text-sm text-muted">No grounded answer to score.</p> : <><p className="mt-1 text-sm">{quality.citation_valid ? 'Exact citation verified' : 'Citation not verified'} · Advisory score: <strong>{percent(quality.score)}</strong></p>
      <dl className="mt-2 flex flex-wrap gap-x-6 gap-y-2">{Object.entries(quality.metrics).map(([key,item]) => <div key={key}><dt className="text-xs text-muted">{names[key] || key}</dt><dd className="font-semibold">{percent(item.score)}{item.score == null && <span className="ml-1 text-xs font-normal">({item.error || item.status})</span>}</dd></div>)}</dl>
      <p className="mt-2 text-xs text-muted">The lower of two reference-free model scores. This measures support and relevance, not permission or legal correctness.</p></>}</section></details>
  </div>;
}

export function QualityDashboard() {
  const [stats, setStats] = useState(null);
  const [error, setError] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {const controller = new AbortController(); setError(false);
    fetch('/api/agents/quality', {cache:'no-store', signal:controller.signal}).then(response => {if (!response.ok) throw Error(); return response.json();}).then(setStats)
      .catch(() => {if (!controller.signal.aborted) setError(true);}); return () => controller.abort();}, [attempt]);
  return <section className="panel p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-2"><div><p className="section-tag">Quality monitoring</p><h2 className="mt-1 text-xl font-semibold">Policy assistant metrics</h2></div><button className="btn-light" onClick={() => retry(value=>value+1)}>Refresh metrics</button></div>
    {error ? <p role="status" className="mt-3 text-sm">Metrics unavailable. Refresh to try again.</p> : !stats ? <p className="mt-3 text-sm">Loading measurements…</p> : <>
      <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">{[['Completed answers', stats.answers], ['Grounded answers', stats.grounded], ['Verified citations¹',stats.verified], ['Failed runs',stats.failed], ['Mean advisory score',percent(stats.mean_score)], ['Fully scored',`${stats.scored} / ${stats.grounded}`], [`Faithfulness (n=${stats.faithfulness_n})`,percent(stats.faithfulness)], [`Relevancy (n=${stats.relevancy_n})`,percent(stats.relevancy)]].map(([name,value])=><div key={name}><dt className="text-xs text-muted">{name}</dt><dd className="mt-1 text-lg font-semibold">{value}</dd></div>)}</dl>
      <p className="mt-4 text-xs text-muted">All retained policy runs · ¹Answers with a verified exact quote. Missing evaluations are excluded from means, not counted as zero. No employee questions are displayed.</p>
      {stats.export_configured && <p className="mt-2 text-xs text-muted">{Object.entries(stats.export_configured).map(([name,configured]) => `${name}: ${configured ? 'export configured (delivery not verified)' : 'not configured'}`).join(' · ')}</p>}</>}
  </section>;
}
