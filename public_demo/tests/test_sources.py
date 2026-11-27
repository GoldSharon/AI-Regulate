import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from public_demo import download, sources


class CacheTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.cache = Path(temp)
        self.enterContext(patch.dict(os.environ, PUBLIC_DEMO_CACHE=temp))

    def test_load_requires_explicit_fetch_of_known_id(self):
        with patch.object(download, 'urlopen', side_effect=AssertionError):
            with self.assertRaisesRegex(FileNotFoundError, 'python -m public_demo.download RBI-DEMO-1'):
                sources.load('RBI-DEMO-1')
            for entry in ('../outside', 'RBI-DEMO-4'):
                with self.assertRaisesRegex(ValueError, 'Unknown public circular'):
                    sources.load(entry)
            self.assertEqual(list(self.cache.iterdir()), [])

    def test_corrupt_file_fails_before_parse_and_is_not_overwritten(self):
        document = 'RBI-DEMO-3'
        path = sources.cache_path(document)
        path.write_bytes(b'%PDF-' + bytes(sources.source(document)['bytes'] - 5))
        with patch.object(sources, '_enumerate', side_effect=AssertionError), patch.object(download, 'urlopen', side_effect=AssertionError):
            for function in (sources.load, download.download):
                with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                    function(document)
        self.assertTrue(path.is_file())

    def test_rejects_html_from_publisher_without_caching(self):
        with patch.object(download, 'urlopen', return_value=io.BytesIO(b'<html>Challenge</html>')):
            with self.assertRaisesRegex(ValueError, 'No verified download'):
                download.download('RBI-DEMO-1')
        self.assertEqual(list(self.cache.iterdir()), [])


class RealPDFTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        missing = [doc for doc in sources.DOCUMENTS if not sources.cache_path(doc).is_file()]
        if missing:
            message = 'Missing real PDFs; explicitly run python -m public_demo.download ' + ' '.join(missing)
            if os.environ.get('PUBLIC_DEMO_REQUIRE_CACHE') == '1':
                raise AssertionError(message)
            raise unittest.SkipTest(message)

    def test_complete_labels_and_reconstructed_source_text(self):
        from pypdf import PdfReader

        gold = (sources.ROOT / 'gold.json').read_bytes()
        self.assertEqual(hashlib.sha256(gold).hexdigest(), '03dcc67c0b7d0c22db21fbb3399d15caffb3f747ca43032120ca47d3f0c7c27b')
        labels = json.loads(gold)['documents']
        self.assertEqual(set(labels), set(sources.DOCUMENTS))
        multipage = {}
        for document, expected in labels.items():
            with self.subTest(document=document):
                manifest, index, digest = sources.load(document)
                circular, = [item for item in manifest['artifacts'] if item['kind'] == 'circular']
                self.assertEqual(circular['id'], document)
                pdf = sources.cache_path(document).read_bytes()
                self.assertEqual(hashlib.sha256(pdf).hexdigest(), expected['pdf_sha256'])
                self.assertEqual(circular['sha256'], expected['pdf_sha256'])
                self.assertEqual({row['document'] for row in index['clauses']}, {document})
                candidates = {row['id']: row for row in index['clauses']}
                self.assertFalse(expected['positives'].keys() & expected['negatives'].keys())
                self.assertEqual(set(candidates), expected['positives'].keys() | expected['negatives'].keys())
                self.assertEqual(len(candidates), len(index['clauses']))
                self.assertEqual(len(candidates), len(circular['locators']))
                pages = []
                for page in PdfReader(io.BytesIO(pdf)).pages:
                    layout = page.extract_text(extraction_mode='layout', layout_mode_space_vertically=False)
                    pages.append([line for line in layout.splitlines() if line.strip()])
                seen_pages = set()
                for locator in circular['locators']:
                    row = candidates[locator['id']]
                    lines, numbers = [], []
                    for span in locator['spans']:
                        page, start, end = span['page'], span['start'], span['end']
                        self.assertIn(f'PDF p. {page}, lines {start}–{end}', row['locator'])
                        seen_pages.add(page)
                        numbers.append(page)
                        lines.extend(pages[page - 1][start - 1:end])
                    self.assertEqual(row['text'], ' '.join(' '.join(lines).split()))
                    if len(set(numbers)) > 1:
                        multipage[row['id']] = numbers
                self.assertEqual(seen_pages, set(range(1, circular['pages'] + 1)))
                self.assertEqual(sources.load(document)[2], digest)
        self.assertEqual(multipage, {'RBI-DEMO-1 §3': [1, 2], 'RBI-DEMO-2 Annex §5.1': [3, 4]})

    def test_only_requested_pdf_and_internal_sources_read(self):
        document = 'RBI-DEMO-2'
        pdf = sources.cache_path(document).read_bytes()
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, PUBLIC_DEMO_CACHE=temp):
            with patch.object(download, 'urlopen', return_value=io.BytesIO(pdf)) as fetch:
                path = download.download(document)
                self.assertEqual(fetch.call_count, 1)
            allowed = {path, sources.ROOT / 'controls.tsv', sources.ROOT / 'policies.tsv'}
            original_open = Path.open

            def guarded_open(target, *args, **kwargs):
                self.assertIn(target, allowed)
                return original_open(target, *args, **kwargs)

            with patch.object(Path, 'open', guarded_open), patch.object(download, 'urlopen', side_effect=AssertionError):
                self.assertEqual(path, download.download(document))
                self.assertEqual(len(sources.load(document)[1]['clauses']), 15)

    def test_lab_corpus_dates_kinds_and_control_relationships(self):
        from lab import corpus

        for document in sources.DOCUMENTS:
            with self.subTest(document=document):
                manifest, index, _ = corpus.load_document(document)
                loaded = corpus.Corpus(document, manifest, index)
                self.assertEqual(loaded.focal, [row['id'] for row in index['clauses']])
                self.assertEqual({row['id'] for row in loaded.catalogue()}, set(loaded.focal))
                self.assertTrue(all(loaded.records[key]['dates']['issued'] == sources.source(document)['issued_on'] for key in loaded.focal))
                controls = [row for row in loaded.records.values() if row['kind'] == 'control_register']
                self.assertTrue(controls)
                for control in controls:
                    control_id, policy_id, _, system, owner, _ = control['text'].split('\t')
                    self.assertEqual(control_id, control['id'])
                    self.assertTrue(system and owner)
                    self.assertEqual(loaded.records[policy_id]['kind'], 'policy_handbook')
                    self.assertLessEqual(loaded.records[policy_id]['dates']['effective'], sources.source(document)['issued_on'])
                    self.assertIn({'source': control_id, 'relation': 'lists_policy', 'target': policy_id}, loaded.edges)

    def test_wrong_parser_version_fails_closed(self):
        with patch('pypdf.__version__', 'unexpected'), self.assertRaisesRegex(RuntimeError, 'Pinned parser required'):
            sources.load('RBI-DEMO-1')


if __name__ == '__main__':
    unittest.main()
