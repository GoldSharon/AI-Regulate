import os
from pathlib import Path

from assurance.score import evaluate
from .assistants import policies


METRICS = ('ragas.faithfulness', 'deepeval.answer_relevancy')


def assess_answer(question, result):
    if result['status'] != 'grounded':
        return {'score': None, 'status': 'not_applicable', 'metrics': {}, 'citation_valid': None}
    approved = policies()
    citations = result['citations']
    valid = bool(citations) and all(approved.get(item['id']) == item for item in citations) and result['answer'] == citations[0]['quote']
    if not valid:
        raise ValueError('Policy answer does not match the approved source.')
    live = os.getenv('POLICY_EVAL_LIVE', '1' if Path('/opt/judges/bin/python').is_file() else '0') == '1'
    report = evaluate({'question': question, 'answer': result['answer'], 'contexts': [item['quote'] for item in citations],
                       'verification': {'citations_valid': True}}, live=live)
    return {'score': report['trust']['score'], 'status': report['trust']['status'], 'citation_valid': True,
            'policy': report['policy_version'], 'metrics': {key: report['components'][key] for key in METRICS}}
