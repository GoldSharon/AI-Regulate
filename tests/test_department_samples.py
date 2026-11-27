import json
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.pdf_reader import read
from sample_data.departments import seed


class DepartmentSampleTests(unittest.TestCase):
    def test_three_distinct_previewable_pdfs_with_citable_clauses(self):
        root = Path(seed.__file__).resolve().parent
        samples = json.loads((root / 'samples.json').read_text())
        self.assertCountEqual([sample['department'] for sample in samples], ['RBI','SEBI','IRDAI'])
        document_ids = set()
        for sample in samples:
            with self.subTest(department=sample['department']), patch.object(seed.pdf_intake, 'ingest', side_effect=AssertionError('Preview wrote to storage')):
                result = seed.seed(sample, False)
                document_ids.add(result['document'])
                self.assertIn('Fictional demo', result['title'])
                passages = read((root / sample['file']).read_bytes())
                self.assertIn('Not issued by a regulator', passages[0]['text'])
                self.assertEqual([row['text'] for row in passages[1:]], [f'{number}. {clause}' for number, clause in enumerate(sample['clauses'], 1)])
                self.assertEqual(result['clauses'], 3)
        self.assertEqual(len(document_ids), 3)
