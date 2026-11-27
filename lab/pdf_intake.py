import hashlib
import json
import subprocess
import sys
from pathlib import Path

from psycopg.types.json import Jsonb

from public_demo.sources import CATALOG, _internal
from . import store
from .overview import DEPARTMENTS


LIMIT = 5 * 1024 * 1024


def ingest(body, title, issued, origin=None, reporting_unit='', *, department):
    if department not in DEPARTMENTS:
        raise ValueError('Choose RBI, SEBI or IRDAI as the receiving department.')
    if not body.startswith(b'%PDF-') or len(body) > LIMIT or not title.strip():
        raise ValueError('Choose a PDF up to 5 MiB and enter its document title.')
    digest = hashlib.sha256(body).hexdigest()
    document = 'PDF-' + digest
    try:
        process = subprocess.run([sys.executable, '-IB', str(Path(__file__).with_name('pdf_reader.py'))],
                                 input=body, capture_output=True, timeout=13, check=True)
        passages = json.loads(process.stdout)
    except (subprocess.SubprocessError, ValueError) as error:
        raise ValueError('Use a text PDF: up to 40 pages and 120 passages. Scans, encrypted or unreadable documents need preparation.') from error
    clauses = [{**row, 'document':document, 'id':document+' '+row['locator']} for row in passages]
    internal, edges = _internal()
    circular = {'id':document,'kind':'circular','title':title.strip(),'sha256':digest,'dates':{'issued':issued.isoformat()},'status':'uploaded','origin':origin or 'file upload'}
    unit = ' '.join(reporting_unit.split())
    if unit:
        circular['reporting_unit'] = unit
    manifest = {'artifacts':[circular,*CATALOG['internal']], 'parser':'text-block-v1'}
    index = {'clauses':clauses,'internal':internal,'edges':edges}
    fingerprint = hashlib.sha256(json.dumps([manifest,index], sort_keys=True).encode()).hexdigest()
    with store.connect() as conn:
        conn.execute('''INSERT INTO clausework_lab.uploads VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
                     (document,title.strip(),body,Jsonb(manifest),Jsonb(index),fingerprint))
        original = conn.execute('SELECT fingerprint,manifest FROM clausework_lab.uploads WHERE document=%s',(document,)).fetchone()
        if original['manifest']['artifacts'][0]['dates'] != circular['dates']:
            raise ValueError('This PDF already exists with a different issue date. No new case was created.')
        if unit and original['manifest']['artifacts'][0].get('reporting_unit','').casefold() != unit.casefold():
            raise ValueError('This PDF is already registered with a different reporting unit. Its original assignment was kept.')
        receipt = conn.execute('''INSERT INTO clausework_lab.cases(document,fingerprint) VALUES (%s,%s)
            ON CONFLICT(document,fingerprint) DO UPDATE SET document=excluded.document RETURNING id::text,status,document''',
            (document,original['fingerprint'])).fetchone()
        conn.execute('INSERT INTO clausework_lab.case_departments VALUES (%s,%s) ON CONFLICT DO NOTHING', (receipt['id'],department))
        routed = conn.execute('SELECT department FROM clausework_lab.case_departments WHERE case_id=%s', (receipt['id'],)).fetchone()
        if routed['department'] != department:
            raise ValueError('This PDF belongs to another department. Its assignment was not changed and no email was queued.')
        conn.execute('''INSERT INTO clausework_lab.upload_mail(case_id,department,recipient) VALUES (%s,%s,%s)
            ON CONFLICT (case_id,purpose) DO NOTHING''', (receipt['id'],department,department.lower()+'@example.test'))
        receipt['notification'] = conn.execute("SELECT department,recipient,status FROM clausework_lab.upload_mail WHERE case_id=%s AND purpose='upload'", (receipt['id'],)).fetchone()
        return receipt


def load(document):
    with store.connect() as conn:
        row = conn.execute('SELECT manifest,passages,fingerprint FROM clausework_lab.uploads WHERE document=%s',(document,)).fetchone()
    if not row:
        raise ValueError('Uploaded evidence not found.')
    return row['manifest'],row['passages'],row['fingerprint']
