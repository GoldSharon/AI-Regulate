import logging
import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from urllib.parse import urlsplit

from . import store, tickets


def settings():
    host=os.getenv('SMTP_HOST','').strip()
    if not host:
        return None
    mode=os.getenv('SMTP_SECURITY','starttls')
    if mode not in {'starttls','tls','local'} or (mode=='local' and host not in {'127.0.0.1','localhost','::1'}):
        raise ValueError('Use authenticated TLS transport or a loopback-only test sink.')
    sender=tickets.address(os.environ.get('SMTP_FROM',''))
    user=os.getenv('SMTP_USERNAME',''); password=os.getenv('SMTP_PASSWORD','')
    if bool(user)!=bool(password) or (mode=='local' and user):
        raise ValueError('Invalid relay authentication configuration.')
    url=os.getenv('TICKET_APP_URL','').strip().rstrip('/')
    if url:
        parsed=urlsplit(url)
        if not parsed.hostname or parsed.scheme not in {'https','http'} or parsed.username or parsed.password or parsed.query or parsed.fragment or any(c.isspace() for c in url):
            raise ValueError('Invalid ticket application URL.')
    return dict(host=host,port=int(os.getenv('SMTP_PORT') or (465 if mode=='tls' else 587)),mode=mode,sender=sender,user=user,password=password,url=url)


def deliver(job,config):
    message=EmailMessage(); sender=config['sender']
    message['From']=sender; message['To']=job['recipient']
    message['Message-ID']=f"<{job['id']}@{sender.split('@')[1]}>"
    message['Subject']=f"[HIGH] Approved regulatory ticket {job['ticket_id']}"
    evidence='\n'.join(dict.fromkeys(f"{ref['document']} · {ref['locator']}" for ref in job['citations'] if ref.get('document')==job['document'])) or job['document']
    link=f"\nOpen finding: {config['url']}/#case/{job['case_id']}/finding/{job['finding_id']}" if config['url'] else ''
    message.set_content(f"An officer approved a high-severity regulatory finding (revision {job['revision']}).\nTicket: {job['ticket_id']}\nSource: {evidence}\nOwner: {job['owner']}\nDeadline: {job['deadline'] or 'Not specified'}{link}")
    return send_message(message, job['recipient'], config)


def send_message(message, recipient, config):
    submitting=False
    try:
        if config['mode']=='tls':
            relay=smtplib.SMTP_SSL(config['host'],config['port'],timeout=10,context=ssl.create_default_context())
        else:
            relay=smtplib.SMTP(config['host'],config['port'],timeout=10)
        try:
            if config['mode']=='starttls': relay.starttls(context=ssl.create_default_context())
            if config['user']: relay.login(config['user'],config['password'])
            submitting=True
            relay.send_message(message,from_addr=config['sender'],to_addrs=[recipient])
            return 'accepted'
        finally:
            relay.close()
    except (smtplib.SMTPRecipientsRefused,smtplib.SMTPResponseException):
        return 'failed'
    except (OSError,smtplib.SMTPException):
        return 'uncertain' if submitting else 'failed'


def dispatch(config,send=deliver):
    if not config:
        return False
    with store.connect() as conn:
        stale=conn.execute("UPDATE clausework_lab.ticket_mail SET status='uncertain',updated_at=now() WHERE status='sending' AND updated_at<now()-interval '15 minutes' RETURNING ticket_id,id").fetchall()
        for item in stale:
            tickets.record(conn,item['ticket_id'],'mail_uncertain','mailer',{'delivery':str(item['id'])})
        job=conn.execute('''SELECT m.id,m.recipient,t.id AS ticket_id,t.owner,f.id AS finding_id,f.case_id,f.revision,c.document,
                f.payload->'citations' AS citations,f.payload->>'deadline' AS deadline FROM clausework_lab.ticket_mail m
            JOIN clausework_lab.tasks t ON m.ticket_id=t.id JOIN clausework_lab.findings f ON f.id=t.finding_id
            JOIN clausework_lab.cases c ON c.id=f.case_id WHERE m.status='queued' AND t.escalate AND f.status='approved' AND f.payload->>'severity'='high'
            ORDER BY m.updated_at,m.id LIMIT 1 FOR UPDATE OF m SKIP LOCKED''').fetchone()
        if not job: return False
        conn.execute("UPDATE clausework_lab.ticket_mail SET status='sending',updated_at=now() WHERE id=%s",(job['id'],))
        tickets.record(conn,job['ticket_id'],'mail_sending','mailer',{'delivery':str(job['id'])})
    outcome=send(job,config)
    if outcome not in {'accepted','failed','uncertain'}: raise ValueError('Invalid relay result')
    with store.connect() as conn:
        if conn.execute("UPDATE clausework_lab.ticket_mail SET status=%s,updated_at=now() WHERE id=%s AND status='sending' RETURNING id",(outcome,job['id'])).fetchone():
            tickets.record(conn,job['ticket_id'],'mail_'+outcome,'mailer',{'delivery':str(job['id'])})
    return True


def main():
    store.initialize(); config=settings()
    if not config: logging.warning('SMTP is not configured. Approved email notifications remain queued.')
    while True:
        try:
            if dispatch(config): continue
        except Exception as error:
            logging.warning('Notification processing stopped for this attempt (%s)',type(error).__name__)
        time.sleep(5)


if __name__=='__main__':
    main()
