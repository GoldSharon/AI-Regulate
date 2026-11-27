import re
from email.headerregistry import Address
from email.errors import HeaderParseError

from psycopg.types.json import Jsonb

from . import store


def record(conn,ticket,event,actor,details):
    conn.execute("SELECT clausework_lab.save_version('ticket',%s,%s,%s,%s)",(str(ticket),event,actor,Jsonb(details)))


def address(value):
    value=value.strip()
    if len(value)>254 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",value):
        raise ValueError('Enter plain email addresses, without names or headers.')
    try:
        parsed=Address(addr_spec=value)
    except (ValueError, IndexError, HeaderParseError) as error:
        raise ValueError('Invalid email address.') from error
    if any(label.startswith('-') or label.endswith('-') or len(label)>63 for label in parsed.domain.split('.')):
        raise ValueError('Invalid email domain.')
    return parsed.username+'@'+parsed.domain.lower()


def routing():
    with store.connect() as conn:
        return conn.execute('SELECT recipients,revision FROM clausework_lab.alert_routing WHERE singleton').fetchone()


def save_routing(recipients,revision,actor):
    addresses={}
    for value in recipients:
        clean=address(value)
        addresses.setdefault(clean.casefold(),clean)
    with store.connect() as conn:
        row=conn.execute('''UPDATE clausework_lab.alert_routing SET recipients=%s,revision=revision+1 WHERE singleton AND revision=%s
            RETURNING recipients,revision''',(list(addresses.values()),revision)).fetchone()
        if not row:
            raise store.ReviewConflict('The recipient list changed. Reload before saving.')
        conn.execute("SELECT clausework_lab.save_version('alert_routing','distribution','list_saved',%s,%s)",(actor,Jsonb(row)))
        return row


def enqueue(conn,ticket,actor):
    settings=conn.execute('SELECT recipients,revision FROM clausework_lab.alert_routing WHERE singleton FOR SHARE').fetchone()
    if settings['recipients']:
        conn.execute('''INSERT INTO clausework_lab.ticket_mail(ticket_id,recipient) SELECT %s,unnest(%s::text[])''',(ticket,settings['recipients']))
    record(conn,ticket,'mail_queued' if settings['recipients'] else 'mail_held_no_recipients',actor,
           {'recipient_count':len(settings['recipients']),'routing_revision':settings['revision']})


def register():
    with store.connect() as conn:
        return conn.execute('''SELECT t.id::text,t.finding_id::text,f.case_id::text,c.document,t.owner,t.action,t.status,t.created_at,
            f.revision AS approved_revision,f.payload->>'severity' AS severity,f.payload->>'deadline' AS deadline,
            f.payload->'citations' AS citations,t.escalate,
            coalesce((SELECT jsonb_object_agg(s.status,s.n) FROM (SELECT m.status,count(*) AS n FROM clausework_lab.ticket_mail m
                WHERE m.ticket_id=t.id GROUP BY m.status) s),'{}') AS mail
            FROM clausework_lab.tasks t JOIN clausework_lab.findings f ON f.id=t.finding_id JOIN clausework_lab.cases c ON c.id=f.case_id
            WHERE f.status='approved' ORDER BY (t.status='resolved'),t.escalate DESC,t.created_at DESC,t.id''').fetchall()


def update(ticket,action,actor):
    with store.connect() as conn:
        row=conn.execute('''SELECT t.status,t.escalate FROM clausework_lab.tasks t JOIN clausework_lab.findings f ON t.finding_id=f.id
            WHERE t.id=%s AND f.status='approved' FOR UPDATE OF t''',(ticket,)).fetchone()
        if not row:
            raise LookupError('Ticket not found.')
        if action=='queue_held':
            exists=conn.execute('SELECT 1 FROM clausework_lab.ticket_mail WHERE ticket_id=%s LIMIT 1',(ticket,)).fetchone()
            if not row['escalate'] or exists or row['status']=='resolved' or not conn.execute('SELECT cardinality(recipients) AS n FROM clausework_lab.alert_routing WHERE singleton FOR SHARE').fetchone()['n']:
                raise store.ReviewConflict('Only held, unresolved escalations can be queued after configuring recipients.')
            enqueue(conn,ticket,actor)
        elif action=='retry_failed':
            if not conn.execute("UPDATE clausework_lab.ticket_mail SET status='queued',updated_at=now() WHERE ticket_id=%s AND status='failed' RETURNING id",(ticket,)).fetchall():
                raise store.ReviewConflict('No confirmed failures to retry.')
            record(conn,ticket,'mail_retry_requested',actor,{})
        else:
            target={'start':('open','in_progress'),'resolve':('in_progress','resolved')}.get(action)
            if not target or target[0]!=row['status']:
                raise store.ReviewConflict('Ticket status changed. Refresh before updating.')
            conn.execute('UPDATE clausework_lab.tasks SET status=%s WHERE id=%s',(target[1],ticket))
            record(conn,ticket,'ticket_'+target[1],actor,{'status':target[1]})
        return {'id':str(ticket),'action':action}
