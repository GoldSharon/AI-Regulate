"""Capture an API run or replay a checksummed local snapshot without model calls."""
import argparse
import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

from lab.corpus import PUBLIC, Corpus, load_document


ROOT = Path(__file__).resolve().parents[1]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def metrics(tp, fp, fn):
    return {'tp': tp, 'fp': fp, 'fn': fn, 'precision': tp / (tp + fp) if tp + fp else None,
            'recall': tp / (tp + fn) if tp + fn else None}


def benchmark(cases, gold):
    result = {}
    for document in PUBLIC:
        candidates = [case for case in cases if case['document'] == document]
        if len(candidates) != 1:
            raise ValueError('Use a fresh demo database with one case per pinned public document.')
        case = candidates[0]
        manifest, index, fingerprint = load_document(document)
        corpus = Corpus(document, manifest, index)
        reference = gold['documents'][document]
        if case['fingerprint'] != fingerprint or reference['pdf_sha256'] != corpus.records[corpus.focal[0]]['source_sha256']:
            raise ValueError('Case or reference does not match the verified PDF')
        positives = set(reference['positives'])
        expected = positives | set(reference['negatives'])
        ids = [row['clause'] for row in case['inventory']]
        if set(ids) != expected or len(ids) != len(expected) or set(ids) != set(corpus.focal):
            raise ValueError(f'Parsed, expected and dispositioned inventories do not agree: {document}')
        predicted = {row['clause'] for row in case['inventory'] if row['label'] == 'obligation'}
        duties = [duty for row in case['inventory'] for duty in row['duties']]
        drafts = case['findings']
        if {duty['id'] for duty in duties if duty['mapping'] == 'drafted'} != {finding['duty_id'] for finding in drafts}:
            raise ValueError('Mapping ledger and actual findings disagree')
        scores, citations = [], 0
        for finding in drafts:
            for citation in finding['citations']:
                record = corpus.records[citation['id']]
                if (citation['source_sha256'] != record['source_sha256'] or citation['document'] != record['document']
                        or citation['locator'] != record['locator'] or record['text'][citation['start']:citation['end']] != citation['quote']):
                    raise ValueError('A recorded citation no longer resolves to its source')
                citations += 1
            trust = finding['history'][0]['before']['trust'] if finding['history'] else finding['trust']
            scores.append(trust.get('score'))
        result[document] = {**metrics(len(predicted & positives), len(predicted - positives), len(positives - predicted)),
            'false_positive_ids': sorted(predicted - positives), 'false_negative_ids': sorted(positives - predicted),
            'unclear_ids': [row['clause'] for row in case['inventory'] if row['label'] == 'unclear'],
            'fingerprint': fingerprint, 'source_units': len(expected), 'extracted_duties': len(duties),
            'unmapped_duties': [duty['id'] for duty in duties if duty['mapping'] != 'drafted'],
            'drafts': len(drafts), 'resolved_citations': citations, 'ragas_before_officer_edits': [s for s in scores if s is not None],
            'unscored_drafts': scores.count(None)}
    return result, metrics(*(sum(item[key] for item in result.values()) for key in ('tp', 'fp', 'fn')))


def render(snapshot, output):
    esc = lambda value: html.escape(str(value), quote=True)
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
             '<title>Recorded compliance investigation</title><style>body{font:16px/1.55 system-ui;max-width:960px;margin:3rem auto;padding:0 1rem;color:#2d2535}summary{cursor:pointer}section{border-top:2px solid #5f4680;padding:1rem 0}blockquote{border-left:3px solid #bda8d8;padding-left:1rem}pre{white-space:pre-wrap}</style>',
             '<h1>Recorded run · read-only replay</h1><p>No model calls. No officer actions. Historical material, not current law.</p>',
             f'<p>Captured {esc(snapshot["at"])}. Clause detection on the source-first reference: {esc(snapshot["micro"])}. These are not scores for atomic duties, mapping accuracy or legal correctness.</p>']
    for case in snapshot['cases']:
        score = snapshot['benchmark'][case['document']]
        parts.extend([f'<section><h2>{esc(case["document"])}</h2>', f'<p>{esc(case.get("note") or "No open evidence question recorded.")}</p>',
                      f'<p>Clause precision: {esc(score["precision"])} · recall: {esc(score["recall"])} · sampled Ragas faithfulness: {esc(score["ragas_before_officer_edits"])} · unscored drafts: {score["unscored_drafts"]}</p>',
                      '<details><summary>All source dispositions and tool receipts</summary><pre>' + esc(json.dumps([case['inventory'], case['steps']], indent=2, ensure_ascii=False)) + '</pre></details>'])
        for finding in case['findings']:
            parts.append(f'<details><summary>{esc(finding["kind"])} · {esc(finding["owner"])} · {esc(finding["status"])}</summary><p>{esc(finding["answer"])}</p><p>Proposed action: {esc(finding["action"])}</p>')
            parts.extend(f'<blockquote>{esc(row["quote"])} — {esc(row["document"])}, {esc(row["locator"])}</blockquote>' for row in finding['citations'])
            parts.append('<p>Decision history: ' + esc([(event['decision'],event['actor']) for event in finding['history']]) + '</p></details>')
        parts.append('</section>')
    output.write_text('\n'.join(parts) + '</html>', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['capture','replay'])
    parser.add_argument('--base', default='http://127.0.0.1:8791')
    parser.add_argument('--dir', type=Path, default=ROOT/'artifacts'/'recorded-run')
    args = parser.parse_args()
    args.dir.mkdir(parents=True, exist_ok=True)
    path = args.dir/'snapshot.json'
    if args.mode == 'capture':
        def read(endpoint):
            with urlopen(args.base.rstrip('/')+endpoint, timeout=10) as resp:
                return json.load(resp)
        cases = [case for case in read('/api/cases') if case['document'] in PUBLIC]
        tasks = [task for task in read('/api/tasks') if task['case_id'] in {case['id'] for case in cases}]
        reference_bytes = (ROOT/'public_demo'/'gold.json').read_bytes()
        gold = json.loads(reference_bytes)
        scores, micro = benchmark(cases, gold)
        snapshot = {'at': datetime.now(timezone.utc).isoformat(), 'cases': cases, 'tasks': tasks, 'benchmark': scores,
                    'micro': micro, 'reference_sha256': hashlib.sha256(reference_bytes).hexdigest(), 'reference_provenance': gold['provenance']}
        path.write_text(json.dumps({'digest':digest(snapshot), 'snapshot':snapshot}, ensure_ascii=False), encoding='utf-8')
    archive = json.loads(path.read_text(encoding='utf-8'))
    snapshot = archive['snapshot']
    if digest(snapshot) != archive['digest']:
        raise ValueError('Snapshot integrity check failed')
    render(snapshot, args.dir/'replay.html')
    print(json.dumps({'at':snapshot['at'],'snapshot_sha256':archive['digest'],'benchmark':snapshot['benchmark'],
                      'micro':snapshot['micro'],'tasks':len(snapshot['tasks'])}, indent=2))


if __name__ == '__main__':
    main()
