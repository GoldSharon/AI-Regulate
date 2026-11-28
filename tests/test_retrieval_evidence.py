import json
import unittest
from pathlib import Path
from unittest.mock import patch

from verification import retrieval_probe as probe


class RetrievalEvidenceTests(unittest.TestCase):
    def test_rank_metrics_and_short_list(self):
        metrics = probe.metrics(['distractor', 'relevant'], {'relevant', 'missing'})
        self.assertEqual(list(metrics.values()), [1 / 3, 1 / 2, 1 / 2])
        self.assertEqual(list(probe.metrics(['miss'], {'expected'}).values()), [0, 0, 0])
        with self.assertRaises(ValueError):
            probe.metrics(['twice', 'twice'], {'twice'})

    def test_changed_pack_cannot_export_content(self):
        with patch.object(probe, 'load_pack', return_value=({}, {}, 'not-approved')):
            with self.assertRaisesRegex(ValueError, 'Refusing to export'):
                probe.fixture()

    def test_public_receipts_match_pinned_text_and_metrics(self):
        corpus = probe.fixture()
        path = Path(__file__).resolve().parents[1] / 'docs/judge/retrieval-receipts.json'
        receipt = json.loads(path.read_text())
        self.assertEqual(receipt['pack_sha256'], probe.PACK)
        self.assertEqual([run['case'] for run in receipt['runs']], list(probe.CASES))
        for run in receipt['runs']:
            question, expected = probe.CASES[run['case']]
            self.assertEqual((run['question'], run['expected']), (question, list(expected)))
            self.assertEqual(run['metrics'], probe.metrics([row['id'] for row in run['chunks']], expected))
            for chunk in run['chunks']:
                self.assertEqual(chunk['text'], corpus.records[chunk['id']]['text'])

    def test_reject_altered_exported_text_and_scores(self):
        corpus = probe.fixture()
        run = json.loads((Path(__file__).resolve().parents[1] / 'docs/judge/retrieval-receipts.json').read_text())['runs'][0]
        root = {'name': 'benchmark.retrieval.access', 'input': {'value': run['question']}, 'timestamps': {'started_at': 0},
                'contexts': [{'document_id': row['document'], 'chunk_id': row['id'], 'content': row['text']} for row in run['chunks']],
                'params': {'app': {'benchmark': {'ranking': run['chunks']}}}}
        trace = {'project_id': 'fixture', 'trace_id': run['trace_id'], 'spans': [root], 'evaluations': [
            {'name': name, 'score': score, 'status': 'processed'} for name, score in run['metrics'].items()]}
        args = (trace, corpus, 'access', 'fixture', run['trace_id'])
        self.assertEqual(probe.receipt(*args)['chunks'], run['chunks'])
        trace['evaluations'][0]['score'] = 0
        with self.assertRaisesRegex(ValueError, 'did not reproduce'):
            probe.receipt(*args)
        root['contexts'][0]['content'] = 'unapproved text'
        with self.assertRaisesRegex(ValueError, 'differs'):
            probe.receipt(*args)
