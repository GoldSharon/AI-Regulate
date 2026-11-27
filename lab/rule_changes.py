import hashlib
import json
from itertools import groupby

from public_demo.sources import CATALOG, _internal

from . import corpus, store


def pinned(document, fingerprint):
    manifest, index, actual = corpus.load_document(document)
    if document.startswith('PDF-'):
        actual = hashlib.sha256(json.dumps([manifest,index], sort_keys=True).encode()).hexdigest()
    if actual != fingerprint:
        raise ValueError('Different evidence snapshot')
    return manifest, corpus.Corpus(document, manifest, index)


def earlier_pdfs(finding_id, selected=None):
    with store.connect() as conn:
        rows = conn.execute('''SELECT older.id, older.document, older.fingerprint, previous.title,
                   previous.manifest#>>'{artifacts,0,dates,issued}' AS issued, previous_scope.department
            FROM clausework_lab.findings finding JOIN clausework_lab.cases current_case ON current_case.id=finding.case_id
            JOIN clausework_lab.uploads current_pdf ON current_pdf.document=current_case.document
            JOIN clausework_lab.dashboard_case_scope current_scope ON current_scope.id=current_case.id
            JOIN clausework_lab.uploads previous ON previous.manifest#>>'{artifacts,0,dates,issued}' < current_pdf.manifest#>>'{artifacts,0,dates,issued}'
            JOIN clausework_lab.cases older ON older.document=previous.document AND older.fingerprint=previous.fingerprint
            JOIN clausework_lab.dashboard_case_scope previous_scope ON previous_scope.id=older.id
            WHERE finding.id=%s AND current_case.fingerprint=current_pdf.fingerprint AND (%s::uuid IS NULL OR older.id=%s)
              AND (current_scope.department IS NULL OR previous_scope.department IS NULL OR current_scope.department=previous_scope.department)
            ORDER BY issued DESC, older.id''', (finding_id, selected, selected)).fetchall()
    if selected is None:
        return [{key: row[key] for key in ('id','title','issued','department')} for row in rows]
    if not rows:
        return None
    row = rows[0]
    manifest, source = pinned(row['document'], row['fingerprint'])
    artifact = next(item for item in manifest['artifacts'] if item['id']==row['document'])
    return [{**{key: source.records[ref][key] for key in ('id','document','locator')}, 'quote':source.records[ref]['text'],
             'title':artifact['title'], 'dates':artifact['dates']} for ref in source.focal]


def baseline():
    manifest, index, _ = corpus.load_pack()
    public_rows, _ = _internal()
    documents = {item['id']: item for item in [*manifest['artifacts'], *CATALOG['internal']]
                 if item['kind'] == 'policy_handbook' and item.get('status') == 'approved'}
    return [{**{key: row[key] for key in ('id', 'document', 'locator', 'text')},
             'title': documents[row['document']]['title'], 'effective': documents[row['document']]['dates'].get('effective')}
            for row in [*index['internal'], *public_rows] if row.get('status') == 'approved' and row['document'] in documents]


def register(department=None):
    with store.connect() as conn:
        return conn.execute('''SELECT finding.id, work.document, upload.title, scope.department,
                finding.status, finding.payload->>'kind' AS kind, finding.payload->>'severity' AS severity,
                finding.payload->>'owner' AS owner, finding.ordinal + 1 AS number,
                coalesce((SELECT duty->>'summary' FROM jsonb_array_elements(scope.inventory) unit,
                    jsonb_array_elements(unit->'duties') duty WHERE duty->>'id'=finding.payload->>'duty_id' LIMIT 1),
                    finding.payload->>'answer') AS summary,
                (SELECT citation->>'locator' FROM jsonb_array_elements(finding.payload->'citations') citation
                 WHERE citation->>'document'=work.document LIMIT 1) AS locator
            FROM clausework_lab.findings finding JOIN clausework_lab.cases work ON work.id=finding.case_id
            JOIN clausework_lab.dashboard_case_scope scope ON scope.id=work.id
            LEFT JOIN clausework_lab.uploads upload ON upload.document=work.document
            WHERE (%s::text IS NULL OR scope.department=%s)
            ORDER BY (finding.status='awaiting_review') DESC, work.created_at DESC, finding.ordinal''',
            (department, department)).fetchall()


def comparison(finding_id):
    with store.connect() as conn:
        row = conn.execute('''SELECT finding.id, finding.case_id, finding.revision, finding.status, finding.payload,
                work.document, work.fingerprint FROM clausework_lab.findings finding
            JOIN clausework_lab.cases work ON work.id=finding.case_id WHERE finding.id=%s''', (finding_id,)).fetchone()
    if row is None:
        return None
    return _comparison(row, *pinned(row['document'], row['fingerprint']))


