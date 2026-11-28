import base64
import json
import logging
import os
from contextlib import contextmanager
from uuid import NAMESPACE_URL, uuid5
from urllib.parse import urlsplit

import httpx

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def _safe_url(value, path):
    url = urlsplit(value)
    local = url.hostname in {'127.0.0.1', 'localhost', 'host.docker.internal', '::1'}
    if path == '/api/otel/v1/traces' and url.netloc == 'k3d-langwatch-serverlb:30560':
        local = True
    return (url.hostname and not url.username and not url.password and not url.query and not url.fragment
            and url.path.rstrip('/') == path and (url.scheme == 'https' or (local and url.scheme == 'http')))


def _langfuse():
    host, public, secret = (os.getenv(name, '').strip() for name in ('LANGFUSE_BASE_URL','LANGFUSE_PUBLIC_KEY','LANGFUSE_SECRET_KEY'))
    if not any((host, public, secret)):
        return None
    if not (_safe_url(host, '') and public and secret):
        raise ValueError('Configure Langfuse base URL and both project API keys (not a user password).')
    return host.rstrip('/'), public, secret


def configure(service='clausework-lab.worker'):
    endpoint = os.getenv('LANGWATCH_OTLP_ENDPOINT', '').strip()
    token = os.getenv('LANGWATCH_API_KEY', '').strip()
    fuse = _langfuse()
    if not endpoint and not token and not fuse:
        return None
    provider = TracerProvider(resource=Resource.create({'service.name': service}))
    if endpoint or token:
        if not token or not _safe_url(endpoint, '/api/otel/v1/traces'):
            raise ValueError('Configure a LangWatch traces URL (HTTPS or local port-forward) and project API key.')
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, headers={'X-Auth-Token': token}, timeout=5)))
    if fuse:
        host, public, secret = fuse
        auth = base64.b64encode(f'{public}:{secret}'.encode()).decode()
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=host+'/api/public/otel/v1/traces',
            headers={'Authorization': 'Basic '+auth, 'x-langfuse-ingestion-version': '4'}, timeout=5)))
    trace.set_tracer_provider(provider)
    return provider


def emit_scores(current, quality, run_id, scope='policy'):
    current.set_attribute('app.quality.status', quality['status'])
    scores = {key: item['score'] for key, item in quality['metrics'].items()}
    scores[scope+'.advisory'] = quality['score']
    if quality.get('citation_valid') is not None:
        scores[scope+'.citation_verified'] = float(quality['citation_valid'])
    emit_metrics(current, scores, run_id)


def emit_metrics(current, scores, run_id):
    context = current.get_span_context()
    if not context.is_valid:
        return
    trace_id = format(context.trace_id, '032x')
    fuse = _langfuse()
    for name, value in scores.items():
        identifier = str(uuid5(NAMESPACE_URL, run_id+':'+name))
        event = {'evaluation_id': identifier, 'span_id': format(context.span_id, '016x'), 'name': name,
                 'status': 'processed' if value is not None else 'skipped'}
        if value is not None:
            event['score'] = value
            current.set_attribute('app.eval.'+name+'.score', value)
        current.add_event('langwatch.evaluation.custom', {'json_encoded_event': json.dumps(event)})
        if fuse and value is not None:
            try:
                with httpx.Client(timeout=3, follow_redirects=False, trust_env=False) as client:
                    client.post(fuse[0]+'/api/public/scores', auth=(fuse[1],fuse[2]), json={
                        'id': identifier, 'traceId': trace_id, 'observationId': event['span_id'],
                        'name': name, 'value': value, 'dataType': 'NUMERIC'}).raise_for_status()
            except httpx.HTTPError as error:
                logging.warning('Langfuse score delivery not confirmed: %s', type(error).__name__)


@contextmanager
def span(name, *, kind=None, **attributes):
    if kind:
        attributes['langwatch.span.type'] = kind
        attributes['langfuse.observation.type'] = {'llm': 'generation', 'evaluation': 'evaluator', 'rag': 'retriever'}.get(kind, kind)
    with trace.get_tracer('clausework.lab').start_as_current_span(
            name, attributes=attributes, record_exception=False, set_status_on_exception=False) as current:
        try:
            yield current
        except Exception:
            current.set_status(trace.StatusCode.ERROR)
            raise
