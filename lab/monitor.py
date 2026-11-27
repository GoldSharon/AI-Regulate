import logging
import os
import time
from urllib.parse import parse_qs, urlsplit, urlunsplit
from xml.etree import ElementTree

import httpx
from psycopg.types.json import Jsonb

from . import store, web_sources


FEEDS = {'RBI': 'https://www.rbi.org.in/notifications_rss.xml', 'SEBI': 'https://www.sebi.gov.in/sebirss.xml'}
LIMIT = 2_000_000


def interval():
    return max(300, int(os.getenv('MONITOR_INTERVAL_SECONDS', '3600')))


def notices(source, body):
    if len(body) > LIMIT or b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
        raise ValueError('Unsupported feed')
    root = ElementTree.fromstring(body)
    if root.tag != 'rss' or root.find('channel') is None:
        raise ValueError('Not an RSS channel')
    rows = {}
    for item in root.findall('./channel/item')[:500]:
        title = ' '.join((item.findtext('title') or '').split())[:500]
        url = urlsplit((item.findtext('link') or '').strip())
        host = urlsplit(FEEDS[source]).hostname
        if not title or url.scheme not in ('https', 'http') or url.hostname not in (host, host.removeprefix('www.')) or url.username or url.password or url.port not in (None, 443):
            continue
        if source == 'RBI':
            ids = {key.lower(): value for key, value in parse_qs(url.query).items()}.get('id', [])
            if url.path.lower() != '/scripts/notificationuser.aspx' or len(ids) != 1 or not ids[0].isdigit():
                continue
            key = ids[0]
        else:
            if not url.path.lower().startswith('/legal/circulars/'):
                continue
            key = url.path
        rows[key] = (key, title, urlunsplit(('https', host, url.path, url.query, '')))
    if source == 'RBI' and not rows:
        raise ValueError('No recognizable RBI notice links')
    return list(rows.values())


def add_site(name, url, automatic, minutes):
    url = web_sources.official_url(url.strip())
    if not name.strip() or not 5 <= minutes <= 10080:
        raise ValueError('Provide a website name and an interval of 5 minutes to 7 days.')
    with store.connect() as conn:
        row = conn.execute('''INSERT INTO clausework_lab.websites(source,name,url,automatic,interval_minutes)
            VALUES(gen_random_uuid()::text,%s,%s,%s,%s) ON CONFLICT(url) DO UPDATE SET name=excluded.name,
            automatic=excluded.automatic,interval_minutes=excluded.interval_minutes RETURNING *''',
            (name.strip(),url,automatic,minutes)).fetchone()
        conn.execute("SELECT clausework_lab.save_version('website',source,'settings_saved','source_center',to_jsonb(w)) FROM clausework_lab.websites w WHERE source=%s", (row['source'],))
        return row


def poll(source, fetch=None, scheduled=False):
    with store.connect() as conn:
        if not conn.execute('SELECT pg_try_advisory_xact_lock(hashtextextended(%s,72)) AS ok',(source,)).fetchone()['ok']:
            return {'status':'in_progress'}
        site = conn.execute('''SELECT w.*, (f.checked_at IS NULL OR f.checked_at + make_interval(secs=>coalesce(w.interval_minutes*60,%s)) <= now()) AS due
            FROM clausework_lab.websites w LEFT JOIN clausework_lab.feed_state f USING(source) WHERE w.source=%s FOR UPDATE OF w''', (interval(),source)).fetchone()
        if not site:
            raise LookupError('Unknown website.')
        if scheduled and (not site['automatic'] or not site['due']):
            return {'status':'not_due'}
        try:
            body = fetch(source) if fetch else web_sources.fetch_bytes(site['url'],LIMIT)
            rows = notices(source,body) if source in FEEDS else web_sources.publications(site['url'],body)
            error = None
        except (ValueError,OSError,httpx.HTTPError,ElementTree.ParseError) as exc:
            rows, error = [], f'Feed unavailable or unreadable ({type(exc).__name__}).'
        conn.execute('INSERT INTO clausework_lab.feed_state (source) VALUES (%s) ON CONFLICT DO NOTHING', (source,))
        state = conn.execute('SELECT last_success FROM clausework_lab.feed_state WHERE source=%s FOR UPDATE', (source,)).fetchone()
        if error:
            conn.execute('UPDATE clausework_lab.feed_state SET checked_at=now(), error=%s WHERE source=%s', (error, source))
            conn.execute("SELECT clausework_lab.capture_feed(%s,'check_failed')", (source,))
            return {'status':'failed','error':error}
        previous = {row['identity'] for row in conn.execute('SELECT identity FROM clausework_lab.publications WHERE source=%s',(source,))}
        with conn.cursor() as cursor:
            cursor.executemany('''INSERT INTO clausework_lab.publications (source, identity, title, url, baseline)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT (source,identity) DO UPDATE SET title=EXCLUDED.title,url=EXCLUDED.url''',
                               [(source, key, title, url, state['last_success'] is None) for key, title, url in rows])
        conn.execute('UPDATE clausework_lab.feed_state SET checked_at=now(),last_success=now(),error=NULL WHERE source=%s', (source,))
        conn.execute("SELECT clausework_lab.capture_feed(%s,'feed_checked',%s)", (source, Jsonb([row[0] for row in rows])))
        return {'status':'checked','observed':len(rows),'new':sum(row[0] not in previous for row in rows) if state['last_success'] else 0, 'baseline':state['last_success'] is None}


def snapshot():
    with store.connect() as conn:
        states = conn.execute('''SELECT w.source,w.name,w.url,w.automatic,coalesce(w.interval_minutes,%s) AS interval_minutes,
            f.checked_at,f.last_success,f.error, EXISTS (
                SELECT 1 FROM pg_locks lock WHERE lock.locktype='advisory' AND lock.granted AND lock.mode='ExclusiveLock'
                AND lock.database=(SELECT oid FROM pg_database WHERE datname=current_database()) AND lock.objsubid=1
                AND lock.classid=((hashtextextended(w.source,72) >> 32) & 4294967295)::oid
                AND lock.objid=(hashtextextended(w.source,72) & 4294967295)::oid
            ) AS scanning FROM clausework_lab.websites w LEFT JOIN clausework_lab.feed_state f USING(source) ORDER BY w.created_at,w.source''', (max(5,interval()//60),)).fetchall()
        counts = conn.execute('''SELECT count(*) AS publications,count(*) FILTER(WHERE NOT baseline) AS new_publications FROM clausework_lab.publications''').fetchone()
        items = conn.execute('''SELECT source,title,url,baseline,first_seen FROM clausework_lab.publications
            ORDER BY first_seen DESC, source, identity DESC LIMIT 100''').fetchall()
    return {'sources':states, 'items': items, 'interval_seconds': interval(), **counts}


def main():
    store.initialize()
    while True:
        with store.connect() as conn:
            due = conn.execute('''SELECT w.source FROM clausework_lab.websites w LEFT JOIN clausework_lab.feed_state f USING(source)
                WHERE w.automatic AND (f.checked_at IS NULL OR f.checked_at + make_interval(secs=>coalesce(w.interval_minutes*60,%s)) <= now()) ORDER BY w.source''',(interval(),)).fetchall()
        for site in due:
            try:
                poll(site['source'],scheduled=True)
            except Exception:
                logging.exception('Could not persist feed check for %s', site['source'])
        time.sleep(30)


if __name__ == '__main__':
    main()
