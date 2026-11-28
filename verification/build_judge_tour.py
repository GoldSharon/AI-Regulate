"""Rebuild the public, static judge tour from reviewed screenshots and allowlisted receipts."""

import json
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
STEPS = json.loads((DOCS / 'judge/tour.json').read_text())
TRACES = json.loads((DOCS / 'judge/trace-receipts.json').read_text())
RETRIEVAL = json.loads((DOCS / 'judge/retrieval-receipts.json').read_text())
REPO = 'https://github.com/GoldSharon/AI-Regulate'


def page(title, body, script=''):
    evidence_style = '<link rel="stylesheet" href="judge/evidence.css">' if title == 'LangWatch trace explorer' else ''
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · Clausework Lab</title><link rel="stylesheet" href="judge/style.css">{evidence_style}<body><a href="#content" class="skip">Skip to content</a><header class="bar"><div><a class="brand" href="index.html">Clausework <span>Lab</span></a><nav aria-label="Main"><a href="index.html">Product tour</a><a href="observability.html">Trace explorer</a><a href="{REPO}">GitHub ↗</a></nav></div></header><main id="content">{body}</main><footer>Clausework Lab · Recorded demonstration with synthetic internal data · No model calls or sign-off actions on this site.</footer>{script}</body></html>'''


def write_tour():
    options, cards = [], []
    gallery = ['# Product screenshot gallery', '', 'Product screens use fictional internal data. The observability screens render recorded LangWatch API results. Click a screenshot to inspect it at full size.', '', '[Project overview](../README.md) · [Agent trace receipts](judge/trace-receipts.json) · [Retrieval receipts](judge/retrieval-receipts.json)', '']
    for index, (slug, group, title, caption) in enumerate(STEPS, 1):
        image = f'judge/screens/{slug}.{"jpg" if slug == "mailpit" else "png"}'
        options.append(f'<option value="{slug}">{index:02} · {escape(title)}</option>')
        destination = {'architecture': ('observability.html#architecture', 'Explore the architecture'), 'langwatch': ('observability.html#regulatory', 'Explore all three agent traces'), 'retrieval': ('observability.html#retrieval', 'Inspect the queries, passages and scores')}.get(slug)
        extra = f'<p><a href="{destination[0]}">{destination[1]} →</a></p>' if destination else ''
        cards.append(f'<article id="{slug}" class="step"><p class="kicker">{index:02} / {len(STEPS)} &nbsp;·&nbsp; {escape(group)}</p><h2>{escape(title)}</h2><p>{escape(caption)}</p>{extra}<a class="photo" href="{image}" aria-label="Full-size screenshot: {escape(title)}"><img src="{image}" alt="{escape(title)}" loading="{"eager" if index == 1 else "lazy"}"></a></article>')
        gallery.extend([f'## {index:02} · {title}', '', caption, '', f'[![{title}]({image})]({image})', ''])
    body = f'''<p class="kicker">Judge edition &nbsp; / &nbsp; interactive screenshot tour</p><h1>From circular to sign-off.</h1><p class="lead">Follow a regulatory change from source to owner, then inspect what the agents actually did. This is a recorded, read-only tour of the working app.</p><div class="tour-controls" hidden><label>Jump to a screen<select id="picker">{''.join(options)}</select></label><div><button id="prev">← Previous</button> <button id="next">Next →</button></div></div><div id="steps">{''.join(cards)}</div>'''
    (DOCS / 'index.html').write_text(page('Judge tour', body, '<script src="judge/tour.js"></script>'))
    (DOCS / 'GALLERY.md').write_text('\n'.join(gallery))


def architecture():
    diagram = (DOCS / 'judge/architecture.svg').read_text().strip()
    return f'''<section class="receipt" id="architecture"><p class="kicker">System design</p><h2>Three-agent architecture diagram</h2>
    <figure class="architecture-figure"><div class="diagram-scroll" role="region" aria-label="Scrollable system architecture diagram" tabindex="0">{diagram}</div>
    <figcaption>Solid arrows show the workflow; dashed lines carry telemetry, not approvals. <a href="judge/architecture.svg">Open the full-size diagram</a>.</figcaption></figure>
    <details class="architecture-details"><summary>Read the diagram as text</summary>
    <div class="lanes"><article><p class="kicker">01 · Circular arrives</p><h3>Regulatory investigator</h3><p>Enumerate every clause → extract duties → search approved policy and control passages or follow graph edges → reopen the cited sources in a fresh judge context.</p><strong>Output: pending finding or unresolved duty.</strong></article>
    <article><p class="kicker">02 · Employee asks</p><h3>Policy Q&amp;A</h3><p>Choose an approved, effective policy → open the clause → cite its exact wording. Ask for clarification or refer the employee if the evidence is insufficient.</p><strong>Output: cited answer, never an exception.</strong></article>
    <article><p class="kicker">03 · Sample scan starts</p><h3>Personal-data discovery</h3><p>Inspect read-only table and column metadata → propose field classifications → check that every column has a disposition. No customer rows are read.</p><strong>Output: candidate fields for privacy review.</strong></article></div>
    <div class="layers"><p><b>Evidence</b> · Pinned sources; PostgreSQL combines pgvector similarity and keyword ranks. A separate edge table connects policies, controls, systems and owners.</p>
    <p><b>Authority</b> · Only the officer can sign off on a regulatory finding. The host records the revision and creates any eligible ticket or alert.</p>
    <p><b>Observability</b> · OpenTelemetry → LangWatch: agent and tool spans, durations, evaluator scores and skipped results. The monitor and fresh-context judge are not additional user-facing agents.</p></div></details></section>'''


def retrieval_evidence():
    labels = [('retrieval.precision_at_3', 'Precision@3'), ('retrieval.recall_at_3', 'Recall@3'), ('retrieval.reciprocal_rank_at_3', 'Reciprocal rank@3')]
    runs = RETRIEVAL['runs']
    body = '<section id="retrieval" class="receipt"><p class="kicker">Retrieval quality / labelled fixture</p><h2>Did search find the right evidence?</h2><p>Three natural-language questions and one short keyword control run through the investigator’s actual pgvector + keyword search. Each has two expected source IDs. No model grades these metrics, and the retriever never receives the labels. These are component tests, not employee chats.</p>'
    body += f'<p><b>Across {len(runs)} queries:</b> ' + ' · '.join(f'{("MRR@3" if key.endswith("reciprocal_rank_at_3") else label)} {sum(run["metrics"][key] for run in runs) / len(runs):.2f}' for key, label in labels) + ' (macro averages).</p><nav class="pills" aria-label="Retrieval queries">' + ''.join(f'<a href="#query-{run["case"]}">{escape(run["case"].title())}</a>' for run in runs) + '<a href="judge/retrieval-receipts.json">Download receipts ↗</a><a href="judge/screens/langwatch-digest.png">LangWatch API digest ↗</a></nav></section>'
    for run in runs:
        chunks = []
        for index, row in enumerate(run['chunks'], 1):
            hit = row['id'] in run['expected']
            chunks.append(f'''<li><div class="chunk-head"><strong>{index:02} · {escape(row['id'])}</strong><span class="match {'yes' if hit else 'no'}">{'Labelled relevant' if hit else 'Not in reference set'}</span></div><p class="locator">{escape(row['document'])} · {escape(row['locator'])}</p><blockquote>{escape(row['text'])}</blockquote><small>Fusion score {row['rrf']:.5f} · Vector rank {row['semantic_rank']} · Keyword rank {row['keyword_rank'] or '— (no keyword match)'}</small></li>''')
        body += f'''<section class="receipt probe" id="query-{run['case']}"><p class="kicker">LangWatch read-back / {escape(run['case'])}</p><h2>{escape(run['question'])}</h2><p class="trace-id">Trace <code>{escape(run['trace_id'])}</code> · {escape(run['started_utc'][:10])} UTC · Expected: {escape(', '.join(run['expected']))}</p><dl class="metrics">{''.join(f'<div><dt>{label}</dt><dd>{run["metrics"][key]:.2f}</dd></div>' for key, label in labels)}</dl><h3>Top three retrieved chunks, in order</h3><ol class="chunks">{''.join(chunks)}</ol><p class="note">Fusion score orders candidates; it is not a confidence percentage. Relevance labels are fixed for this question. Retrieved does not mean cited or approved.</p></section>'''
    return body


def write_traces():
    anchors = ['regulatory', 'employee', 'discovery']
    names = ['Regulatory investigation', 'Employee Q&A', 'Personal-data discovery']
    interpretation = {'regulatory': 'Both citations were verified. The sampled interpretation scored 0.57 on faithfulness, below the advisory 0.80 threshold; the other was not measured. An exact quote does not guarantee a sound interpretation.',
                      'employee': 'After exact approved-source verification, the advisory score is the lower of faithfulness and answer relevancy. Both were 1.00 for this response. That is not a calibrated probability or a policy exception.',
                      'discovery': 'Precision and recall compare flagged schema fields with fixed labels on the sample. The advisory score is the lower of those two values, not a legal classification or a population estimate.'}
    tabs = ''.join(f'<a href="#{anchor}">{escape(name)}</a>' for anchor, name in zip(anchors, names))
    body = f'<p class="kicker">Observability &nbsp; / &nbsp; LangWatch API read-back</p><h1>Can we trust this finding?</h1><p class="lead">Inspect three agent runs and a separate retrieval benchmark. A trace shows what happened; a verified quote, a relevance label and an officer’s decision answer different questions.</p><nav class="pills" aria-label="Evidence navigation"><a href="#architecture">Hybrid architecture</a><a href="#retrieval">Retrieved chunks &amp; scores</a>{tabs}<a href="judge/trace-receipts.json">Agent receipts ↗</a></nav>' + architecture()
    for anchor, name in zip(anchors, names):
        trace = TRACES[name]
        total = max(span['offset_ms'] + span['duration_ms'] for span in trace['spans'])
        spans = []
        for span in sorted(trace['spans'], key=lambda item: (item['offset_ms'], -item['duration_ms'])):
            offset, duration = span['offset_ms'], span['duration_ms']
            elapsed = f'{duration / 1000:.2f}s' if duration >= 1000 else f'{duration}ms'
            spans.append(f'<tr><td><code>{escape(span["name"])}</code></td><td class="track"><i style="left:{100 * offset / total:.2f}%;width:{100 * duration / total:.2f}%"></i></td><td>{elapsed}</td></tr>')
        scores = []
        for event in trace['evaluations']:
            value = '—' if event['score'] is None else f'{event["score"]:.2f}'
            scores.append(f'<tr><td><code>{escape(event["name"])}</code></td><td>{escape(event["status"])}</td><td>{value}</td></tr>')
        body += f'''<section class="receipt" id="{anchor}"><p class="kicker">Recorded trace &nbsp;·&nbsp; {escape(trace['started_utc'][:10])} UTC</p><h2>{escape(name)}</h2><p class="trace-id">Trace <code>{escape(trace['trace_id'])}</code> · {len(spans)} spans · {total / 1000:.2f} s</p><div class="columns"><div><h3>Execution timeline</h3><table><thead><tr><th>Span</th><th>Relative start</th><th>Duration</th></tr></thead><tbody>{''.join(spans)}</tbody></table></div><div><h3>Evaluation results</h3><table><thead><tr><th>Metric</th><th>Status</th><th>Score</th></tr></thead><tbody>{''.join(scores)}</tbody></table></div></div></section>'''
        body += f'<p><b>How to read this score:</b> {escape(interpretation[anchor])}</p>'
    body += '<p>Skipped means no measurement, not zero. The investigator checks citations for each finding but samples one finding per case for live faithfulness judging. These are individual demo runs, not aggregate accuracy claims.</p>'
    body += retrieval_evidence()
    (DOCS / 'observability.html').write_text(page('LangWatch trace explorer', body))


if __name__ == '__main__':
    write_tour()
    write_traces()
