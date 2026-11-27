"""Binary field-detection benchmark for the two named demo schemas only."""


LABELS = {
    'DEMO-DB-01': {
        'customer_contacts': {'customer_ref': True, 'contact_email': True, 'contact_phone': True},
        'service_catalog': {'service_code': False, 'retention_days': False, 'is_enabled': False},
    },
    'DEMO-DB-02': {
        'claimants': {'claimant_ref': True, 'contact_email': True, 'mobile_number': True},
        'claim_queue': {'claimant_ref': True, 'queue_status': False, 'retention_days': False},
    },
}
FLAGGED = {'contact', 'personal_identifier', 'possibly_personal'}


def assess(result):
    expected = {(table, column): sensitive for table, columns in LABELS.get(result.get('database'), {}).items()
                for column, sensitive in columns.items()}
    fields = result['fields']
    observed = {(row['table'], row['column']): row['category'] for row in fields}
    precision = recall = None
    if (result['status'] == 'complete' and expected and observed.keys() == expected.keys()
            and len(observed) == len(fields)):
        flagged = {key for key, category in observed.items() if category in FLAGGED}
        positive = {key for key, sensitive in expected.items() if sensitive}
        hits = len(flagged & positive)
        precision = hits / len(flagged) if flagged else None
        recall = hits / len(positive) if positive else None
    score = min(precision, recall) if None not in (precision, recall) else None
    return {'status': 'measured' if score is not None else 'incomplete', 'score': score,
            'policy': 'demo-sensitive-field-detection-v1', 'metrics': {
                'discovery.field_precision': {'score': precision}, 'discovery.field_recall': {'score': recall}}}
