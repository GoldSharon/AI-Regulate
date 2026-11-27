import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
from openai import OpenAI

from lab.corpus import Corpus, load_pack
from lab.investigator import Denied, investigate, resolve
from lab.retrieval import Retrieval, vector_literal
from lab.worker import assess


def snapshot(document='DEMO-VA-02'):
    manifest, index, digest = load_pack()
    return Corpus(document, manifest, index), digest


def draft(corpus):
    keys = [corpus.focal[0], 'P-17', 'C-17']
    return {'answer': 'The amended 24-hour removal deadline is tighter than the weekly IAM run.',
            'deadline': 'Within 24 hours of vendor termination', 'actor': 'Alder Quay Service Cooperative',
            'action': 'Introduce a termination-triggered IAM removal and verify completion within 24 hours.',
            'owner': 'Identity Operations', 'severity': 'high', 'kind': 'gap',
            'citations': [{'id': key, 'quote': corpus.records[key]['text']} for key in keys]}


class RuntimeTests(unittest.TestCase):
    def test_corpus_visibility(self):
        corpus, _ = snapshot('DEMO-VA-01')
        self.assertNotIn('DEMO-VA-02 §2.1', corpus.records)
        self.assertNotIn('DEMO-P24 §1', corpus.records)
        self.assertNotIn('main.customer_contacts', corpus.records)

    def test_authority_is_in_opened_evidence_not_a_search_hit(self):
        corpus, _ = snapshot()
        proposal = draft(corpus)
        with self.assertRaises(Denied):
            resolve(proposal, corpus, set(corpus.focal))
        proposal['citations'][0]['quote'] = 'This text was not in the circular.'
        with self.assertRaises(Denied):
            resolve(proposal, corpus, set(corpus.records))
        proposal = draft(corpus)
        proposal['owner'] = 'Unassigned'
        with self.assertRaises(Denied):
            resolve(proposal, corpus, set(corpus.records))

    def test_challenge_changes_next_action(self):
        corpus, _ = snapshot()
        proposal = draft(corpus)
        requests = [('read', {'ids': [row['id'] for row in proposal['citations']]}), ('propose', proposal)]
        def decide(history):
            if requests:
                name, args = requests.pop(0)
            elif 'Judge requested evidence' in history[-1]['output']:
                name, args = 'ask_officer', {'question': 'Is there a termination-triggered IAM control?'}
            else:
                name, args = 'finish', {}
            return [], 'mock', name, args
        disputed = lambda *args: {'decision': 'unverifiable', 'reason': 'Missing supplemental control evidence.'}
        result, steps, note = investigate(corpus, None, decide, disputed, assess)
        self.assertFalse(result)
        self.assertEqual(steps[-1]['tool'], 'ask_officer')
        self.assertIn('IAM', note)

    def test_supported_is_only_a_draft_and_unknown_score_is_not_zero(self):
        corpus, _ = snapshot()
        proposal = draft(corpus)
        requests = iter([('read', {'ids': [row['id'] for row in proposal['citations']]}), ('propose', proposal), ('finish', {})])
        decisions = lambda history: ([], 'mock', *next(requests))
        with unittest.mock.patch.dict(os.environ, {'ASSURANCE_LIVE': '0'}):
            findings, steps, note = investigate(corpus, None, decisions, lambda *args: {'decision': 'supported', 'reason': 'Matches source'}, assess)
        self.assertIsNone(note)
        self.assertEqual(len(findings), 1)
        self.assertIsNone(findings[0]['trust']['score'])
        self.assertEqual(findings[0]['contexts'][0], corpus.records[corpus.focal[0]]['text'])
        self.assertTrue(steps[-1]['outcome'].endswith('no tasks dispatched'))

    def test_ada_sdk_uses_deployment_name_and_no_dimensions_argument(self):
        corpus, digest = snapshot()
        def handle(request):
            self.assertEqual(request.url.path, '/openai/v1/embeddings')
            body = json.loads(request.content)
            self.assertEqual(body['model'], 'my-ada-002')
            self.assertNotIn('dimensions', body)
            return httpx.Response(200, json={'object': 'list', 'model': 'my-ada-002', 'usage': {'prompt_tokens': 1, 'total_tokens': 1},
                'data': [{'object': 'embedding', 'index': 0, 'embedding': [1.0] + [0.0] * 1535}]})
        with OpenAI(api_key='test', base_url='https://example.invalid/openai/v1', http_client=httpx.Client(transport=httpx.MockTransport(handle))) as client:
            self.assertEqual(len(Retrieval(corpus, digest, client, 'my-ada-002').embed(['vendor access'])[0].split(',')), 1536)
        with self.assertRaises(ValueError):
            vector_literal([0.0] * 256)

    @unittest.skipUnless(os.getenv('LAB_TEST_DATABASE_URL'), 'requires an isolated, disposable pgvector database')
    def test_postgres_graph_and_semantic_search(self):
        corpus, digest = snapshot()
        client = Mock(base_url='https://example.invalid/openai/v1/')
        def fake_embeddings(*, model, input):
            return SimpleNamespace(data=[SimpleNamespace(index=index, embedding=[1.0] + [0.0] * 1535) for index in range(len(input))])
        client.embeddings.create.side_effect = fake_embeddings
        with unittest.mock.patch.dict(os.environ, {'DATABASE_URL': os.environ['LAB_TEST_DATABASE_URL']}):
            retrieval = Retrieval(corpus, digest, client, 'mock-ada')
            self.assertIn('P-17', [row['id'] for row in retrieval.search('supplier IAM')])
            self.assertIn('owner:Identity Operations', [row['target'] for row in retrieval.neighbors('C-17')])


if __name__ == '__main__':
    unittest.main()
