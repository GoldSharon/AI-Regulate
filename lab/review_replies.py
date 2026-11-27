import re
from datetime import datetime, timedelta
from hmac import compare_digest
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser

import httpx

from . import mailer, store


DECISIONS = {'approve':'approve', 'approved':'approve', 'reject':'reject', 'rejected':'reject'}
INTAKE = 'clausework-intake@example.test'


def mailbox_request_matches(request_id, capture_id, recipient, delivered_at):
    message_id = f'{request_id}@example.test'
    with httpx.Client(base_url='http://upload-inbox:8025/api/v1/', headers={'Host':'localhost'}, trust_env=False, timeout=4) as client:
        messages = client.get('search',params={'query':f'message-id:{message_id}','limit':2}).raise_for_status().json()['messages']
    if len(messages) != 1:
        return False
    message = messages[0]
    captured_at = datetime.fromisoformat(message['Created'].replace('Z','+00:00'))
    return (compare_digest(message['ID'],capture_id) and message['MessageID']==message_id
            and message['From']['Address']==INTAKE and [item['Address'] for item in message['To']]==[recipient]
            and timedelta(0)<=delivered_at-captured_at<timedelta(minutes=1))


def command(text):
    lines = text.strip().splitlines()
    decision = DECISIONS.get(lines[0].strip().lower()) if lines else None
    if not decision:
        raise ValueError('Put Approved or Rejected alone on the first line. Add an optional review note below it.')
    return decision, '\n'.join(lines[1:]).strip()


def authorize(finding_id, revision, text, actor, manual, *, request_id=None):
    decision, note = command(text)
    if store._redact(text, store._secrets()) != text or 'review-code:' in text.lower():
        raise ValueError('Do not include credentials or an existing reply code in the reply.')
    with store.connect() as conn:
        finding = conn.execute('''SELECT finding.*, mail.id AS request_id, mail.recipient, mail.department,
            EXISTS (SELECT 1 FROM clausework_lab.history h WHERE h.finding_id=finding.id AND h.created_at>mail.updated_at) AS changed_since_mail
            FROM clausework_lab.findings finding JOIN clausework_lab.upload_mail mail ON mail.case_id=finding.case_id
            JOIN clausework_lab.dashboard_case_scope scope ON scope.id=finding.case_id AND scope.department=mail.department
            WHERE finding.id=%s AND mail.purpose='review' AND mail.status='accepted'
            AND mail.recipient=lower(scope.department)||'-approver@example.test' FOR UPDATE OF finding''',(finding_id,)).fetchone()
        if not finding or (request_id is not None and request_id != finding['request_id']):
            raise LookupError('No delivered department approval request for this finding.')
        if request_id is not None and finding['changed_since_mail']:
            raise store.ReviewConflict('This finding changed after the email was sent. Review the current finding in Clausework.')
        if finding['revision'] != revision or finding['status'] != 'awaiting_review':
            raise store.ReviewConflict('This finding has changed. Open its current revision before replying.')
        if decision=='approve' and not finding['baseline_verified']:
            raise ValueError('This finding does not have verified evidence and cannot be approved.')
        if decision=='approve' and finding['requires_attestation'] and not (note.startswith(store.ATTESTATION) and note[len(store.ATTESTATION):].strip()):
            raise ValueError('Begin your note with “Evidence checked:” and describe what you verified.')
        pending = conn.execute("SELECT id FROM clausework_lab.review_replies WHERE finding_id=%s AND revision=%s AND state IN ('queued','waiting') AND expires_at>now()",(finding_id,revision)).fetchone()
        if pending:
            raise store.ReviewConflict('A reply is already outstanding for this revision. Check the case before trying again.')
        reply = conn.execute('''INSERT INTO clausework_lab.review_replies(request_id,finding_id,revision,actor,decision,note,state)
            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id,code,expires_at,state''',
            (finding['request_id'],finding_id,revision,actor,decision,note,'waiting' if manual else 'queued')).fetchone()
        code = reply.pop('code')
        if manual:
            reply.update(sender=finding['recipient'],recipient=INTAKE,body=wire_text(decision,note,code))
        return reply


def wire_text(decision, note, code):
    first = 'Approved' if decision=='approve' else 'Rejected'
    return f'{first}\n{note}\nReview-Code: {code}'


def parent_id(job):
    return f"<{job['request_id']}@example.test>"


