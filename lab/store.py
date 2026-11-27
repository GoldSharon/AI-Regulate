import os
from contextlib import closing, contextmanager, nullcontext
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


SCHEMA = Path(__file__).with_name('schema.sql')
ATTESTATION = 'Evidence checked:'
FINDING_FIELDS = ('answer', 'actor', 'deadline', 'severity', 'owner', 'action', 'kind',
                  'citations', 'verification', 'trust', 'question', 'contexts')


class ReviewConflict(ValueError):
    pass


@contextmanager
def connect():
    with closing(psycopg.connect(os.environ['DATABASE_URL'], row_factory=dict_row)) as conn, conn:
        yield conn


def initialize():
    with connect() as conn:
        conn.execute('SELECT pg_advisory_xact_lock(6249813107351)')
        conn.execute(SCHEMA.read_text(encoding='utf-8'))


def versions(kind, stream, before=None):
    with connect() as conn:
        return conn.execute('''SELECT version,event,actor,recorded_at FROM clausework_lab.versions
            WHERE kind=%s AND stream=%s AND (%s::bigint IS NULL OR version<%s)
            ORDER BY version DESC LIMIT 50''', (kind, str(stream), before, before)).fetchall()


def version(kind, stream, number):
    with connect() as conn:
        return conn.execute('''SELECT version,event,actor,recorded_at,snapshot FROM clausework_lab.versions
            WHERE kind=%s AND stream=%s AND version=%s''', (kind, str(stream), number)).fetchone()


def agent_version(kind, stream, event_name, data):
    with connect() as conn:
        conn.execute('SELECT clausework_lab.save_version(%s,%s,%s,%s,%s)',
                     (kind, stream, event_name, kind, Jsonb(_redact(data, _secrets()))))


def discovery_summary(streams):
    with connect() as conn:
        latest = conn.execute('''SELECT stream AS database, version, (SELECT count(*) FROM jsonb_array_elements(snapshot->'fields') AS field
                WHERE field->>'category' IN ('contact', 'personal_identifier', 'possibly_personal')) AS sensitive_fields
            FROM clausework_lab.versions WHERE kind='discovery' AND stream=ANY(%s) AND event='run_finished'
            AND snapshot->>'status'='complete' AND jsonb_typeof(snapshot->'fields')='array'
            ORDER BY recorded_at DESC, stream, version DESC LIMIT 1''', (list(streams),)).fetchone()
    return latest or {'database': None, 'version': None, 'sensitive_fields': None}


def policy_metrics():
    with connect() as conn:
        return conn.execute('''SELECT count(*) FILTER (WHERE event='run_finished') AS answers,
            count(*) FILTER (WHERE event='run_failed') AS failed,
            count(*) FILTER (WHERE snapshot->>'status'='grounded') AS grounded,
            count(*) FILTER (WHERE snapshot#>>'{quality,citation_valid}'='true') AS verified,
            count(snapshot#>>'{quality,score}') AS scored,
            avg((snapshot#>>'{quality,score}')::float) AS mean_score,
            avg((snapshot#>>'{quality,metrics,ragas.faithfulness,score}')::float) AS faithfulness,
            count(snapshot#>>'{quality,metrics,ragas.faithfulness,score}') AS faithfulness_n,
            avg((snapshot#>>'{quality,metrics,deepeval.answer_relevancy,score}')::float) AS relevancy,
            count(snapshot#>>'{quality,metrics,deepeval.answer_relevancy,score}') AS relevancy_n
            FROM clausework_lab.versions WHERE kind='policy' AND event IN ('run_finished','run_failed')''').fetchone()


def save_handbook_sources(documents):
    with connect() as conn, conn.cursor() as cursor:
        cursor.executemany('INSERT INTO clausework_lab.policy_sources(document,digest,body) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING', documents)


def handbook_source(document, digest):
    with connect() as conn:
        return conn.execute('SELECT body FROM clausework_lab.policy_sources WHERE document=%s AND digest=%s', (document,digest)).fetchone()


def event(document, fingerprint):
    with connect() as conn:
        return conn.execute('''INSERT INTO clausework_lab.cases (document, fingerprint) VALUES (%s, %s)
            ON CONFLICT (document, fingerprint) DO UPDATE SET document = EXCLUDED.document
            RETURNING id::text, status''', (document, fingerprint)).fetchone()


