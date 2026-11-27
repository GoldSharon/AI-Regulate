import json
import os
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI

from lab.corpus import Corpus, load_pack
from lab.investigator import investigate, live_roles
from lab.provider import azure_client
from lab.worker import assess


class ProviderTests(unittest.TestCase):
    def test_misconfigured_endpoint_never_defaults_to_public(self):
        for endpoint in ('', 'https://api.openai.com/openai/v1', 'https://notazure.invalid/openai/v1'):
            with patch.dict(os.environ, {'AZURE_OPENAI_BASE_URL': endpoint, 'AZURE_OPENAI_API_KEY': 'fake'}), self.assertRaises(ValueError):
                azure_client()

    def test_real_responses_sdk_routes_both_roles_to_exact_deployment(self):
        manifest, index, _ = load_pack()
        corpus = Corpus('DEMO-VA-02', manifest, index)
        ids = [*corpus.focal, 'C-17', 'P-17']
        draft = {'kind': 'gap', 'severity': 'high', 'owner': 'Identity Operations', 'actor': 'Cooperative',
                 'deadline': '24 hours from termination', 'answer': 'Weekly removal can miss the 24-hour deadline.',
                 'action': 'Trigger removal when a contract ends.',
                 'citations': [{'id': key, 'quote': corpus.records[key]['text']} for key in ids]}
        script = iter([('read', {'ids': ids}), ('propose', draft), ('verdict', {'decision': 'supported', 'reason': 'Timing mismatch.'}), ('finish', {})])
        roles = []

        def transport(request):
            name, args = next(script)
            body = json.loads(request.content)
            self.assertEqual(body['model'], 'astra-6.2')
            self.assertEqual(request.url.path, '/openai/v1/responses')
            self.assertFalse(body['store'])
            self.assertFalse(body['parallel_tool_calls'])
            if name == 'verdict':
                self.assertEqual(len(body['input']), 1)
                self.assertEqual([item['name'] for item in body['tools']], ['verdict'])
            elif name != 'read':
                self.assertEqual(body['input'][-1]['type'], 'function_call_output')
            roles.append(name)
            return httpx.Response(200, json={'id': 'resp_test', 'object': 'response', 'status': 'completed', 'usage': None,
                'output': [{'id': 'fc_' + name, 'type': 'function_call', 'name': name, 'call_id': 'call_' + name,
                            'arguments': json.dumps(args)}]})

        with patch.dict(os.environ, {'ASSURANCE_LIVE': '0'}), OpenAI(api_key='fake', base_url='https://tenant.invalid/openai/v1',
                http_client=httpx.Client(transport=httpx.MockTransport(transport))) as client:
            findings, _, note = investigate(corpus, None, *live_roles(client, 'astra-6.2'), assess)
        self.assertEqual(roles, ['read', 'propose', 'verdict', 'finish'])
        self.assertEqual(findings[0]['verification']['judge'], 'supported')
        self.assertIsNone(note)
