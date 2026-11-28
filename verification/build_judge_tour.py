"""Rebuild the public, static judge tour from reviewed screenshots and allowlisted receipts."""

import json
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
STEPS = json.loads((DOCS / 'judge/tour.json').read_text())
TRACES = json.loads((DOCS / 'judge/trace-receipts.json').read_text())
REPO = 'https://github.com/GoldSharon/AI-Regulate'


def page(title, body, script=''):
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · Clausework Lab</title><link rel="stylesheet" href="judge/style.css"><body><a href="#content" class="skip">Skip to content</a><header class="bar"><div><a class="brand" href="index.html">Clausework <span>Lab</span></a><nav aria-label="Main"><a href="index.html">Product tour</a><a href="observability.html">Trace explorer</a><a href="{REPO}">GitHub ↗</a></nav></div></header><main id="content">{body}</main><footer>Clausework Lab · Recorded demonstration with synthetic internal data · No model calls or sign-off actions on this site.</footer>{script}</body></html>'''


def write_tour():
    options, cards = [], []
    gallery = ['# Product screenshot gallery', '', 'Screenshots from the running application with fictional internal data. The final image is a read-only rendering of recorded LangWatch API results. Click a screenshot to inspect it at full size.', '', '[Project overview](../README.md) · [LangWatch receipts](judge/trace-receipts.json)', '']
    for index, (slug, group, title, caption) in enumerate(STEPS, 1):
        image = f'judge/screens/{slug}.{"jpg" if slug == "mailpit" else "png"}'
        options.append(f'<option value="{slug}">{index:02} · {escape(title)}</option>')
        extra = '<p><a href="observability.html">Explore all three agent traces →</a></p>' if slug == 'langwatch' else ''
        cards.append(f'<article id="{slug}" class="step"><p class="kicker">{index:02} / {len(STEPS)} &nbsp;·&nbsp; {escape(group)}</p><h2>{escape(title)}</h2><p>{escape(caption)}</p>{extra}<a class="photo" href="{image}" aria-label="Full-size screenshot: {escape(title)}"><img src="{image}" alt="{escape(title)}" loading="{"eager" if index == 1 else "lazy"}"></a></article>')
        gallery.extend([f'## {index:02} · {title}', '', caption, '', f'[![{title}]({image})]({image})', ''])
    body = f'''<p class="kicker">Judge edition &nbsp; / &nbsp; interactive screenshot tour</p><h1>From circular to sign-off.</h1><p class="lead">Follow a regulatory change from source to owner, then inspect what the agents actually did. This is a recorded, read-only tour of the working app.</p><div class="tour-controls" hidden><label>Jump to a screen<select id="picker">{''.join(options)}</select></label><div><button id="prev">← Previous</button> <button id="next">Next →</button></div></div><div id="steps">{''.join(cards)}</div>'''
    (DOCS / 'index.html').write_text(page('Judge tour', body, '<script src="judge/tour.js"></script>'))
    (DOCS / 'GALLERY.md').write_text('\n'.join(gallery))


def write_traces():
    anchors = ['regulatory', 'employee', 'discovery']
    names = ['Regulatory investigation', 'Employee Q&A', 'Personal-data discovery']
    tabs = ''.join(f'<a href="#{anchor}">{escape(name)}</a>' for anchor, name in zip(anchors, names))
    body = f'<p class="kicker">Observability &nbsp; / &nbsp; LangWatch API read-back</p><h1>Inside three agent runs.</h1><p class="lead">Real spans and evaluation results, read back from the project after ingestion. This is a public, read-only rendering; the private LangWatch console is not exposed.</p><nav class="pills" aria-label="Trace selection">{tabs}<a href="judge/trace-receipts.json">Source JSON ↗</a></nav>'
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
    body += '<p>Skipped means no measurement, not zero. The investigator checks citations for each finding but samples one finding per case for live faithfulness judging. These are individual demo runs, not aggregate accuracy claims.</p>'
    (DOCS / 'observability.html').write_text(page('LangWatch trace explorer', body))


if __name__ == '__main__':
    write_tour()
    write_traces()