def _lease_seconds():
    seconds = int(os.getenv('LEASE_SECONDS', '900'))
    if seconds < 1:
        raise ValueError('LEASE_SECONDS must be positive.')
    return seconds


def claim():
    with connect() as conn:
        return conn.execute('''WITH candidate AS (
                SELECT id FROM clausework_lab.cases WHERE status = 'queued'
                    OR (status = 'processing' AND lease_until <= clock_timestamp())
                ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED)
            UPDATE clausework_lab.cases AS work SET status = 'processing', lease_token = gen_random_uuid(),
                steps = '[]', inventory = '[]', work_drafts = '[]',
                lease_until = clock_timestamp() + make_interval(secs => %s), updated_at = clock_timestamp()
            FROM candidate WHERE work.id = candidate.id
            RETURNING work.id::text, document, fingerprint, lease_token::text AS token''', (_lease_seconds(),)).fetchone()


def _lock_claim(conn, case_id, token):
    return conn.execute('''SELECT id FROM clausework_lab.cases WHERE id = %s AND status = 'processing'
        AND lease_token::text = %s FOR UPDATE''', (case_id, str(token))).fetchone() is not None


def renew(case_id, token):
    """Extend only the current live lease; a lost heartbeat cannot resurrect a claim."""
    with connect() as conn:
        if not _lock_claim(conn, case_id, token):
            return False
        return conn.execute('''UPDATE clausework_lab.cases
            SET lease_until = GREATEST(lease_until, clock_timestamp() + make_interval(secs => %s)),
                updated_at = clock_timestamp()
            WHERE id = %s AND lease_until > clock_timestamp()''', (_lease_seconds(), case_id)).rowcount == 1


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _actionable(payload):
    placeholders = {'', '-', '—', 'n/a', 'none', 'tbd', 'unknown', 'unassigned', 'not applicable', 'not specified',
                    'no action', 'no action needed', 'no action required'}
    return payload['kind'] == 'gap' and all(_text(value) and value.strip().lower().rstrip('.') not in placeholders
                                            for value in (payload.get('owner'), payload.get('action')))


def _verified(payload):
    check = payload.get('verification')
    citations = payload.get('citations')
    return (isinstance(check, dict) and check.get('citations_valid') is True
            and isinstance(check.get('judge'), str) and check['judge'].strip().lower() in {'supported', 'pass', 'passed'}
            and isinstance(citations, list) and bool(citations)
            and all(isinstance(item, dict) and all(_text(item.get(key)) for key in ('id', 'document', 'locator', 'quote'))
                    for item in citations))


def _redact(value, secrets):
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, '[redacted]')
    elif isinstance(value, list):
        return [_redact(item, secrets) for item in value]
    elif isinstance(value, dict):
        return {_redact(key, secrets): _redact(item, secrets) for key, item in value.items()}
    return value


def _secrets():
    return sorted({value for key, value in os.environ.items() if value and (
        key in {'OFFICER_KEY', 'DATABASE_URL'} or key.endswith(('_API_KEY', '_PASSWORD', '_TOKEN')))}, key=len, reverse=True)


def _trace(steps, secrets):
    trace = [{key: _redact(step[key], secrets) for key in ('tool', 'outcome')} for step in steps]
    if not all(isinstance(value, str) for step in trace for value in step.values()):
        raise ValueError('Trace steps must contain tool and outcome summaries, not raw tool data.')
    return trace


def checkpoint(case_id, token, inventory, steps, drafts):
    secrets = _secrets()
    safe_drafts = [{key: value for key, value in item.items() if key in (*FINDING_FIELDS, 'duty_id')} for item in drafts]
    with connect() as conn:
        saved = conn.execute('''UPDATE clausework_lab.cases SET inventory=%s, steps=%s, work_drafts=%s, updated_at=clock_timestamp()
            WHERE id=%s AND status='processing' AND lease_token::text=%s AND lease_until>clock_timestamp()''',
            (Jsonb(_redact(inventory, secrets)), Jsonb(_trace(steps, secrets)), Jsonb(_redact(safe_drafts, secrets)), case_id, str(token)))
        if not saved.rowcount:
            raise ReviewConflict('Investigation lease lost.')


