import logging
import os
import time
from email.message import EmailMessage

from . import mailer, review_replies, store


def deliver(job, config):
    if config['mode'] != 'local' or config['host'] not in {'localhost','127.0.0.1','::1'}:
        raise ValueError('Upload notices require the local Mailpit sink.')
    message = EmailMessage()
    message['From'] = config['sender']
    message['To'] = job['recipient']
    message['Message-ID'] = f"<{job['id']}@{config['sender'].split('@')[1]}>"
    title = ' '.join(job['title'].split())
    link = f"\nOpen case: {config['url']}/#case/{job['case_id']}" if config['url'] else ''
    if job['purpose'] == 'review':
        message['Subject'] = f"[{job['department']}] Approval requested: {title}"
        instructions = 'Open the case and check each finding against its cited clauses before signing off.'
        if os.getenv('DEMO_REVIEW_REPLIES')=='1' and config['url']:
            choices = '\n'.join(f"Finding {finding['number']} (revision {finding['revision']}): {config['url']}/#case/{job['case_id']}/finding/{finding['id']}/reply/{finding['revision']}" for finding in job['findings'])
            instructions += '\n\nIn the local demo inbox, select Accept or Decline, review the cited finding and confirm. Alternatively, use a finding link below to reply from Clausework with your officer key (never put the key in email). A plain email alone cannot record a decision.\n'+choices
        message.set_content(f"For the {job['department']} compliance approver\n\nDocument: {title}\nFindings pending sign-off at notification time: {job['pending']}\nCase: {job['case_id']}{link}\n\n{instructions}")
    else:
        message['Subject'] = f"[{job['department']}] Document uploaded: {title}"
        message.set_content(f"A regulatory document was received for {job['department']}.\nDocument: {title}\nIssue date: {job['issued']}\nCase: {job['case_id']}{link}\n\nThis is an intake receipt, not an officer decision or an approved finding.")
    return mailer.send_message(message, job['recipient'], config)


def dispatch(config, send=deliver):
    with store.connect() as conn:
        conn.execute("UPDATE clausework_lab.upload_mail SET status='uncertain',updated_at=now() WHERE status='sending' AND updated_at<now()-interval '15 minutes'")
        conn.execute('''INSERT INTO clausework_lab.upload_mail(case_id,department,recipient,purpose)
            SELECT scope.id,scope.department,lower(scope.department)||'-approver@example.test','review'
            FROM clausework_lab.dashboard_case_scope scope
            WHERE scope.department IS NOT NULL AND EXISTS (SELECT 1 FROM clausework_lab.findings finding
                WHERE finding.case_id=scope.id AND finding.status='awaiting_review')
            AND NOT EXISTS (SELECT 1 FROM clausework_lab.upload_mail sent WHERE sent.case_id=scope.id AND sent.purpose='review')
            ON CONFLICT (case_id,purpose) DO NOTHING''')
        job = conn.execute('''SELECT mail.id,mail.case_id,mail.department,mail.recipient,mail.purpose,coalesce(upload.title,work.document) AS title,
                upload.manifest#>>'{artifacts,0,dates,issued}' AS issued,
                (SELECT count(*) FROM clausework_lab.findings finding WHERE finding.case_id=mail.case_id AND finding.status='awaiting_review') AS pending
            FROM clausework_lab.upload_mail mail JOIN clausework_lab.cases work ON work.id=mail.case_id
            LEFT JOIN clausework_lab.uploads upload ON upload.document=work.document
            WHERE mail.status='queued' OR (mail.status='failed' AND mail.attempts<3 AND mail.updated_at<now()-interval '30 seconds')
            ORDER BY mail.updated_at,mail.id LIMIT 1 FOR UPDATE OF mail SKIP LOCKED''').fetchone()
        if not job:
            return False
        if job['purpose'] == 'review' and not job['pending']:
            conn.execute("UPDATE clausework_lab.upload_mail SET status='cancelled',updated_at=now() WHERE id=%s", (job['id'],))
            return True
        if job['purpose']=='review':
            job['findings'] = conn.execute("SELECT id,revision,ordinal+1 AS number FROM clausework_lab.findings WHERE case_id=%s AND status='awaiting_review' ORDER BY ordinal",(job['case_id'],)).fetchall()
        conn.execute("UPDATE clausework_lab.upload_mail SET status='sending',attempts=attempts+1,updated_at=now() WHERE id=%s", (job['id'],))
    outcome = send(job, config)
    if outcome not in {'accepted','failed','uncertain'}:
        raise ValueError('Invalid upload notification outcome')
    with store.connect() as conn:
        conn.execute("UPDATE clausework_lab.upload_mail SET status=%s,updated_at=now() WHERE id=%s AND status='sending'", (outcome,job['id']))
    return True


def main():
    config = mailer.settings()
    if not config or config['mode'] != 'local':
        raise ValueError('Use the demo Mailpit configuration for upload notifications.')
    store.initialize()
    while True:
        try:
            outgoing = dispatch(config)
            incoming = os.getenv('DEMO_REVIEW_REPLIES')=='1' and review_replies.dispatch(config)
            if outgoing or incoming:
                continue
        except Exception as error:
            logging.warning('Upload notification attempt interrupted (%s)', type(error).__name__)
        time.sleep(3)


if __name__ == '__main__':
    main()
