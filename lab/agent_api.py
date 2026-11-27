import logging
import os
from hashlib import sha256
from functools import partial
from typing import Annotated, Literal
from uuid import UUID, uuid4
from contextlib import asynccontextmanager
from threading import BoundedSemaphore

from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import assistants, discovery_quality, monitor, policy_quality, provider, store
from .telemetry import configure, emit_scores, span


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(store.initialize)
    await run_in_threadpool(assistants.archive_sources)
    exporter = configure('clausework-lab.agents')
    try:
        yield
    finally:
        if exporter:
            exporter.shutdown()


app = FastAPI(title='Clausework assistant desk', lifespan=lifespan, telemetry={'tracing': False})
slots = BoundedSemaphore(2)


class PriorTurn(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=1000)
    citation_ids: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(default_factory=list, max_length=4)


class Question(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=1000)
    context: list[PriorTurn] = Field(default_factory=list, max_length=3)


HistoryKey = Annotated[UUID | None, Header(alias='X-History-Key')]


def policy_stream(key):
    return sha256(key.bytes).hexdigest()


def execute(kind, stream, agent, *args):
    if not slots.acquire(blocking=False):
        raise HTTPException(429, 'Both agents are busy. Try again shortly.')
    try:
        run_id = str(uuid4())
        model = os.getenv('AZURE_OPENAI_CHAT_DEPLOYMENT', 'gpt-6.2-astra')
        metadata = {'run_id': run_id, 'model': model}
        store.agent_version(kind, stream, 'run_started', {**metadata, 'status': 'started'})
        try:
            with span('policy.answer' if kind == 'policy' else 'discovery.scan', kind='agent', **{'app.run.id': run_id}) as current, provider.azure_client() as client:
                context = current.get_span_context()
                if context.is_valid:
                    metadata['trace_id'] = format(context.trace_id, '032x')
                result = agent(*args, client, model)
                current.set_attribute('app.outcome', result['status'])
                with span(kind + '.evaluate', kind='evaluation') as evaluation:
                    result['quality'] = policy_quality.assess_answer(args[0], result) if kind == 'policy' else discovery_quality.assess(result)
                    emit_scores(evaluation, result['quality'], run_id, scope=kind)
        except Exception as error:
            logging.warning('Agent unavailable: %s', type(error).__name__)
            store.agent_version(kind, stream, 'run_failed', {**metadata, 'status': 'unavailable'})
            raise HTTPException(503, 'Agent or verified evidence unavailable; no result was generated.') from None
        store.agent_version(kind, stream, 'run_finished', {**result, **metadata})
        return {**result, 'trace_id': metadata.get('trace_id')}
    finally:
        slots.release()


@app.post('/api/agents/policy')
def policy(request: Question, response: Response, key: HistoryKey = None):
    key = key or uuid4()
    response.headers['X-History-Key'] = str(key)
    answer = partial(assistants.policy_answer, context=[turn.model_dump() for turn in request.context])
    return execute('policy', policy_stream(key), answer, request.question)


def sample_id(source):
    if source not in assistants.SAMPLES:
        raise HTTPException(422, 'Choose a listed sample database.')
    return source


@app.get('/api/agents/discovery/databases')
def sample_databases():
    return [{'id': key, 'name': name} for key, name in assistants.SAMPLES.items()]


@app.post('/api/agents/discovery')
def discovery(source: str = assistants.DEFAULT_SAMPLE):
    database = sample_id(source)
    return execute('discovery', database, partial(assistants.discover, database=database))


@app.get('/api/agents/discovery/summary')
def discovery_summary(response: Response):
    response.headers['Cache-Control'] = 'no-store'
    return store.discovery_summary(assistants.SAMPLES)


@app.get('/api/agents/sources/{document}/{digest}', response_class=PlainTextResponse)
def approved_source(document: str, digest: str):
    row = store.handbook_source(document, digest)
    if row:
        return PlainTextResponse(row['body'], headers={'X-Content-Type-Options':'nosniff'})
    raise HTTPException(404, 'Approved source version not found.')


@app.get('/api/agents/quality')
def quality_dashboard():
    return {**store.policy_metrics(), 'export_configured': {
        'Langfuse': bool(os.getenv('LANGFUSE_BASE_URL') and os.getenv('LANGFUSE_PUBLIC_KEY') and os.getenv('LANGFUSE_SECRET_KEY')),
        'LangWatch': bool(os.getenv('LANGWATCH_OTLP_ENDPOINT') and os.getenv('LANGWATCH_API_KEY'))}}


@app.get('/api/agents/monitor')
def regulator_updates():
    return monitor.snapshot()


class Website(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1,max_length=100)
    url: str = Field(min_length=8,max_length=2048)
    automatic: bool
    interval_minutes: int = Field(ge=5,le=10080)


@app.post('/api/agents/websites')
def register_website(request: Website):
    try:
        return monitor.add_site(request.name,request.url,request.automatic,request.interval_minutes)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None


@app.post('/api/agents/websites/{source}/fetch')
def fetch_website(source: str):
    try:
        return monitor.poll(source)
    except LookupError:
        raise HTTPException(404,'Website not found.') from None


def history_target(kind, source, key):
    if kind == 'policy':
        if key is None:
            raise HTTPException(403, 'A private history key is required.')
        return policy_stream(key)
    if kind == 'feed':
        with store.connect() as conn:
            if not conn.execute('SELECT 1 FROM clausework_lab.websites WHERE source=%s',(source,)).fetchone():
                raise HTTPException(422,'Choose a monitored feed.')
    return source if kind == 'feed' else sample_id(source or assistants.DEFAULT_SAMPLE)


@app.get('/api/agents/{kind}/versions')
def agent_versions(kind: Literal['policy','discovery','feed'], key: HistoryKey = None, source: str = '', before: int | None = None):
    return store.versions(kind, history_target(kind, source, key), before)


@app.get('/api/agents/{kind}/versions/{number}')
def agent_snapshot(kind: Literal['policy','discovery','feed'], number: int, key: HistoryKey = None, source: str = ''):
    record = store.version(kind, history_target(kind, source, key), number)
    if not record:
        raise HTTPException(404, 'Version not found.')
    return record
