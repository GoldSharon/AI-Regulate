import logging
import os
import threading
import time
from uuid import uuid4

from assurance.score import evaluate

from . import store
from .corpus import Corpus, load_document
from .hybrid import run
from .provider import azure_client
from .retrieval import Retrieval
from .telemetry import configure, emit_scores, span


def assess(finding, live=None):
    with span('assurance.evaluate', kind='evaluation') as current:
        report = evaluate(finding, live=os.getenv('ASSURANCE_LIVE', '0') == '1' if live is None else live, profile='faithfulness')
        result = report['trust']
        current.set_attribute('app.trust.status', result['status'])
        for metric, value in report['components'].items():
            current.set_attribute('app.eval.' + metric + '.status', value['status'])
            if value['score'] is not None:
                current.set_attribute('app.eval.' + metric + '.score', value['score'])
        if result['score'] is not None:
            current.set_attribute('app.trust.score', result['score'])
        emit_scores(current, {**result, 'citation_valid': finding.get('verification', {}).get('citations_valid'),
                              'metrics': {name: item for name, item in report['components'].items()
                                          if name.startswith(('ragas.', 'deepeval.')) and item['status'] != 'not_applicable'}},
                    str(uuid4()), scope='finding')
        return {**result, 'components': report['components'], 'policy': report['policy_version'], 'gate': report['gate']}


def run_case(case, client, model, embedding):
    with span('compliance.investigate', kind='agent', **{'app.case.id': case['id'], 'app.document.id': case['document']}) as current:
        note = None
        steps, findings, inventory = [], [], []
        try:
            def reopen():
                manifest, index, digest = load_document(case['document'])
                if digest != case['fingerprint']:
                    raise ValueError('Pinned evidence changed')
                return Corpus(case['document'], manifest, index)
            corpus = reopen()
            retrieval = Retrieval(corpus, case['fingerprint'], client, embedding)
            remaining = 1 if os.getenv('ASSURANCE_LIVE', '0') == '1' else 0
            def budgeted_score(finding):
                nonlocal remaining
                permitted = remaining > 0
                remaining -= int(permitted)
                return assess(finding, live=permitted)
            findings, note = run(corpus, retrieval, client, model, reopen, budgeted_score, steps, inventory,
                                 lambda *state: store.checkpoint(case['id'], case['token'], *state))
            status = 'awaiting_review' if findings else 'needs_evidence'
        except Exception as error:
            status = 'failed'
            note = f'Investigation stopped ({type(error).__name__}). Check deployment access, model capabilities and evidence configuration.'
        current.set_attribute('app.outcome', status)
        current.set_attribute('app.findings', len(findings))
        return store.finish(case['id'], case['token'], findings, steps, note=note, status=status, inventory=inventory)


def heartbeat(case, stop):
    while not stop.wait(max(1, min(30, int(os.getenv('LEASE_SECONDS', '900')) // 3))):
        try:
            if not store.renew(case['id'], case['token']):
                break
        except Exception:
            logging.warning('Could not extend case lease')


def main():
    logging.basicConfig(level=logging.INFO)
    exporter = configure()
    store.initialize()
    if not os.getenv('AZURE_OPENAI_API_KEY', '').strip():
        logging.warning('No Azure key configured; cases remain queued. Recreate worker after configuring credentials.')
        while True:
            time.sleep(60)
    model = os.getenv('AZURE_OPENAI_CHAT_DEPLOYMENT', 'gpt-6.2-astra')
    embedding = os.getenv('AZURE_OPENAI_EMBEDDING_DEPLOYMENT', 'text-embedding-ada-002')
    try:
        with azure_client() as client:
            while True:
                case = store.claim()
                if case is None:
                    time.sleep(2)
                    continue
                stop = threading.Event()
                lease = threading.Thread(target=heartbeat, args=(case, stop), daemon=True)
                lease.start()
                try:
                    if not run_case(case, client, model, embedding):
                        logging.warning('Stale worker: discarded result')
                finally:
                    stop.set()
                    lease.join(5)
    finally:
        if exporter:
            exporter.shutdown()


if __name__ == '__main__':
    main()