def finish(case_id, token, findings, steps, note=None, status='awaiting_review', inventory=None):
    """Commit the entire handoff, returning False for an expired or replaced lease."""
    if status not in {'awaiting_review', 'failed', 'needs_evidence'}:
        raise ValueError('Unsupported worker outcome.')
    if status == 'awaiting_review' and not findings:
        status = 'needs_evidence'
        note = note or 'No findings were submitted for review.'
    secrets = _secrets()
    trace = _trace(steps, secrets)
    with connect() as conn:
        if not _lock_claim(conn, case_id, token):
            return False
        saved = conn.execute('''UPDATE clausework_lab.cases SET status = %s, steps = %s, note = %s, inventory = %s,
                lease_token = NULL, lease_until = NULL, work_drafts = '[]', updated_at = clock_timestamp()
            WHERE id = %s AND lease_until > clock_timestamp()
            RETURNING id''', (status, Jsonb(trace), _redact(note, secrets), Jsonb(_redact(inventory or [], secrets)), case_id)).fetchone()
        if not saved:
            return False
        if status == 'awaiting_review':
            for ordinal, finding in enumerate(findings):
                payload = _redact({key: finding[key] for key in FINDING_FIELDS}, secrets)
                if 'duty_id' in finding:
                    payload['duty_id'] = finding['duty_id']
                if payload['severity'] not in {'high','medium','low','informational'}:
                    raise ValueError('Every finding requires a supported severity.')
                if payload['kind'] not in {'gap', 'covered', 'changed'} or not _text(payload['answer']):
                    raise ValueError('A finding requires an interpretation and a recognized kind.')
                conn.execute('''INSERT INTO clausework_lab.findings (case_id, ordinal, payload, baseline_verified)
                    VALUES (%s, %s, %s, %s)''', (case_id, ordinal, Jsonb(payload), _verified(payload)))
        return True


def cases():
    with connect() as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        rows = conn.execute('''SELECT id::text, document, uploads.title, uploads.manifest#>>'{artifacts,0,reporting_unit}' AS reporting_unit,
            (%s AND EXISTS (SELECT 1 FROM clausework_lab.upload_mail mail WHERE mail.case_id=cases.id AND mail.purpose='review' AND mail.status='accepted')) AS email_review_available,
            split_part(uploads.manifest#>>'{artifacts,0,origin}', '/', 3) AS source_host, cases.fingerprint, status, steps, inventory, note, created_at, updated_at
            FROM clausework_lab.cases LEFT JOIN clausework_lab.uploads USING(document) ORDER BY created_at DESC, id''', (os.getenv('DEMO_REVIEW_REPLIES')=='1',)).fetchall()
        by_case = {row['id']: dict(row, findings=[], history=[]) for row in rows}
        by_finding = {}
        for row in conn.execute('''SELECT id::text, case_id::text, payload, revision, status, requires_attestation
                FROM clausework_lab.findings ORDER BY case_id, ordinal'''):
            finding = {**row.pop('payload'), **row, 'history': []}
            by_case[row['case_id']]['findings'].append(finding)
            by_finding[row['id']] = finding
        for entry in conn.execute('''SELECT id, finding_id::text, revision, actor, decision, note, before, after,
                created_at FROM clausework_lab.history ORDER BY id'''):
            finding = by_finding[entry['finding_id']]
            finding['history'].append(entry)
            by_case[finding['case_id']]['history'].append(entry)
        return list(by_case.values())


def tasks():
    with connect() as conn:
        return conn.execute('''SELECT task.id::text, finding_id::text, case_id::text, owner, action,
                task.status, created_at FROM clausework_lab.tasks AS task
            JOIN clausework_lab.findings AS finding ON finding.id = task.finding_id
            ORDER BY created_at, task.id''').fetchall()


