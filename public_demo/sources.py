"""Offline extraction of one pinned circular and the fictional bank's approved rows."""

import hashlib
import json
import os
import re
from io import BytesIO
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / 'catalog.json').read_bytes())
DOCUMENTS = tuple(CATALOG['records'])
NUMBER = re.compile(r'^(\d+(?:\.\d+)*)\.\s+')


def source(document):
    if document not in DOCUMENTS:
        raise ValueError(f'Unknown public circular: {document}')
    return CATALOG['records'][document]


def cache_path(document):
    source(document)
    return Path(os.environ.get('PUBLIC_DEMO_CACHE', ROOT / '.cache')) / f'{document}.pdf'


def validate_pdf(document, data):
    record = source(document)
    if (len(data) != record['bytes'] or not data.startswith(b'%PDF-')
            or hashlib.sha256(data).hexdigest() != record['sha256']):
        raise ValueError(f'Not the pinned PDF (length, magic or SHA-256 mismatch): {document}')


def _enumerate(document, data):
    import pypdf

    parser = CATALOG['parser']
    if pypdf.__version__ != parser['version']:
        raise RuntimeError(f"Pinned parser required: pypdf=={parser['version']}; found {pypdf.__version__}")
    pages = pypdf.PdfReader(BytesIO(data), strict=True).pages
    record = source(document)
    if len(pages) != record['pages'] or len(record['page_regions']) != len(pages):
        raise ValueError(f'Page count mismatch: {document}')
    options = {key: parser[key] for key in ('extraction_mode', 'layout_mode_space_vertically', 'layout_mode_strip_rotated')}
    clauses = {}
    active = None
    for page_number, (page, region) in enumerate(zip(pages, record['page_regions']), 1):
        layout = page.extract_text(**options)
        lines = [' '.join(line.split()) for line in layout.splitlines() if line.strip()]
        annex = region['section'] == 'annex'
        last_end = 0
        for start, end in region['lines']:
            if not last_end < start <= end <= len(lines):
                raise ValueError(f'Invalid extraction region: {document}, page {page_number}')
            last_end = end
            for number in range(start, end + 1):
                text = lines[number - 1]
                match = NUMBER.match(text)
                if match and annex and '.' not in match[1]:
                    active = None
                    continue
                if match or not clauses:
                    paragraph = match[1] if match else '1'
                    label = ('Annex ' if annex else '') + '§' + paragraph
                    key = f'{document} {label}'
                    if key in clauses:
                        raise ValueError(f'Duplicate paragraph: {key}')
                    active = clauses[key] = {'id': key, 'document': document, 'lines': [], 'spans': [],
                                             'label': label if match else 'opening paragraph (unnumbered)'}
                if active is None:
                    raise ValueError(f'Unexpected continuation: {document}, page {page_number}, line {number}')
                active['lines'].append(text)
                spans = active['spans']
                if spans and spans[-1]['page'] == page_number and spans[-1]['end'] + 1 == number:
                    spans[-1]['end'] = number
                else:
                    spans.append({'page': page_number, 'start': number, 'end': number})

    rows, locators = [], []
    for clause in clauses.values():
        spans = clause['spans']
        positions = '; '.join(f"PDF p. {span['page']}, lines {span['start']}–{span['end']}" for span in spans)
        rows.append({'id': clause['id'], 'document': document, 'locator': f"{clause['label']}; {positions}",
                     'text': ' '.join(clause['lines'])})
        locators.append({'id': clause['id'], 'page': spans[0]['page'], 'spans': spans})
    return rows, locators


def _internal(*, with_titles=False):
    rows, edges = [], []
    for artifact in CATALOG['internal']:
        data = (ROOT / artifact['file']).read_bytes()
        if hashlib.sha256(data).hexdigest() != artifact['sha256']:
            raise ValueError(f"Internal fixture checksum mismatch: {artifact['file']}")
        control = artifact['kind'] == 'control_register'
        for line_no, line in enumerate(data.decode().splitlines()[1:], 2):
            cells = line.split('\t')
            if len(cells) != (6 if control else 3) or not all(cells):
                raise ValueError(f"Invalid row: {artifact['file']}:{line_no}")
            rows.append({'id': cells[0], 'document': artifact['id'], 'locator': f"{artifact['file']}:{line_no}",
                         'text': line if control else cells[2], 'status': 'approved', 'kind': 'control' if control else 'policy'})
            if with_titles and not control:
                rows[-1]['title'] = cells[1]
            if control:
                edges.append({'source': cells[0], 'relation': 'lists_policy', 'target': cells[1]})
    return rows, edges


def load(document):
    """Return (lab manifest, evidence index, SHA-256 fingerprint). Never uses the network."""
    record = source(document)
    path = cache_path(document)
    if not path.is_file():
        raise FileNotFoundError(f'Missing {path}; run: python -m public_demo.download {document}')
    data = path.read_bytes()
    validate_pdf(document, data)
    clauses, locators = _enumerate(document, data)
    dates = {'issued': record['issued_on']}
    if 'effective_on' in record:
        dates['effective'] = record['effective_on']
    circular = {**record, 'id': document, 'kind': 'circular', 'dates': dates, 'status': 'historical',
                'file': path.name, 'storage': 'local_pdf_cache', 'fictional': False, 'locators': locators}
    manifest = {'id': 'historical-rbi-demo', 'version': 1, 'authority': CATALOG['issuer'],
                'verified_on_utc': CATALOG['verified_on_utc'], 'parser': dict(CATALOG['parser']),
                'artifacts': [circular, *CATALOG['internal']]}
    internal, edges = _internal()
    index = {'clauses': clauses, 'internal': internal, 'edges': edges}
    digest = hashlib.sha256(json.dumps([manifest, index], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return manifest, index, digest