def _comparison(row, manifest, sources):
    data = row['payload']
    if data.get('verification', {}).get('citations_valid') is not True:
        raise ValueError('Unverified finding')
    documents = {item['id']: item for item in manifest['artifacts']}
    excerpts = {}
    for citation in data['citations']:
        record = sources.records.get(citation['id'])
        start, end = citation.get('start'), citation.get('end')
        if (not record or any(record[key] != citation.get(key) for key in ('locator', 'document', 'source_sha256'))
                or type(start) is not int or type(end) is not int or not 0 <= start < end <= len(record['text'])
                or record['text'][start:end] != citation.get('quote')):
            raise ValueError('Citation no longer resolves')
        artifact = documents[record['document']]
        excerpt = {key: citation[key] for key in ('id', 'document', 'locator', 'quote')}
        excerpt.update(title=artifact['title'], dates=artifact['dates'])
        if record['kind'] == 'policy_handbook' and artifact.get('status') != 'approved':
            raise ValueError('Not an approved policy')
        excerpts.setdefault(record['id'], []).append(excerpt)
    incoming = [part for key in sources.focal for part in excerpts.get(key, [])]
    policies = [part for key, group in excerpts.items() if sources.records[key]['kind'] == 'policy_handbook' for part in group]
    if not policies or not incoming:
        raise ValueError('Missing comparison evidence')
    prior = [{**part, 'relation': edge['relation'], 'amended_by': edge['source']}
             for edge in sources.edges if edge['source'] in sources.focal and edge['source'] in excerpts
             and edge['relation'] in {'amends_in_part', 'withdraws_in_full'}
             for part in excerpts.get(edge['target'], []) if sources.records[edge['target']]['kind'] == 'circular']
    return {**{key: row[key] for key in ('id', 'case_id', 'revision', 'status', 'document')},
            **{key: data.get(key) for key in ('kind', 'severity', 'answer', 'owner', 'deadline', 'action')},
            'score': data.get('trust', {}).get('score'), 'title': documents[row['document']]['title'],
            'policies': policies, 'incoming': incoming, 'prior': prior}


def department_policies(department):
    with store.connect() as conn:
        rows = conn.execute('''SELECT finding.id, finding.case_id, finding.ordinal + 1 AS number,
                finding.revision, finding.status, finding.payload, work.document, work.fingerprint
            FROM clausework_lab.dashboard_case_scope scope JOIN clausework_lab.cases work ON work.id=scope.id
            JOIN clausework_lab.findings finding ON finding.case_id=work.id WHERE scope.department=%s
            ORDER BY work.created_at DESC, work.id, finding.ordinal''', (department,)).fetchall()
    policies = {}
    withheld = 0
    try:
        catalogue, _ = _internal(with_titles=True)
    except (ValueError, OSError):
        catalogue = []
    hashes = {doc['id']: doc['sha256'] for doc in CATALOG['internal']}
    titles = {(item['document'], item['id'], hashes[item['document']]): item['title'] for item in catalogue if 'title' in item}
    for (document, fingerprint), findings in groupby(rows, key=lambda row: (row['document'], row['fingerprint'])):
        try:
            manifest, sources = pinned(document, fingerprint)
        except (ValueError, OSError, RuntimeError):
            withheld += sum(1 for _ in findings)
            continue
        for row in findings:
            try:
                detail = _comparison(row, manifest, sources)
            except ValueError:
                withheld += 1
                continue
            review = {'id': row['id'], 'number': row['number'], 'title': detail['title'], 'status': row['status'],
                      'locators': list(dict.fromkeys(part['locator'] for part in detail['incoming']))}
            for policy_id in dict.fromkeys(part['id'] for part in detail['policies']):
                record = sources.records[policy_id]
                key = (record['document'], policy_id, record['source_sha256'])
                if key not in policies:
                    handbook = next(doc for doc in manifest['artifacts'] if doc['id'] == record['document'])
                    policies[key] = {**{field: record[field] for field in ('id', 'document', 'locator', 'text', 'source_sha256')},
                                     'title': titles.get(key), 'handbook': handbook['title'], 'findings': []}
                policies[key]['findings'].append(review)
    return {'policies': sorted(policies.values(), key=lambda item: (item['document'], item['id'], item['source_sha256'])),
            'withheld_findings': withheld}