def review(finding_id, actor, decision, revision, note, answer=None, action=None, severity=None, *, connection=None):
    if decision not in {'approve', 'edit', 'reject'} or not _text(actor) or not _text(note):
        raise ValueError('A decision, officer identity and nonblank review note are required.')
    secrets = _secrets()
    note = _redact(note.rstrip(), secrets)
    if severity is not None and severity not in {'high','medium','low','informational'}:
        raise ValueError('Choose a supported severity.')
    supplied = {key: _redact(value.strip(), secrets) for key, value in {'answer': answer, 'action': action, 'severity': severity}.items()
                if isinstance(value, str)}
    if not all(supplied.values()):
        raise ValueError('Do not submit empty answer or action fields.')
    with (nullcontext(connection) if connection is not None else connect()) as conn:
        case = conn.execute('''SELECT work.id FROM clausework_lab.cases AS work
            JOIN clausework_lab.findings AS finding ON finding.case_id = work.id
            WHERE finding.id = %s FOR UPDATE OF work''', (finding_id,)).fetchone()
        if not case:
            raise LookupError('Finding not found.')
        draft = conn.execute('SELECT * FROM clausework_lab.findings WHERE id = %s FOR UPDATE', (finding_id,)).fetchone()
        if revision != draft['revision'] or draft['status'] != 'awaiting_review':
            raise ReviewConflict('Finding already decided or revision is stale. Refresh before reviewing.')
        payload = draft['payload']
        changes = {key: value for key, value in supplied.items() if value != payload.get(key)}
        edited = draft['requires_attestation']
        status = draft['status']
        before = {key: payload[key] for key in ('answer', 'action', 'severity', 'verification', 'trust')}
        if decision == 'edit':
            if not changes:
                raise ValueError('Change the answer, action or severity before saving an edit.')
            payload.update(changes)
            payload['verification'] = {'citations_valid': isinstance(payload['verification'], dict)
                                       and payload['verification'].get('citations_valid') is True,
                                       'judge': 'invalidated_by_edit'}
            payload['trust'] = {'status': 'invalidated_by_edit'}
            edited = True
        elif changes:
            raise ValueError('Save material changes as an edit before making a decision.')
        elif decision == 'reject':
            status = 'rejected'
            edited = False
        else:
            if not draft['baseline_verified']:
                raise ValueError('Failed or missing evidence verification cannot be overridden; obtain verified evidence.')
            if edited and not (note.startswith(ATTESTATION) and _text(note[len(ATTESTATION):])):
                raise ValueError(f'Begin the approval note with “{ATTESTATION}” and describe what you verified.')
            status = 'approved'
            edited = False
            severe = payload['severity'] == 'high'
            if _actionable(payload) or severe:
                from . import tickets
                owner = payload['owner'] if _text(payload['owner']) else 'Compliance triage'
                action_text = payload['action'] if _actionable({**payload,'kind':'gap'}) else 'Triage the approved high-severity finding and assign the next action.'
                ticket = conn.execute('''INSERT INTO clausework_lab.tasks (finding_id, owner, action, escalate) VALUES (%s,%s,%s,%s) RETURNING id''',
                                      (finding_id,owner,action_text,severe)).fetchone()['id']
                tickets.record(conn,ticket,'ticket_opened',actor,{'status':'open','severity':payload['severity'],'approved_revision':revision+1})
                if severe:
                    tickets.enqueue(conn,ticket,actor)
        result = conn.execute('''UPDATE clausework_lab.findings SET status = %s, payload = %s,
                revision = revision + 1, requires_attestation = %s WHERE id = %s RETURNING id::text, status, revision''',
                              (status, Jsonb(payload), edited, finding_id)).fetchone()
        after = {key: payload[key] for key in before}
        conn.execute('''INSERT INTO clausework_lab.history (finding_id, revision, actor, decision, note, before, after)
            VALUES (%s, %s, %s, %s, %s, %s, %s)''', (finding_id, result['revision'], actor, decision, note,
                                                     Jsonb(before), Jsonb(after)))
        conn.execute('''UPDATE clausework_lab.cases SET updated_at = clock_timestamp(), status = CASE WHEN EXISTS
            (SELECT 1 FROM clausework_lab.findings WHERE case_id = %s AND status = 'awaiting_review')
            THEN 'awaiting_review' WHEN note IS NOT NULL AND inventory <> '[]'::jsonb THEN 'needs_evidence'
            ELSE 'reviewed' END WHERE id = %s''', (case['id'], case['id']))
        return result
