"""Opt-in LangWatch evidence run. Only permits the fixed, published fictional corpus and questions."""

import argparse
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from lab.corpus import Corpus, load_pack
from lab.provider import azure_client
from lab.retrieval import Retrieval
from lab.telemetry import configure, emit_metrics, span


PACK = '0576017df1382c8d7ed4ba0410ee666e8743726cc2084e7845eed10234d214b0'
DEPTH = 3
CASES = {
    'access': ('How quickly is a supplier login disabled after their contract ends, and who runs the control?', ('P-17', 'C-17')),
    'workspace': ('Can our support team paste a real customer ticket into Mossquill Desk if names are removed?', ('P-24', 'C-24')),
    'notices': ('Where do staff publish monthly service hours and record the publication date?', ('P-31', 'C-31')),
    'keywords': ('Supplier access removal', ('P-17', 'C-17')),
}


def fixture():
    manifest, index, digest = load_pack()
    if digest != PACK:
        raise ValueError('Refusing to export: evidence is not the reviewed public fixture.')
    return Corpus('DEMO-VA-02', manifest, index)


def metrics(ranking, expected):
    if len(ranking) != len(set(ranking)) or not expected:
        raise ValueError('Unique candidates and nonempty reference labels required')
    hits = [rank for rank, candidate in enumerate(ranking[:DEPTH], 1) if candidate in expected]
    return {'retrieval.precision_at_3': len(hits) / DEPTH, 'retrieval.recall_at_3': len(hits) / len(set(expected)),
            'retrieval.reciprocal_rank_at_3': 1 / hits[0] if hits else 0.0}


def record():
    corpus = fixture()
    if not os.getenv('LANGWATCH_OTLP_ENDPOINT') or not os.getenv('LANGWATCH_API_KEY'):
        raise ValueError('Configure the LangWatch OTLP endpoint and project key.')
    for name in ('LANGFUSE_BASE_URL', 'LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY'):
        os.environ.pop(name, None)
    exporter = configure('clausework.retrieval.benchmark')
    traces = []
    try:
        with azure_client() as client:
            retrieval = Retrieval(corpus, PACK, client, os.environ['AZURE_OPENAI_EMBEDDING_DEPLOYMENT'])
            for case, (question, expected) in CASES.items():
                with span('benchmark.retrieval.' + case, kind='rag') as current:
                    rows = retrieval.search_ranked(question)[:DEPTH]
                    contexts = [{'document_id': row['document'], 'chunk_id': row['id'], 'content': corpus.records[row['id']]['text']} for row in rows]
                    current.set_attribute('langwatch.input', json.dumps({'type': 'text', 'value': question}))
                    current.set_attribute('langwatch.rag_contexts', json.dumps(contexts))
                    current.set_attribute('app.benchmark.ranking', json.dumps([{**row, 'rrf': round(row['rrf'], 8)} for row in rows]))
                    trace_id = format(current.get_span_context().trace_id, '032x')
                    emit_metrics(current, metrics([row['id'] for row in rows], expected), trace_id)
                    traces.append(trace_id)
    finally:
        exporter.shutdown()
    print(' '.join(traces))


def receipt(trace, corpus, case, project, trace_id):
    question, expected = CASES[case]
    if trace.get('project_id') != project or trace.get('trace_id') != trace_id:
        raise ValueError('Wrong LangWatch project or trace')
    root, = [entry for entry in trace['spans'] if entry['name'] == 'benchmark.retrieval.' + case]
    if root['input']['value'] != question:
        raise ValueError('Unexpected question')
    contexts = root['contexts']
    ranking = root['params']['app']['benchmark']['ranking']
    rows = json.loads(ranking) if isinstance(ranking, str) else ranking
    if len(rows) != len(contexts) or len(rows) != DEPTH:
        raise ValueError('Incomplete evidence read-back')
    chunks = []
    for row, context in zip(rows, contexts, strict=True):
        reference = corpus.records[row['id']]
        if (reference['kind'] not in {'policy_handbook', 'control_register'} or reference['id'] != context['chunk_id']
                or reference['document'] != context['document_id'] or reference['text'] != context['content']
                or row['locator'] != reference['locator'] or row['document'] != reference['document']):
            raise ValueError('LangWatch passage differs from the approved fixture')
        ranks = [row['semantic_rank']] + ([row['keyword_rank']] if row['keyword_rank'] is not None else [])
        if (not all(type(rank) is int and rank > 0 for rank in ranks)
                or not math.isclose(row['rrf'], sum(1 / (60 + rank) for rank in ranks), abs_tol=5.1e-9)
                or (chunks and row['rrf'] > chunks[-1]['rrf'])):
            raise ValueError('Invalid fusion score or retrieval order')
        chunks.append({'id': reference['id'], 'document': reference['document'], 'locator': reference['locator'],
                       'text': context['content'], 'rrf': float(row['rrf']), 'semantic_rank': int(row['semantic_rank']),
                       'keyword_rank': int(row['keyword_rank']) if row['keyword_rank'] is not None else None})
    scores = {}
    for name, value in metrics([row['id'] for row in chunks], expected).items():
        evaluation, = [item for item in trace['evaluations'] if item['name'] == name and item['status'] == 'processed']
        if not math.isclose(value, evaluation['score'], abs_tol=1e-6):
            raise ValueError('LangWatch evaluation did not reproduce')
        scores[name] = evaluation['score']
    return {'case': case, 'trace_id': trace_id, 'question': question, 'expected': expected, 'chunks': chunks, 'metrics': scores,
            'started_utc': datetime.fromtimestamp(root['timestamps']['started_at'] / 1000, timezone.utc).isoformat()}


def readback(ids, path):
    corpus = fixture()
    results = []
    with httpx.Client(base_url=os.environ['LANGWATCH_ENDPOINT'], headers={'X-Auth-Token': os.environ['LANGWATCH_API_KEY']},
                      follow_redirects=False, trust_env=False, timeout=10) as client:
        for case, trace_id in zip(CASES, ids, strict=True):
            for attempt in range(15):
                response = client.get('/api/v1/traces/' + trace_id)
                if response.status_code != 404:
                    response.raise_for_status()
                    data = response.json()
                    if len([item for item in data.get('evaluations', []) if item['name'].startswith('retrieval.')]) >= 3:
                        break
                if attempt == 14:
                    raise RuntimeError('No complete LangWatch evaluation; no receipt written.')
                time.sleep(2)
            results.append(receipt(data, corpus, case, os.environ['LANGWATCH_PROJECT_ID'], trace_id))
    path.write_text(json.dumps({'pack_sha256': PACK, 'k': DEPTH, 'runs': results}, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('record')
    fetch = commands.add_parser('readback')
    fetch.add_argument('traces', nargs=len(CASES))
    fetch.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'record':
        record()
    else:
        readback(args.traces, args.output)