def send_reply(job, config):
    if config['mode']!='local' or config['host'] not in {'127.0.0.1','localhost','::1'}:
        raise ValueError('Replies are supported only in the local demo inbox.')
    message = EmailMessage()
    message['From'] = job['recipient']
    message['To'] = INTAKE
    message['Subject'] = f"Re: [{job['department']}] Approval requested: {' '.join(job['title'].split())}"
    message['In-Reply-To'] = message['References'] = parent_id(job)
    message['Message-ID'] = f"<{job['id']}@example.test>"
    message.set_content(wire_text(job['decision'],job['note'],job['code']))
    return mailer.send_message(message,INTAKE,config)


def matches(raw, job):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    def addresses(field):
        return [address.addr_spec.casefold() for header in message.get_all(field,[]) for address in header.addresses]
    if (addresses('From') != [job['recipient']] or addresses('To') != [INTAKE] or message.get('Cc') or message.get('Bcc')
            or message.get_all('In-Reply-To',[]) != [parent_id(job)]):
        return False
    part = message.get_body(preferencelist=('plain',))
    if not part:
        return False
    text = part.get_content().replace('\r\n','\n')
    match = re.search(r'(?m)^Review-Code: '+re.escape(str(job['code']))+r'[ \t]*$',text)
    if not match:
        return False
    try:
        return command(text[:match.start()]) == (job['decision'],job['note'])
    except ValueError:
        return False


def captured_reply(job):
    with httpx.Client(base_url='http://127.0.0.1:8025/api/v1/',trust_env=False,timeout=4) as client:
        results = client.get('search',params={'query':f'to:{INTAKE} "{job["code"]}"','limit':30}).raise_for_status().json()
        for item in results['messages']:
            if item['Size']>256*1024 or not re.fullmatch(r'[0-9A-Za-z]+',item['ID']):
                continue
            raw = client.get(f"message/{item['ID']}/raw")
            if raw.status_code==404:
                continue
            try:
                if matches(raw.raise_for_status().content,job):
                    return item['ID']
            except (AttributeError,LookupError,ValueError):
                continue
    return None


def dispatch(config, send=send_reply, receive=captured_reply):
    with store.connect() as conn:
        conn.execute("UPDATE clausework_lab.review_replies SET state='expired' WHERE state IN ('queued','waiting') AND expires_at<=now()")
        job = conn.execute('''SELECT reply.*,mail.recipient,mail.department,coalesce(upload.title,work.document) AS title
            FROM clausework_lab.review_replies reply JOIN clausework_lab.upload_mail mail ON mail.id=reply.request_id
            JOIN clausework_lab.cases work ON work.id=mail.case_id LEFT JOIN clausework_lab.uploads upload ON upload.document=work.document
            WHERE reply.state IN ('queued','waiting') AND (reply.checked_at IS NULL OR reply.checked_at<now()-interval '2 seconds')
            ORDER BY reply.checked_at NULLS FIRST,reply.id LIMIT 1 FOR UPDATE OF reply SKIP LOCKED''').fetchone()
        if not job:
            return False
        conn.execute("UPDATE clausework_lab.review_replies SET state='waiting',checked_at=now() WHERE id=%s",(job['id'],))
    if job['state']=='queued' and send(job,config)=='failed':
        with store.connect() as conn:
            conn.execute("UPDATE clausework_lab.review_replies SET state='blocked',detail='Mailpit did not accept the reply.' WHERE id=%s AND state='waiting'",(job['id'],))
        return True
    captured = receive(job)
    if captured:
        with store.connect() as conn:
            active = conn.execute("SELECT id FROM clausework_lab.review_replies WHERE id=%s AND state='waiting' AND expires_at>now() FOR UPDATE",(job['id'],)).fetchone()
            if active:
                try:
                    with conn.transaction():
                        note = job['note'] or ('Approved by email.' if job['decision']=='approve' else 'Rejected by email.')
                        store.review(job['finding_id'],f"{job['actor']} (email: {job['recipient']})",job['decision'],job['revision'],note,connection=conn)
                    state, detail = 'applied', None
                except (ValueError, LookupError) as error:
                    state, detail = 'blocked', str(error)
                conn.execute('UPDATE clausework_lab.review_replies SET state=%s,detail=%s,captured_id=%s WHERE id=%s',(state,detail,captured,job['id']))
    return True
