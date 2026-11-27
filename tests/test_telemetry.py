import os
import json
import base64
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest


class TelemetryTests(unittest.TestCase):
    def test_one_trace_id_for_both_collectors_and_only_measured_scores(self):
        records = []
        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                raw = self.rfile.read(int(self.headers['Content-Length']))
                data = json.loads(raw) if self.path.endswith('/scores') else ExportTraceServiceRequest.FromString(raw)
                if self.path == '/api/public/otel/v1/traces' and self.headers.get('x-langfuse-ingestion-version') != '4':
                    self.send_error(400); return
                records.append((self.path, self.headers.get('Authorization'), self.headers.get('X-Auth-Token'), data))
                self.send_response(200); self.end_headers()

            def log_message(self, *args):
                pass
        with HTTPServer(('127.0.0.1',0), Receiver) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            host = f'http://127.0.0.1:{server.server_port}'
            try:
                subprocess.run([sys.executable,'-c', 'from lab.telemetry import configure,span,emit_scores\nprovider=configure()\n'
                    'with span("policy.answer") as current: emit_scores(current,{"status":"incomplete","score":None,"citation_valid":True,"metrics":{"ragas.faithfulness":{"score":0.0},"deepeval.answer_relevancy":{"score":None}}},"run")\nprovider.shutdown()'],
                    env={**os.environ, 'LANGFUSE_BASE_URL':host,'LANGFUSE_PUBLIC_KEY':'public-test','LANGFUSE_SECRET_KEY':'secret-test',
                         'LANGWATCH_OTLP_ENDPOINT':host+'/api/otel/v1/traces','LANGWATCH_API_KEY':'watch-test'}, check=True,timeout=20)
            finally:
                server.shutdown(); thread.join(2)
        traces = []
        scores = []
        for path, auth, token, data in records:
            if path.startswith('/api/public/'):
                self.assertEqual(auth, 'Basic '+base64.b64encode(b'public-test:secret-test').decode())
                self.assertIsNone(token)
            else:
                self.assertEqual(token, 'watch-test')
                self.assertIsNone(auth)
            if path.endswith('/scores'):
                scores.append(data)
            else:
                traces.append(data.resource_spans[0].scope_spans[0].spans[0])
        self.assertEqual(len(traces), 2)
        self.assertEqual({row['name'] for row in scores}, {'policy.citation_verified','ragas.faithfulness'})
        self.assertEqual(len({span.trace_id.hex() for span in traces} | {row['traceId'] for row in scores}), 1)
        self.assertEqual({row['observationId'] for row in scores}, {traces[0].span_id.hex()})
        events = [json.loads(event.attributes[0].value.string_value) for event in traces[0].events]
        self.assertEqual(next(event for event in events if event['name']=='deepeval.answer_relevancy')['status'], 'skipped')

    def test_otlp_ingest_path_auth_and_numeric_attributes(self):
        received = []

        class Collector(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = ExportTraceServiceRequest.FromString(self.rfile.read(int(self.headers['Content-Length'])))
                received.append((self.path, self.headers.get('X-Auth-Token'), payload))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        with HTTPServer(('127.0.0.1', 0), Collector) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                env = {**{key:value for key,value in os.environ.items() if not key.startswith('LANGFUSE_')},
                       'LANGWATCH_OTLP_ENDPOINT': f'http://127.0.0.1:{server.server_port}/api/otel/v1/traces',
                       'LANGWATCH_API_KEY': 'local-fake-token', 'NO_PROXY': '127.0.0.1'}
                subprocess.run([sys.executable, '-c', 'from lab.telemetry import configure, span\nprovider=configure()\n'
                                'with span("assurance.evaluate", **{"app.trust.score":0.75}): pass\nprovider.shutdown()'],
                               env=env, timeout=15, check=True)
            finally:
                server.shutdown()
                thread.join(2)
        path, token, payload = received[0]
        self.assertEqual(path, '/api/otel/v1/traces')
        self.assertEqual(token, 'local-fake-token')
        item = payload.resource_spans[0].scope_spans[0].spans[0]
        self.assertEqual(item.name, 'assurance.evaluate')
        self.assertEqual({prop.key: prop.value.double_value for prop in item.attributes}, {'app.trust.score': 0.75})

    def test_desk_tool_and_evaluation_spans_are_nested_and_redacted(self):
        from unittest.mock import patch
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
        from lab import agent_api, assistants, telemetry
        from contextlib import nullcontext

        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        def simulated_scan(client, model):
            return assistants.discover(client, model, lambda *args: ([], 'test', 'private-tool-input', {}))
        with patch.object(trace, 'get_tracer', return_value=provider.get_tracer('test')), patch.object(telemetry, '_langfuse', return_value=None), \
                patch.object(agent_api.provider, 'azure_client', return_value=nullcontext()), patch.object(agent_api.store, 'agent_version'):
            result = agent_api.execute('discovery', 'sample', simulated_scan)
        spans = exporter.get_finished_spans()
        root, = [item for item in spans if item.parent is None]
        self.assertEqual(result['trace_id'], format(root.context.trace_id, '032x'))
        self.assertEqual(root.name, 'discovery.scan')
        self.assertEqual({item.name for item in spans if item.parent and item.parent.span_id == root.context.span_id},
                         {'agent.tool.unknown', 'discovery.evaluate'})
        evaluation, = [item for item in spans if item.name == 'discovery.evaluate']
        events = [json.loads(event.attributes['json_encoded_event']) for event in evaluation.events]
        self.assertEqual({event['name'] for event in events}, {'discovery.field_precision', 'discovery.field_recall', 'discovery.advisory'})
        self.assertTrue(all(event['status'] == 'skipped' and 'score' not in event for event in events))
        serialized = ''.join(item.to_json() for item in spans)
        for private in ('private-tool-input', 'customer_contacts', 'contact_email'):
            self.assertNotIn(private, serialized)
