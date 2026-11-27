import hashlib
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / 'evidence'
PUBLIC = ('RBI-DEMO-1', 'RBI-DEMO-2', 'RBI-DEMO-3')
DOCUMENTS = ('DEMO-VA-01', 'DEMO-VA-02', 'DEMO-VA-03', *PUBLIC)


def load_pack(root=ROOT):
    checksums = {name: value for value, name in (line.split('  ', 1) for line in (root / 'SHA256SUMS').read_text().splitlines())}
    manifest_bytes = (root / 'manifest.json').read_bytes()
    index_bytes = (root / 'index.json').read_bytes()
    for name, content in [('manifest.json', manifest_bytes), ('index.json', index_bytes)]:
        if hashlib.sha256(content).hexdigest() != checksums.get(name):
            raise ValueError(f'Pinned pack checksum mismatch: {name}')
    manifest = json.loads(manifest_bytes)
    digest = hashlib.sha256(index_bytes)
    for item in sorted(manifest['artifacts'], key=lambda entry: entry['id']):
        path = (root / item['file']).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError('Invalid fixture path')
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != item['sha256']:
            raise ValueError(f'Fixture checksum mismatch: {item["id"]}')
        digest.update(actual.encode())
    digest.update(json.dumps(manifest['artifacts'], sort_keys=True).encode())
    return manifest, json.loads(index_bytes), digest.hexdigest()


def load_document(document):
    if re.fullmatch(r'PDF-[a-f0-9]{64}', document):
        from .pdf_intake import load
        return load(document)
    if document not in DOCUMENTS:
        raise ValueError('Unknown document')
    if document in PUBLIC:
        from public_demo.sources import load
        return load(document)
    return load_pack()


def fingerprint(document):
    return load_document(document)[2]


class Corpus:
    def __init__(self, document, manifest, index):
        if document not in DOCUMENTS and not re.fullmatch(r'PDF-[a-f0-9]{64}', document):
            raise ValueError('Unknown fixture document')
        self.document = document
        versions = {item['id']: item for item in manifest['artifacts']}
        cutoff = versions[document]['dates']['issued']
        self.records = {}
        self.focal = []
        for group in ('clauses', 'internal'):
            for row in index[group]:
                version = versions[row['document']]
                if version.get('status') in {'pending', 'draft'}:
                    continue
                if group == 'clauses' and version['dates']['issued'] > cutoff:
                    continue
                if group == 'internal' and document.startswith('PDF-') and any(value > cutoff for value in version['dates'].values()):
                    continue
                if version['kind'] not in {'policy_handbook', 'control_register', 'circular'}:
                    continue
                record = {key: row[key] for key in ('id', 'document', 'locator', 'text')}
                record.update(kind=version['kind'], dates=version['dates'], source_sha256=version['sha256'])
                if row['id'] in self.records or not isinstance(row['text'], str) or not row['text'].strip():
                    raise ValueError('Invalid fixture evidence index')
                self.records[row['id']] = record
                if row['document'] == document:
                    self.focal.append(row['id'])
        if not self.focal:
            raise ValueError('Missing focal clauses')
        self.edges = [edge for edge in index['edges'] if edge['source'] in self.records and edge['target'] in self.records]

    def catalogue(self):
        return [{key: row[key] for key in ('id', 'document', 'locator')}
                for row in self.records.values() if row['kind'] == 'circular']
